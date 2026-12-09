"""Application-owned School task; generated domain libraries remain unchanged."""
from __future__ import annotations

import argparse
import asyncio
from datetime import date
import json
from pathlib import Path

from E import E
from Q import Q
from runtime_module import GENERATED_RUNTIME_MODULE
from teaql.provider.sqlite import create_sqlite_service
from teaql.runtime import UserContext
from teaql.core.request_intent import RequestIntentError


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


class AuditCounter:
    def __init__(self):
        self.count = 0

    async def on_safe_event(self, context, event):
        self.count += 1


def create_context(database):
    """One-time trusted assembly, outside the business functions below."""
    context = UserContext.new().install(GENERATED_RUNTIME_MODULE)
    service = create_sqlite_service(str(database))
    audit = AuditCounter()
    context.insert_resource("dataService", service).with_app_audit_event_sink(audit)
    context.disable_sql_log()
    return context, service, audit


async def create_school(context, fixture):
    platform = await (Q.platforms_minimal().with_id_is(1).limit(1)
        .comment("Load the seeded school platform")
        .purpose("Associate the new school with this application")
        .execute_for_one(context))
    require(platform is not None, "The generated startup must seed Platform 1")
    school = await (Q.schools()
        .comment("Initialize the Riverside School record")
        .purpose("Create the first school in this learning application")
        .new_entity(context))
    school.update_platform(platform)
    school.update_school_type_to_primary()
    school.update_name(fixture["name"])
    school.update_address(fixture["address"])
    school.update_established_date(date.fromisoformat(fixture["established_date"]))
    school.update_student_capacity(fixture["student_capacity"])
    school.update_active(fixture["active"])
    await school.audit_as("Create Riverside School for the developer quick start").save(context)
    return school


async def read_school(context, fixture):
    rows = await (Q.schools_minimal()
        .select_name().select_address().select_student_capacity()
        .with_name_is(fixture["name"]).order_by_id_ascending().limit(2)
        .comment("Read the school saved by this quick start")
        .purpose("Verify the selected school fields and persisted result")
        .execute_for_list(context))
    require(len(rows) == 1, "Exactly one Riverside School must be visible")
    school = E.school(rows[0])
    actual = {"id": school.id().eval(), "name": school.name().eval(),
              "address": school.address().eval(),
              "student_capacity": school.student_capacity().eval()}
    for field in ("name", "address", "student_capacity"):
        require(actual[field] == fixture[field], "Unexpected persisted " + field)
    require(actual["id"] > 0, "Saved School identity must be positive")
    return actual


async def negative_controls(context, fixture):
    failures = []
    for name, operation in [
        ("blank-purpose", lambda: Q.schools_minimal().limit(1)
            .comment("Reject missing business intent").purpose(" ").execute_for_list(context)),
        ("blank-comment", lambda: Q.schools_minimal().limit(1)
            .comment(" ").purpose("Verify that blank comments are rejected").execute_for_list(context)),
    ]:
        try:
            await operation()
        except RequestIntentError as error:
            message = str(error).lower()
            require("purpose" in message or "comment" in message or "intent" in message,
                    "Unexpected rejection for " + name + ": " + str(error))
            failures.append({"case": name, "error": type(error).__name__})
        else:
            raise RuntimeError(name + " must fail")
    school = await (Q.schools().with_name_is(fixture["name"]).limit(2)
        .comment("Load a complete school for the audit rejection control")
        .purpose("Verify a blank audit reason cannot persist a change")
        .execute_for_one(context))
    require(school is not None, "Audit control requires the saved school")
    school.update_address("This unaudited address must not persist")
    try:
        await school.audit_as(" ").save(context)
    except RequestIntentError as error:
        require(str(error).startswith("REQUEST_COMMENT_REQUIRED:"),
                "Unexpected blank-audit rejection: " + str(error))
        failures.append({"case": "blank-audit", "error": type(error).__name__})
    else:
        raise RuntimeError("Blank audit reason must fail")
    return failures


async def run(options):
    fixture = json.loads(options.fixture.read_text())
    context, service, audit = create_context(options.database)
    telemetry = context.runtime_telemetry()
    try:
        await context.ensure_schema()
        seed_audits = audit.count
        await context.ensure_schema()
        require(audit.count == seed_audits, "Repeated schema readiness must not duplicate seed writes")
        if options.phase == "create":
            await create_school(context, fixture)
            require(audit.count > seed_audits, "The school save must emit its committed audit event")
        failures = await negative_controls(context, fixture) if options.phase == "controls" else []
        actual = await read_school(context, fixture)
        result = {"status": "PASS", "phase": options.phase, "school": actual,
                  "seed_audits": seed_audits, "committed_audits": audit.count,
                  "repeat_seed_audits": 0, "rejections": failures}
    finally:
        await service.close()
        await asyncio.to_thread(telemetry.shutdown)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--fixture", type=Path, default=Path(__file__).with_name("school-fixture.json"))
    parser.add_argument("--phase", choices=("create", "read", "controls"), required=True)
    asyncio.run(run(parser.parse_args()))
