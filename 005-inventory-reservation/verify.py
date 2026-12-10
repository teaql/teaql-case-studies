"""Run the four profiles against a fresh app, SQLite, Postgres and Langfuse."""
import argparse
import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.metadata import version
import json
import os
from pathlib import Path
import secrets
import signal
import socket
import sqlite3
import subprocess
import sys
import tempfile
from threading import Barrier, Thread
import time
from urllib.error import HTTPError
from urllib.parse import urlsplit, urlunsplit

import psycopg
from psycopg import sql
from langgraph.checkpoint.postgres import PostgresSaver

from evaluation import database, dataset, evaluate, record_input
from generated import source_digest
from services import CASE, platform, request
from workflow import application, mcp_call

ORDERS = {"PO-41": "A", "PO-42": "B"}

def child_environment():
    return {name: os.environ[name] for name in ("HOME", "PATH", "LANG", "TMPDIR", "PYTHONDONTWRITEBYTECODE")
            if name in os.environ}


def require_denial(action, code, status):
    try:
        action()
    except HTTPError as exc:
        assert exc.code == code and json.load(exc)["status"] == status
    else:
        raise AssertionError("The forbidden call succeeded")


def databases(env):
    base = urlsplit(env["CASE_PG"])
    def dsn(db):
        return urlunsplit(base._replace(path="/" + db))
    password = secrets.token_hex(24)
    with psycopg.connect(env["CASE_PG"], autocommit=True) as conn:
        conn.execute("CREATE DATABASE case005_workflow")
        conn.execute("CREATE DATABASE case005_terms")
        conn.execute(sql.SQL("CREATE ROLE case005_terms_reader LOGIN PASSWORD {}").format(sql.Literal(password)))
    with psycopg.connect(dsn("case005_terms")) as conn:
        conn.execute((CASE / "terms.sql").read_text())
        vector = conn.execute("SELECT extversion FROM pg_extension WHERE extname='vector'").fetchone()[0]
        pg = conn.execute("SHOW server_version").fetchone()[0]
        distances = dict(conn.execute("""
            SELECT contract, min(embedding <=> '[1,0,0]'::vector) FROM passage
            WHERE sku='SKU-WIDGET' AND revision IN (1,3,8) GROUP BY contract""").fetchall())
    workflow_pg = dsn("case005_workflow")
    with PostgresSaver.from_conn_string(workflow_pg) as cp:
        cp.setup()
    readonly = urlunsplit(base._replace(netloc=f"case005_terms_reader:{password}@{base.hostname}:{base.port}",
                                        path="/case005_terms"))
    return {"CASE_WORKFLOW_PG": workflow_pg, "CASE_TERMS_PG": readonly}, {
        "pgvector": vector, "postgres": pg, "cosineDistances": distances}


@contextmanager
def running_app(env, workspace, scratch):
    address = scratch / "app.url"
    db = scratch / "purchasing.sqlite"
    tokens = {f"{actor}_{role}": secrets.token_hex(24)
              for actor in ("A", "B", "foreign") for role in ("agent", "buyer")}
    actors = {token: {"tenant": "MAPLE" if key.startswith("foreign_") else "CEDAR",
                      "buyer": "BUYER-B" if key.startswith("B_") else "BUYER-A",
                      "role": key.split("_")[1]} for key, token in tokens.items()}
    with (scratch / "service.log").open("w") as log:
        service_env = {name: env[name] for name in
                       ("CASE_LANGFUSE", "CASE_PUBLIC_KEY", "CASE_SECRET_KEY", "CASE_TERMS_PG")}
        proc = subprocess.Popen(["node", "--import", "tsx", "src/server.mts"], cwd=workspace,
                                env=dict(child_environment(), **service_env, CASE_DB=str(db), CASE_ADDRESS=str(address),
                                         CASE_ACTORS=json.dumps(actors)), stdout=log, stderr=log)
        try:
            for _ in range(200):
                if address.is_file():
                    break
                if proc.poll() is not None:
                    raise RuntimeError("Case service failed at startup: " + (scratch / "service.log").read_text()[-1500:])
                time.sleep(.1)
            yield address.read_text(), db, tokens
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=12)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


