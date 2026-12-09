"""Compose one application logger, then run the same bounded native School read."""
import argparse
import asyncio
import json
from pathlib import Path
from runtime_module import GENERATED_RUNTIME_MODULE
from teaql.provider.sqlite import create_sqlite_service
from teaql.runtime import RuntimeLogger, UserContext
from school_app import require
from school_diagnostics import private_lookup


async def run(options):
    # This is one-time trusted application setup, not part of a Q payload.
    logger = RuntimeLogger(log_name=options.log_name,
        model_names=('school-management-service',), working_directory=options.log_root,
        log_format=options.app_format)
    context = UserContext.new(runtime_logger=logger).install(GENERATED_RUNTIME_MODULE)
    service = create_sqlite_service(str(options.database))
    context.insert_resource('dataService', service)
    telemetry = context.runtime_telemetry()
    try:
        private = json.loads(Path(__file__).with_name('diagnostics-fixture.json').read_text())
        rows = await private_lookup(context, private['address'])
        require(len(rows) == 1, 'The same committed School must be returned in either presentation')
        result = {'status': 'PASS', 'rows': len(rows), 'log_name': logger.log_name,
            'log_format': logger.log_format, 'max_size_bytes': logger.max_size,
            'max_closed_files': logger.max_files, 'stream': logger.stream,
            'path': str(logger.path) if logger.path is not None else None}
    finally:
        await service.close()
        await asyncio.to_thread(telemetry.shutdown)
    print('LOGGING_RESULT '+json.dumps(result, sort_keys=True))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', type=Path, required=True)
    parser.add_argument('--log-root', type=Path, required=True)
    parser.add_argument('--log-name'); parser.add_argument('--app-format')
    asyncio.run(run(parser.parse_args()))
