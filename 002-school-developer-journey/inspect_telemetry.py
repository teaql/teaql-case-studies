"""Check real Collector file-exporter output; no SDK or backend credentials."""
import argparse
from collections import Counter
import json
from pathlib import Path


def require(condition, message):
    if not condition:
        raise ValueError(message)


def attributes(values):
    return {item["key"]: next(iter(item["value"].values())) for item in values}


def read_signal(directory, filename, resources, scopes, records, service):
    result = []
    for line in (directory / filename).read_text().splitlines():
        for resource in json.loads(line).get(resources, []):
            values = attributes(resource.get("resource", {}).get("attributes", []))
            if values.get("service.name") != service:
                continue
            for scope in resource.get(scopes, []):
                require(scope.get("scope", {}).get("name") == "io.teaql.runtime", "Unexpected instrumentation scope")
                result.extend(scope.get(records, []))
    require(result, "Missing " + filename + " for the selected service")
    return result


def inspect(directory, service, forbidden=()):
    spans = read_signal(directory, "traces.jsonl", "resourceSpans", "scopeSpans", "spans", service)
    logs = read_signal(directory, "logs.jsonl", "resourceLogs", "scopeLogs", "logRecords", service)
    metrics = read_signal(directory, "metrics.jsonl", "resourceMetrics", "scopeMetrics", "metrics", service)
    identities = {(span["traceId"], span["spanId"]) for span in spans}
    require(len(identities) == len(spans), "Duplicate span identity")
    sql = [log for log in logs if "teaql.sql.debug" in attributes(log.get("attributes", []))]
    require(sql, "No actual SQL diagnostics")
    for log in sql:
        require((log.get("traceId"), log.get("spanId")) in identities, "SQL log has no received span")
        values = attributes(log["attributes"])
        require(values["teaql.sql.debug"].startswith("-- TeaQL MASKED; NOT REPLAYABLE"), "Unmasked SQL diagnostic")
    names = {metric["name"] for metric in metrics}
    require({"teaql.runtime.operation.count", "teaql.runtime.operation.duration"} <= names, "Missing operation metrics")
    for metric in metrics:
        for value in metric.values():
            if isinstance(value, dict):
                for point in value.get("dataPoints", []):
                    keys = set(attributes(point.get("attributes", [])))
                    require(not any("comment" in key or "purpose" in key or key.startswith("teaql.sql.")
                                    or key in {"teaql.trace_chain", "teaql.trace_path", "teaql.entity.id",
                                               "teaql.tenant.id", "teaql.user.id"} for key in keys),
                            "Free text or sensitive identity became a metric dimension")
    serialized = json.dumps([spans, logs, metrics])
    for canary in forbidden:
        require(canary not in serialized, "A declared masked value reached the Collector")
    sample = next((log for log in sql if attributes(log["attributes"]).get("teaql.intent.comment")
                   == "Read the school saved by this quick start"), None)
    require(sample is not None, "Missing received SQL for the actual School business query")
    values = attributes(sample["attributes"])
    return {"status": "PASS", "service": service, "spans": len(spans), "logs": len(logs),
            "sql_logs": len(sql), "metric_names_count": len(names), "metric_names": sorted(names),
            "span_families": dict(Counter(span["name"] for span in spans)),
            "all_sql_logs_have_received_spans": True,
            "sample": {"traceId": sample["traceId"], "spanId": sample["spanId"],
                       "sql": values["teaql.sql.debug"], "comment": values.get("teaql.intent.comment"),
                       "purpose": values.get("teaql.intent.purpose")}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--service", required=True)
    parser.add_argument("--forbid", action="append", default=[])
    options = parser.parse_args()
    print(json.dumps(inspect(options.directory, options.service, options.forbid), indent=2))
