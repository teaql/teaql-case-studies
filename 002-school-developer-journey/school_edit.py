"""Load the complete current School, edit one field and save with an audit reason."""
from __future__ import annotations
import argparse
import asyncio
import json
from pathlib import Path
from Q import Q
from school_app import create_context, read_school, require


async def change_address(context, identity, address, reason):
    school = await (Q.schools().with_id_is(identity).limit(2)
        .comment("Load the current School for its address correction")
        .purpose("Preserve the original version and complete fields for audited editing")
        .execute_for_one(context))
    if school is None:
        return False
    school.update_address(address)
    await school.audit_as(reason).save(context)
    return True


async def run(options):
    fixture = json.loads(options.fixture.read_text())
    context, service, audit = create_context(options.database)
    telemetry = context.runtime_telemetry()
    try:
        await context.ensure_schema()
        expected = dict(fixture, address=fixture["updated_address"])
        if options.phase in ("update", "reject", "missing"):
            reason = " " if options.phase == "reject" else "Correct Riverside School's address after staff review"
            identity = 999999 if options.phase == "missing" else options.identity
            before = audit.count
            if options.phase == "reject":
                from teaql.core.request_intent import RequestIntentError
                try:
                    await change_address(context, identity, "Unaudited change must not persist", reason)
                except RequestIntentError as error:
                    require(str(error).startswith("REQUEST_COMMENT_REQUIRED:"), str(error))
                else:
                    raise RuntimeError("A blank audit reason must be rejected")
                require(audit.count == before, "Rejected edit must emit no committed audit")
            else:
                changed = await change_address(context, identity, expected["address"], reason)
                require(changed == (options.phase == "update"), "Not-found behavior must be explicit")
                require(audit.count - before == (1 if changed else 0), "Only a committed School edit emits one audit")
        actual = await read_school(context, expected)
        print(json.dumps({"status": "PASS", "phase": options.phase, "school": actual,
                          "committed_audits": audit.count}, sort_keys=True))
    finally:
        await service.close()
        await asyncio.to_thread(telemetry.shutdown)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--identity", type=int, default=1)
    parser.add_argument("--fixture", type=Path, default=Path(__file__).with_name("school-fixture.json"))
    parser.add_argument("--phase", choices=("update", "read", "reject", "missing"), required=True)
    asyncio.run(run(parser.parse_args()))
