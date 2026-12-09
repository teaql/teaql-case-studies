"""Real negative control: the ordinary-read detector rejects implicit readiness."""
import argparse
import asyncio
import json
from pathlib import Path
from unittest.mock import patch
from school_app import create_context, require
from school_readiness import SQLiteTrace, storage_read, prepare_application, require_read_only


async def run(database):
    trace = SQLiteTrace(); events = []; detected = None
    with patch('sqlite3.connect', trace.connect):
        context, service, audit = create_context(database)
        telemetry = context.runtime_telemetry()
        try:
            # Deliberately wrong health implementation; execute real reconciliation.
            await prepare_application(context)
            await storage_read(context)
            try: require_read_only(trace)
            except RuntimeError as error:
                require(str(error) == 'Observe actual ordinary reads without DDL', 'Exact unchanged read gate rejection')
                detected = str(error)
            else: raise RuntimeError('The read gate accepted implicit health-time DDL')
            require(trace.kinds()['ddl'] >= 5 and trace.kinds()['selects'] >= 1
                and trace.kinds()['mutations'] == audit.count == 0, 'Real schema guards, read and unchanged modeled seeds')
        finally:
            try: await service.close(); events.append('provider-closed')
            finally: await asyncio.to_thread(telemetry.shutdown); events.append('telemetry-stopped')
    require(events == ['provider-closed', 'telemetry-stopped'], 'Real negative-control cleanup')
    print('BAD_HEALTH_CONTROL_RESULT '+json.dumps({'status': 'PASS', 'rejected': detected,
        'kinds': trace.kinds(), 'sql': trace.sql, 'committedAudits': audit.count, 'cleanupEvents': events}, sort_keys=True))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('--database', type=Path, required=True)
    asyncio.run(run(parser.parse_args().database))
