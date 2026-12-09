"""Explicit startup readiness and ordinary bounded reads on real SQLite."""
import argparse
import asyncio
import json
from pathlib import Path
import re
import sqlite3
from unittest.mock import patch
from Q import Q
from school_app import create_context, create_school, read_school, require

PHASES = ['cold-read', 'bootstrap', 'warm-read', 'repeat-bootstrap',
          'create-business', 'restart', 'restart-bootstrap', 'startup-error']


async def storage_read(context):
    rows = await (Q.schools_minimal().limit(1)
        .comment('Check bounded School storage without running startup reconciliation')
        .purpose('Keep ordinary reads separate from application readiness ownership')
        .execute_for_list(context))
    return len(rows)


async def prepare_application(context):
    await context.ensure_schema()


def require_read_only(trace, start=0):
    require(trace.kinds(start)['ddl'] == 0 and trace.kinds(start)['selects'] >= 1,
            'Observe actual ordinary reads without DDL')


class SQLiteTrace:
    """Instrumentation delegates every connection/statement to the real driver."""
    def __init__(self):
        self.real_connect = sqlite3.connect
        self.sql = []
        self.connections = 0

    def connect(self, *args, **kwargs):
        connection = self.real_connect(*args, **kwargs)
        self.connections += 1
        connection.set_trace_callback(lambda statement: self.sql.append(
            re.sub(r"'(?:[^']|'')*'", '?', statement)))
        return connection

    def kinds(self, start=0):
        statements = self.sql[start:]
        without_comment = [re.sub(r'^/\*.*?\*/\s*', '', s, flags=re.S).lstrip().upper() for s in statements]
        return {'ddl': sum(s.startswith(('CREATE ', 'ALTER ', 'DROP ')) for s in without_comment),
                'mutations': sum(s.startswith(('INSERT ', 'UPDATE ', 'DELETE ', 'REPLACE ')) for s in without_comment),
                'selects': sum(s.startswith('SELECT ') for s in without_comment)}


async def run(options):
    fixture = json.loads(Path(__file__).with_name('school-fixture.json').read_text())
    trace = SQLiteTrace(); result = {}; events = []
    with patch('sqlite3.connect', trace.connect):
        context, service, audit = create_context(options.database)
        telemetry = context.runtime_telemetry()
        require(trace.connections == 0 and not trace.sql and audit.count == 0,
                'Passive module/context assembly must not open SQLite or bootstrap')
        try:
            if options.phase == 'cold-read':
                try:
                    await storage_read(context)
                except Exception as error:
                    require(type(error).__name__ == 'TransportError'
                        and str(error) == 'Transport error: no such table: school_data',
                        'Preserve the precise native cold storage failure')
                    result = {'outcome': 'unready', 'errorType': type(error).__name__,
                              'errorModule': type(error).__module__, 'diagnostic': str(error)}
                else:
                    raise RuntimeError('Missing schema must not become a successful empty list')
                require(audit.count == 0 and trace.kinds()['ddl'] == 0, 'A failed ordinary read must not bootstrap')
            elif options.phase in {'bootstrap', 'repeat-bootstrap', 'restart-bootstrap'}:
                await prepare_application(context)
                first_audits = audit.count; boundary = len(trace.sql)
                await prepare_application(context)
                repeat = {'audits': audit.count-first_audits, 'sql': trace.sql[boundary:], 'kinds': trace.kinds(boundary)}
                require(repeat['audits'] == 0 and repeat['kinds']['mutations'] == 0
                    and repeat['kinds']['ddl'] >= 5, 'Repeated readiness may inspect schema, but cannot reseed')
                require(first_audits == (3 if options.phase == 'bootstrap' else 0), 'Exact bootstrap audit behavior')
                result = {'outcome': 'ready', 'firstAudits': first_audits, 'repeat': repeat,
                          'visibleSchools': await storage_read(context)}
            elif options.phase == 'startup-error':
                try:
                    await prepare_application(context)
                except Exception as error:
                    require('unable to open database file' in str(error).lower(), 'Require the actual invalid SQLite path failure')
                    result = {'outcome': 'startup-failed', 'errorType': type(error).__name__,
                              'errorModule': type(error).__module__, 'diagnostic': str(error)}
                else:
                    raise RuntimeError('Startup must propagate the real provider failure')
                require(audit.count == 0, 'Failed startup cannot emit committed seed audits')
            else:
                read_start = 0
                if options.phase == 'create-business':
                    await create_school(context, fixture)
                    require(audit.count == 1, 'Business save has one committed audit, no startup reseed')
                    guards = [s for s in trace.sql if s.startswith('CREATE ')]
                    require(len(guards) == trace.kinds()['ddl'] == 2 and all(s.startswith(
                        'CREATE TABLE IF NOT EXISTS teaql_id_space (') for s in guards),
                        'Only the two observed internal allocator guards may occur during this write')
                    result['writeAllocatorGuards'] = guards
                    read_start = len(trace.sql)
                    result['school'] = await read_school(context, fixture)
                else:
                    require(audit.count == 0, 'Ordinary reads cannot deliver bootstrap audits')
                    if options.phase == 'restart': result['school'] = await read_school(context, fixture)
                result.update(outcome='ready', visibleSchools=await storage_read(context))
                require_read_only(trace, read_start)
                result['ordinaryReadKinds'] = trace.kinds(read_start)
                if options.phase != 'create-business':
                    require(trace.kinds()['mutations'] == 0, 'Ordinary read must not mutate persistence')
        except Exception as error:
            print('SCHOOL_READINESS_FAILURE '+json.dumps({'phase': options.phase,
                'errorType': type(error).__name__, 'diagnostic': str(error),
                'sql': trace.sql, 'kinds': trace.kinds(), 'audits': audit.count}, sort_keys=True), flush=True)
            raise
        finally:
            try:
                events.append('provider-close-start'); await service.close(); events.append('provider-close-finished')
            finally:
                events.append('telemetry-shutdown-start'); await asyncio.to_thread(telemetry.shutdown)
                events.append('telemetry-shutdown-finished')
    require(events == ['provider-close-start', 'provider-close-finished',
        'telemetry-shutdown-start', 'telemetry-shutdown-finished'], 'Await real cleanup before reporting')
    result.update(status='PASS', phase=options.phase, committedAudits=audit.count,
        sql=trace.sql, kinds=trace.kinds(), connectionsOpened=trace.connections,
        passiveAssemblyConnections=0, cleanupEvents=events, cleanupAwaited=True)
    print('SCHOOL_READINESS_RESULT '+json.dumps(result, sort_keys=True))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', type=Path, required=True)
    parser.add_argument('--phase', choices=PHASES, required=True)
    asyncio.run(run(parser.parse_args()))
