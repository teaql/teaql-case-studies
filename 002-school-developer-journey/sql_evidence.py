"""Bounded application projection, taken from current Python Debug Assist."""
from dataclasses import asdict, dataclass
from enum import Enum
import json
from typing import Optional, Sequence
from teaql.runtime import SqlLogEntry, SqlLogOperation
from teaql.core import TraceNode


@dataclass(frozen=True)
class SafeSQLExecutionEvidence:
    operation: SqlLogOperation
    parameterized_sql: str
    parameter_count: int
    elapsed_micros: int
    result_count: Optional[int]
    affected_rows: Optional[int]
    result_summary: str
    trace_chain: tuple[TraceNode, ...]
    trace_path: tuple[TraceNode, ...]


def safe_sql_evidence(entries: Sequence[SqlLogEntry]):
    return [SafeSQLExecutionEvidence(
        operation=entry.operation, parameterized_sql=entry.sql,
        parameter_count=len(entry.params),
        elapsed_micros=int(entry.elapsed.total_seconds() * 1_000_000),
        result_count=entry.result_count, affected_rows=entry.affected_rows,
        result_summary=entry.result_summary, trace_chain=tuple(entry.trace_chain),
        trace_path=tuple(entry.trace_path)) for entry in entries]


def json_value(value):
    def encode(item):
        if isinstance(item, Enum): return item.value
        raise TypeError('No arbitrary-object string conversion in public evidence: '
            +type(item).__module__+'.'+type(item).__name__)
    return json.loads(json.dumps(value, default=encode))


def public_sql(entries):
    return json_value([asdict(entry) for entry in safe_sql_evidence(entries)])
