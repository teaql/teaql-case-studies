"""Independent business oracle and Langfuse dataset evaluation."""
import json
import sqlite3

from services import eventually, langfuse

DATASET = "five-unit-reservation"
RUN = "approved-buyers"


def database(db):
    with sqlite3.connect(f"file:{db}?mode=ro", uri=True) as connection:
        connection.row_factory = sqlite3.Row
        stock = connection.execute("SELECT available_quantity FROM stock_balance_data").fetchall()
        receipts = connection.execute("""
            SELECT o.order_number AS 'order', p.requested_quantity AS quantity, r.id AS receipt,
                   r.remaining_quantity AS remaining, r.submission_key AS submission
            FROM stock_reservation_data r
            JOIN reservation_proposal_data p ON p.id = r.reservation_proposal AND p.tenant_code = r.tenant_code
            JOIN customer_order_data o ON o.id = p.customer_order AND o.tenant_code = p.tenant_code
            WHERE p.buyer_approved = 1 AND p.submission_key = r.submission_key""").fetchall()
        total = connection.execute("SELECT count(*) FROM stock_reservation_data").fetchone()[0]
    assert len(stock) == 1 and total == len(receipts)
    return {"available": stock[0][0], "receipts": [dict(row) for row in receipts]}


def record_input(env, operation, review):
    payload = {"operation": operation, **review}
    expected = {"committedReceipts": 1, "remaining": 1}
    item = langfuse(env, "dataset-items", {"datasetName": DATASET, "input": payload, "expectedOutput": expected})
    saved = langfuse(env, "dataset-items/" + item["id"])
    assert saved["input"] == payload and saved["expectedOutput"] == expected
    return item["id"]


def dataset(env, reviews):
    langfuse(env, "v2/datasets", {"name": DATASET, "description": "Two approved orders compete for five units."})
    return {order: record_input(env, "reserve", review) for order, review in reviews.items()}


def trace_result(env, trace_id, status, write):
    def read():
        record = langfuse(env, "traces/" + trace_id)
        tools = [item for item in record["observations"]
                 if item["type"] == "TOOL" and item["name"] == "submitReservation"]
        assert len(tools) == 1 and record["id"] == trace_id
        root = tools[0]
        output = root["output"]
        if isinstance(output, str):
            output = json.loads(output)
        assert output == {"status": status}, (output, status)
        sql = sorted(item["name"] for item in record["observations"] if item["parentObservationId"] == root["id"])
        assert "teaql.select" in sql
        assert ("teaql.insert" in sql) == write and ("teaql.update" in sql) == write, (write, sql)
        return {"trace": trace_id, "outcome": status, "sqlChildren": sql}
    return eventually(read)


def evaluate(env, items, traces, oracle):
    health = langfuse(env, "health")
    assert health["status"] == "OK" and health["version"] == "3.160.0"
    [receipt] = oracle["receipts"]
    assert oracle["available"] == receipt["remaining"] == 1 and receipt["quantity"] == 4
    winner = receipt["order"]
    outcomes = {}
    for label, trace_id in traces.items():
        status = "OK" if label in (winner, "retry") else "OUT_OF_STOCK"
        result = trace_result(env, trace_id, status, write=label == winner)
        langfuse(env, "dataset-run-items", {"datasetItemId": items[label], "runName": RUN, "traceId": trace_id})
        score = langfuse(env, "scores", {"traceId": trace_id, "name": "matches-inventory-oracle",
                         "dataType": "NUMERIC", "value": 1, "comment": "Tool outcome and SQL operations match SQLite."})

        def read_score():
            stored = langfuse(env, "v2/scores/" + score["id"])
            assert stored["traceId"] == trace_id and stored["value"] == 1
        eventually(read_score)
        outcomes[label] = {**result, "datasetItem": items[label], "score": 1, "scoreId": score["id"]}

    dataset_id = langfuse(env, "v2/datasets/" + DATASET)["id"]
    def read_run():
        entries = langfuse(env, f"dataset-run-items?datasetId={dataset_id}&runName={RUN}")["data"]
        assert {(i["datasetItemId"], i["traceId"]) for i in entries} == {(items[k], v) for k, v in traces.items()}
    eventually(read_run)
    return {"version": health["version"], "dataset": DATASET, "run": RUN, "items": outcomes}