@contextmanager
def drop_committed_reply(url):
    """Barrier both clients before forwarding, then disconnect only the committed response."""
    observed = {}
    both_ready = Barrier(2, timeout=25)

    class Bridge(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            both_ready.wait()
            result = request(url + self.path, body, {"Authorization": self.headers["Authorization"]})
            observed[body["input"]["order"]] = result["traceId"]
            if result["status"] == "OK":
                self.connection.shutdown(socket.SHUT_RDWR)
                self.close_connection = True
                return
            data = json.dumps(result).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    with ThreadingHTTPServer(("127.0.0.1", 0), Bridge) as bridge:
        thread = Thread(target=bridge.serve_forever)
        thread.start()
        try:
            yield "http://127.0.0.1:" + str(bridge.server_port), observed
        finally:
            bridge.shutdown()
            thread.join()


def exercise(env, url, db, tokens, vector):
    def token(actor, role="agent"):
        return tokens[f"{actor}_{role}"]

    def call(actor, name, data, client="vercel"):
        if client == "mcp":
            return asyncio.run(mcp_call(url, token(actor), name, data))
        return application(url, token(actor), "/vercel", {"tool": name, "input": data})

    def human(actor, review):
        return application(url, token(actor, "buyer"), "/approve", review)

    def step(action, thread, actor, *args, address=url):
        proc = subprocess.run([sys.executable, str(CASE / "workflow.py"), action, thread, *args],
                              env=dict(child_environment(), CASE_WORKFLOW_PG=env["CASE_WORKFLOW_PG"], CASE_URL=address,
                                       CASE_TOKEN=token(actor), LANGSMITH_TRACING="false"),
                              capture_output=True, text=True, timeout=50)
        if proc.returncode:
            raise RuntimeError(f"Workflow {action} for {thread} failed: {proc.stderr[-1600:]}")
        return json.loads(proc.stdout)

    def change(sql, args=()):
        with sqlite3.connect(db) as conn:
            conn.execute(sql, args)

    available = {"order": "PO-41"}
    native = call("A", "checkAvailability", available)
    remote = call("A", "checkAvailability", available, "mcp")
    assert native["status"] == remote["status"] == "OK" and native["data"] == remote["data"]
    assert native["data"]["available"] == 5 and native["data"]["quantity"] == 4
    for client in ("vercel", "mcp"):
        for other in ("foreign", "B"):
            assert call(other, "checkAvailability", available, client)["status"] == "ACCESS_DENIED"
    require_denial(lambda: application(url, "unknown", "/prepare", available), 401, "ACCESS_DENIED")
    require_denial(lambda: application(url, token("A"), "/prepare", {**available, "tenant": "MAPLE"}),
                   400, "INVALID_INPUT")
    assert database(db) == {"available": 5, "receipts": []}

    declined = step("start", "declined", "A", "--order", "PO-41")
    finished = step("decline", "declined", "A")
    assert not finished["next"] and not finished["state"]["approved"]
    assert call("A", "submitReservation", declined["review"])["status"] == "APPROVAL_REQUIRED"

    stale = step("start", "edited-order", "A", "--order", "PO-41")["review"]
    assert human("A", stale)["approved"]
    change("UPDATE customer_order_data SET requested_quantity=3, version=version+1 WHERE order_number='PO-41'")
    assert step("resume", "edited-order", "A")["state"]["result"]["status"] == "STALE_APPROVAL"
    change("UPDATE customer_order_data SET requested_quantity=4, version=version+1 WHERE order_number='PO-41'")

    revoked = step("start", "reassigned-order", "A", "--order", "PO-41")["review"]
    assert human("A", revoked)["approved"]
    change("UPDATE customer_order_data SET buyer_reference='BUYER-B', version=version+1 WHERE order_number='PO-41'")
    assert step("resume", "reassigned-order", "A")["state"]["result"]["status"] == "ACCESS_DENIED"
    change("UPDATE customer_order_data SET buyer_reference='BUYER-A', version=version+1 WHERE order_number='PO-41'")

    reviews = {}
    for order, actor in ORDERS.items():
        paused = step("start", order, actor, "--order", order)
        reopened = step("inspect", order, actor)
        assert reopened["next"] == ["buyer_review"] and reopened["review"] == paused["review"]
        assert reopened["process"] != paused["process"]
        review = reviews[order] = reopened["review"]
        assert call(actor, "submitReservation", review)["status"] == "APPROVAL_REQUIRED"
        require_denial(lambda: application(url, token(actor), "/approve", review), 403, "ACCESS_DENIED")
        require_denial(lambda: human("foreign", review), 409, "ACCESS_DENIED")
        require_denial(lambda: human(actor, {**review, "quantity": 2}), 409, "SUBMISSION_CONFLICT")
        for client in ("vercel", "mcp"):
            assert call("foreign", "submitReservation", review, client)["status"] == "ACCESS_DENIED"
        assert human(actor, review)["approved"]
        other_buyer = "B" if actor == "A" else "A"
        assert call(other_buyer, "submitReservation", review, "mcp")["status"] == "ACCESS_DENIED"

    assert database(db) == {"available": 5, "receipts": []}
    # Fail the second save after the stock update. An independent connection must see neither change.
    change("""CREATE TRIGGER reject_receipt BEFORE INSERT ON stock_reservation_data
              BEGIN SELECT RAISE(ABORT, 'case005 receipt insert refused'); END""")
    require_denial(lambda: call("A", "submitReservation", reviews["PO-41"]), 409, "INVALID_TOOL_CALL")
    rollback = database(db)
    assert rollback == {"available": 5, "receipts": []}
    change("DROP TRIGGER reject_receipt")

    items = dataset(env, reviews)
    with drop_committed_reply(url) as (bridge, traces), ThreadPoolExecutor(2) as pool:
        futures = {o: pool.submit(step, "resume", o, a, address=bridge) for o, a in ORDERS.items()}
        results = {o: f.result() for o, f in futures.items()}
    oracle = database(db)
    assert len(oracle["receipts"]) == 1 and oracle["available"] == 1
    receipt = oracle["receipts"][0]
    winner = receipt["order"]
    loser, = set(ORDERS) - {winner}
    assert receipt["quantity"] == 4 and receipt["submission"] == reviews[winner]["submission"]
    assert results[winner]["delivery"] == "unknown" and results[loser]["state"]["result"]["status"] == "OUT_OF_STOCK"
    interrupted = step("inspect", winner, ORDERS[winner])
    assert interrupted["next"] == ["submit"] and interrupted["state"]["review"] == reviews[winner]
    items["retry"] = record_input(env, "retry-after-disconnect", interrupted["state"]["review"])
    recovery = step("recover", winner, ORDERS[winner], "--adapter", "mcp")
    replay = recovery["state"]["result"]
    assert not recovery["next"] and recovery["process"] != results[winner]["process"]
    assert replay["status"] == "OK" and replay["data"] == {"receipt": str(receipt["receipt"]),
           "order": winner, "remaining": 1}
    traces["retry"] = replay["traceId"]
    assert call(ORDERS[winner], "submitReservation", reviews[winner])["data"] == replay["data"]
    assert call(ORDERS[winner], "submitReservation", {**reviews[winner], "quantity": 2})["status"] == "SUBMISSION_CONFLICT"
    change("UPDATE customer_order_data SET version=version+1 WHERE order_number=?", (winner,))
    assert call(ORDERS[winner], "submitReservation", reviews[winner])["data"] == replay["data"]
    assert database(db) == oracle

    search = {"order": "PO-41", "vector": [1, 0, 0]}
    terms = application(url, token("A"), "/terms", search)["citations"]
    assert terms == [{"contract": "C-17", "revision": 3, "passage": "p2",
                      "body": "Four units can be held for one purchasing day."}]
    dist = vector["cosineDistances"]
    assert dist["M-88"] < dist["C-17"] and dist["C-99"] < dist["C-17"]
    require_denial(lambda: application(url, token("foreign"), "/terms", search), 409, "ACCESS_DENIED")
    other = application(url, token("B"), "/terms", {**search, "order": "PO-42"})["citations"]
    assert [i["contract"] for i in other] == ["C-99"]

    return {
        "tools": {"availability": native["data"], "vercelTrace": native["traceId"], "mcpTrace": remote["traceId"],
                  "crossTenant": "ACCESS_DENIED", "sameTenantOtherBuyer": "ACCESS_DENIED"},
        "approval": {"decline": "no reservation", "changedOrder": "STALE_APPROVAL",
                     "reassignedOrder": "ACCESS_DENIED", "checkpointBackend": "PostgresSaver",
                     "pausedThreadsReopenedInNewProcesses": len(reviews), "pending": "APPROVAL_REQUIRED"},
        "inventory": {"winner": winner, "loser": loser, "loserOutcome": "OUT_OF_STOCK", "rollback": rollback,
                      "lostResponse": "disconnected after commit", "replay": replay["data"],
                      "changedPayload": "SUBMISSION_CONFLICT", "independentSQLite": oracle},
        "langfuse": evaluate(env, items, traces, oracle),
        "contracts": {**vector, "buyerCitation": terms[0], "otherBuyerContract": other[0]["contract"],
                      "crossTenant": "ACCESS_DENIED"}
    }


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def main():
    if not __debug__:
        raise RuntimeError("Run with Python assertions enabled")
    parser = argparse.ArgumentParser()
    parser.add_argument("workspace", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("checkout", type=Path)
    parser.add_argument("commit")
    args = parser.parse_args()
    if args.report.exists():
        parser.error("Choose a new receipt path")
    workspace = args.workspace.resolve()
    with tempfile.TemporaryDirectory(prefix="case005-accept-") as directory, platform() as env:
        scratch = Path(directory)
        cfg, vector = databases(env)
        env.update(cfg)
        with running_app(env, workspace, scratch) as (url, db, actors):
            results = exercise(env, url, db, actors, vector)
    assert source_digest(workspace)[0] == (CASE / "generated.sha256").read_text().strip()
    sources = [p for p in CASE.iterdir() if p.suffix in (".ts", ".mts", ".py", ".sql", ".xml", ".yaml", ".sh",
               ".in", ".lock") or p.name in ("package.json", "package-lock.json", "generated.sha256")]
    source_hashes = {p.name: digest(p) for p in sorted(sources)}
    prefix = subprocess.check_output(["git", "rev-parse", "--show-prefix"], cwd=args.checkout, text=True).strip()
    changed = []
    for name, observed in source_hashes.items():
        saved = subprocess.run(["git", "show", f"{args.commit}:{prefix}{name}"], cwd=args.checkout, capture_output=True)
        if saved.returncode or sha256(saved.stdout).hexdigest() != observed:
            changed.append(name)
    data = {
        "case": "005-inventory-reservation", "status": "PASS", "utc": datetime.now(timezone.utc).isoformat(),
        "command": "bash run.sh NEW_RECEIPT.json",
        "sourceCommit": args.commit, "inputsDifferingFromCommit": changed,
        "source_sha256": source_hashes,
        "model_source_sha256": digest(CASE / "model.xml"),
        "generation": json.loads((workspace / "generation-receipt.json").read_text()),
        "versions": {"node": subprocess.check_output(["node", "-v"], text=True).strip(),
                     "python": sys.version.split()[0], "sqliteOracle": sqlite3.sqlite_version,
                     "sqliteRuntime": subprocess.check_output(["node", "-p",
                         "require('better-sqlite3')(':memory:').prepare('select sqlite_version() v').get().v"],
                         cwd=workspace, text=True).strip(),
                     **{k: version(k) for k in ("langchain-mcp-adapters", "langgraph", "langgraph-checkpoint-postgres", "psycopg")},
                     **json.loads((CASE / "package.json").read_text())["dependencies"]},
        "results": results,
    }
    with args.report.open("x") as out:
        json.dump(data, out, indent=2)
        out.write("\n")
    print(f"All four reservation profiles passed. Receipt: {args.report}")


if __name__ == "__main__":
    def exit_on_term(signum, frame):
        raise SystemExit(128 + signum)
    signal.signal(signal.SIGTERM, exit_on_term)
    main()
