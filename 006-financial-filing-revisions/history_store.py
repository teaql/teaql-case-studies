"""Application-owned SQLite subscriber, not a built-in TeaQL revision store."""
from __future__ import annotations

from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
import sqlite3


class HistoryError(RuntimeError):
    pass


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()


class HistoryStore:
    def __init__(self, path):
        self.path = str(path)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS source_record (
                    workspace_id INTEGER NOT NULL, source_id INTEGER NOT NULL,
                    source_key TEXT NOT NULL, body_json TEXT NOT NULL,
                    event_sha256 TEXT NOT NULL,
                    PRIMARY KEY(workspace_id, source_id),
                    UNIQUE(workspace_id, source_key));
                CREATE TABLE IF NOT EXISTS filing_revision (
                    workspace_id INTEGER NOT NULL, filing_id INTEGER NOT NULL,
                    revision_number INTEGER NOT NULL, record_json TEXT NOT NULL,
                    event_sha256 TEXT NOT NULL, record_sha256 TEXT NOT NULL,
                    PRIMARY KEY(workspace_id, filing_id, revision_number));
            """)

    def on_safe_event(self, context, event):
        if event.entity not in {"SourceDocument", "FinancialFiling"}:
            return
        if any(item.masked or item.truncated for item in event.fields):
            raise HistoryError("INCOMPLETE_SAFE_EVENT")
        fields = {item.field: item.value for item in event.fields}
        if len(fields) != len(event.fields) or not event.actor:
            raise HistoryError("INVALID_EVENT")
        entity_id = int(event.entity_id.val)
        trace = [{"entity_type": node.entity_type, "entity_id": node.entity_id,
                  "comment": node.comment, "kind": node.kind, "name": node.name}
                 for node in event.trace_chain]
        envelope = {"entity": event.entity, "entity_id": entity_id,
                    "kind": event.kind.value, "fields": fields,
                    "actor": event.actor, "trace_chain": trace}
        with closing(sqlite3.connect(self.path)) as db, db:
            if event.entity == "SourceDocument":
                self._source(db, envelope)
            else:
                self._filing(db, envelope)

    @staticmethod
    def _check_source(body):
        required = {"id", "filing_workspace", "source_key", "source_uri",
                    "content_sha256", "source_text", "supersedes_key"}
        if set(body) != required:
            raise HistoryError("INCOMPLETE_SOURCE")
        actual = hashlib.sha256(body["source_text"].encode("utf-8")).hexdigest()
        if actual != body["content_sha256"]:
            raise HistoryError("SOURCE_DIGEST_MISMATCH")

    def _source(self, db, event):
        if event["kind"] != "created":
            raise HistoryError("SOURCE_MUST_BE_A_NEW_DOCUMENT")
        body = {k: v for k, v in event["fields"].items() if k != "version"}
        self._check_source(body)
        workspace = int(body["filing_workspace"])
        if int(body["id"]) != event["entity_id"]:
            raise HistoryError("SOURCE_ID_MISMATCH")
        previous = db.execute("SELECT event_sha256 FROM source_record WHERE workspace_id=? AND source_id=?",
                              (workspace, event["entity_id"])).fetchone()
        if previous:
            if previous[0] != digest(event):
                raise HistoryError("CONFLICTING_SOURCE_REPLAY")
            return
        if body["supersedes_key"] != "NONE":
            parent = db.execute("SELECT 1 FROM source_record WHERE workspace_id=? AND source_key=?",
                                (workspace, body["supersedes_key"])).fetchone()
            if parent is None:
                raise HistoryError("MISSING_SOURCE_PREDECESSOR")
        db.execute("INSERT INTO source_record VALUES (?,?,?,?,?)",
                   (workspace, event["entity_id"], body["source_key"], canonical(body), digest(event)))

    def _filing(self, db, event):
        fields = event["fields"]
        if "snapshot_json" not in fields or "revision_number" not in fields:
            raise HistoryError("REVISION_ENVELOPE_REQUIRED")
        body = json.loads(fields["snapshot_json"])
        required = {"id", "filing_workspace", "filing_key", "reporting_period",
                    "revenue_minor", "currency_code", "source_document", "source_locator",
                    "revision_note", "revision_number", "source"}
        if set(body) != required:
            raise HistoryError("INCOMPLETE_FILING")
        for key in ("id", "filing_workspace", "revenue_minor", "source_document", "revision_number"):
            if type(body[key]) is not int or body[key] < (0 if key == "revenue_minor" else 1):
                raise HistoryError("INVALID_FILING_NUMBER")
        if body["id"] != event["entity_id"]:
            raise HistoryError("FILING_ID_MISMATCH")
        for key, value in fields.items():
            if key in {"snapshot_json", "version"}:
                continue
            if key not in body or str(body[key]) != value:
                raise HistoryError("EVENT_SNAPSHOT_MISMATCH")
        workspace, filing, revision = body["filing_workspace"], body["id"], body["revision_number"]
        existing = db.execute("SELECT event_sha256 FROM filing_revision WHERE workspace_id=? AND filing_id=? AND revision_number=?",
                              (workspace, filing, revision)).fetchone()
        if existing:
            if existing[0] != digest(event):
                raise HistoryError("CONFLICTING_REVISION_REPLAY")
            return
        previous = db.execute("SELECT revision_number, record_json, record_sha256 FROM filing_revision WHERE workspace_id=? AND filing_id=? ORDER BY revision_number DESC LIMIT 1",
                              (workspace, filing)).fetchone()
        if revision != (previous[0] + 1 if previous else 1):
            raise HistoryError("REVISION_GAP")
        if event["kind"] != ("updated" if previous else "created"):
            raise HistoryError("WRONG_MUTATION_KIND")
        if previous:
            old = json.loads(previous[1])["snapshot"]
            for key in ("filing_workspace", "filing_key", "reporting_period", "currency_code"):
                if body[key] != old[key]:
                    raise HistoryError("FILING_IDENTITY_CHANGED")
            for key in required - {"source"}:
                if body[key] != old[key] and key not in fields:
                    raise HistoryError("UNOBSERVED_SNAPSHOT_CHANGE")
        source = db.execute("SELECT body_json FROM source_record WHERE workspace_id=? AND source_id=?",
                            (workspace, body["source_document"])).fetchone()
        if source is None or json.loads(source[0]) != body["source"]:
            raise HistoryError("SOURCE_PROVENANCE_MISMATCH")
        self._check_source(body["source"])
        record = {"snapshot": body, "actor": event["actor"], "audit_trace": event["trace_chain"],
                  "event_sha256": digest(event), "previous_sha256": previous[2] if previous else "ROOT",
                  "captured_at": datetime.now(timezone.utc).isoformat()}
        db.execute("INSERT INTO filing_revision VALUES (?,?,?,?,?,?)",
                   (workspace, filing, revision, canonical(record), digest(event), digest(record)))

    def filing_history(self, workspace, filing, expected_revision, database_version):
        with closing(sqlite3.connect(self.path)) as db:
            rows = db.execute("SELECT record_json, record_sha256 FROM filing_revision WHERE workspace_id=? AND filing_id=? ORDER BY revision_number LIMIT 101",
                              (workspace, filing)).fetchall()
        if len(rows) > 100:
            raise HistoryError("HISTORY_LIMIT")
        if len(rows) != expected_revision or database_version != expected_revision:
            raise HistoryError("CAPTURE_GAP")
        result, previous = [], "ROOT"
        for index, (encoded, checksum) in enumerate(rows, 1):
            record = json.loads(encoded)
            body = record["snapshot"]
            if (digest(record) != checksum or record["previous_sha256"] != previous
                    or body["revision_number"] != index or body["id"] != filing
                    or body["filing_workspace"] != workspace):
                raise HistoryError("HISTORY_INTEGRITY_FAILURE")
            self._check_source(body["source"])
            result.append(record)
            previous = checksum
        return result

    def source_lineage(self, workspace, key):
        result, seen = [], set()
        with closing(sqlite3.connect(self.path)) as db:
            while key != "NONE":
                if key in seen or len(seen) >= 20:
                    raise HistoryError("SOURCE_LINEAGE_LIMIT_OR_CYCLE")
                seen.add(key)
                row = db.execute("SELECT body_json FROM source_record WHERE workspace_id=? AND source_key=?",
                                 (workspace, key)).fetchone()
                if row is None:
                    raise HistoryError("MISSING_SOURCE_PREDECESSOR")
                body = json.loads(row[0])
                self._check_source(body)
                if body["source_key"] != key or int(body["filing_workspace"]) != workspace:
                    raise HistoryError("SOURCE_SCOPE_MISMATCH")
                result.append(body)
                key = body["supersedes_key"]
        return list(reversed(result))
