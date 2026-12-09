"""Run the ordinary School task through the optional standard telemetry module."""
import argparse
import asyncio
import json
from pathlib import Path
import sys

from school_app import create_context, create_school, read_school, require


async def run(options):
    fixture = json.loads(Path(__file__).with_name("school-fixture.json").read_text())
    context, service, audit = create_context(options.database)
    telemetry = context.runtime_telemetry()
    try:
        await context.ensure_schema()
        first_seed = audit.count
        await context.ensure_schema()
        require(audit.count == first_seed, "Repeated readiness must not duplicate seed")
        await create_school(context, fixture)
        first = await read_school(context, fixture)
        second = await read_school(context, fixture)
        require(first == second, "The two real Q/E reads must agree")
        require(not context.sql_logs(), "Ordinary SQL retention remains disabled")
        await asyncio.to_thread(telemetry.flush)
        result = {"status": "PASS", "school": first, "reads": 2, "seed_audits": first_seed,
                  "committed_audits": audit.count, "repeat_seed_audits": 0,
                  "telemetry": type(telemetry).__name__,
                  "sdk_loaded": any(name.startswith("opentelemetry.sdk") for name in sys.modules),
                  "ordinary_sql_logs": len(context.sql_logs())}
    finally:
        await service.close()
        await asyncio.to_thread(telemetry.shutdown)
    if hasattr(telemetry, "health"):
        result["export_health"] = telemetry.health()
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True)
    asyncio.run(run(parser.parse_args()))
