"""Development probe: trace real SQLite readiness, without modifying the runtime."""
import argparse
import asyncio
import json
from pathlib import Path
import re
import sqlite3
from unittest.mock import patch
from Q import Q
from school_app import create_context


async def read_health(context):
    rows = await (Q.schools_minimal().limit(1)
        .comment('Probe School storage without implicit application bootstrap')
        .purpose('Observe the actual ordinary-query boundary before and after readiness')
        .execute_for_list(context))
    return {'rows': len(rows)}


def schema(database):
    if not database.exists(): return {'tables': [], 'schemaVersion': 0}
    with sqlite3.connect(database.resolve().as_uri()+'?mode=ro', uri=True) as db:
        return {'tables': [list(r) for r in db.execute("SELECT name,sql FROM sqlite_schema WHERE type='table' ORDER BY name")],
                'schemaVersion': db.execute('PRAGMA schema_version').fetchone()[0]}


async def execute(options):
    trace = []; real_connect = sqlite3.connect; connections = []
    def connect(*args, **kwargs):
        connection = real_connect(*args, **kwargs); connections.append(True)
        connection.set_trace_callback(lambda sql: trace.append(re.sub(r"'(?:[^']|'')*'", '?', sql)))
        return connection
    phases = []
    for name, action in [('cold-query', 'query'), ('first-ensure', 'ensure'),
                         ('warm-query', 'query'), ('restart-ensure', 'ensure')]:
        before = schema(options.database); start = len(trace); result = {}; calls = len(connections)
        with patch('sqlite3.connect', connect):
            context, service, audit = create_context(options.database)
            telemetry = context.runtime_telemetry()
            try:
                if action == 'query':
                    try: result = await read_health(context)
                    except Exception as error:
                        result = {'errorType': type(error).__name__, 'diagnostic': str(error)}
                else:
                    await context.ensure_schema(); result['firstAudits'] = audit.count
                    boundary = len(trace); await context.ensure_schema()
                    result['repeatAudits'] = audit.count-result['firstAudits']
                    result['repeatTrace'] = trace[boundary:]
                result['totalAudits'] = audit.count
            finally:
                try: await service.close()
                finally: await asyncio.to_thread(telemetry.shutdown)
        phases.append({'phase': name, 'value': result, 'trace': trace[start:],
                       'connectionsOpened': len(connections)-calls,
                       'before': before, 'after': schema(options.database)})
    print('READINESS_PROBE_RESULT '+json.dumps({'status': 'OBSERVED', 'phases': phases}, sort_keys=True))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', type=Path, required=True)
    asyncio.run(execute(parser.parse_args()))
