"""Registered application Fix/Checker composition, preserving generated checks."""
from __future__ import annotations
import argparse
import asyncio
from copy import deepcopy
import json
from pathlib import Path
from Q import Q
from teaql.core import Value
from teaql.runtime.i18n import CheckException, CheckResult, I18nCatalog, ObjectLocation, UnsupportedLocaleError
from school_app import create_context, create_school, read_school, require


class NormalizeSchoolName:
    def __init__(self, events):
        self.events = events

    def apply(self, record):
        name = Value.from_any(record.get("name")).try_text()
        normalized = " ".join(name.split()) if name is not None else None
        if normalized is not None:
            record["name"] = Value.from_any(normalized)
        self.events.append({"stage":"app-fix","nameSupplied":"name" in record,"beforeName":name,"afterName":normalized})


class SchoolCapacityCheck:
    def __init__(self, events):
        self.events = events

    def check(self, record, location, results):
        before = deepcopy(record)
        capacity = Value.from_any(record.get("student_capacity")).try_i64()
        name = Value.from_any(record.get("name")).try_text()
        if capacity is not None and capacity > 1000:
            results.append(CheckResult("max",(location or ObjectLocation()).property("student_capacity"),
                input_value=capacity,system_value=1000,entity_type="School"))
        require(record == before, "The application Checker must remain read-only")
        self.events.append({"stage":"app-check","nameSupplied":"name" in record,"capacitySupplied":"student_capacity" in record,"observedName":name,"capacity":capacity,"readOnly":True})


class OrderedSchoolRules:
    def __init__(self, base, events):
        self.base = base
        self.fix = NormalizeSchoolName(events)
        self.checker = SchoolCapacityCheck(events)

    def check_and_fix(self, context, record, location, results):
        self.fix.apply(record)
        # Preserve every generated rule and generated Fix; never replace the base.
        self.base.check_and_fix(context, record, location, results)
        self.checker.check(record, location, results)


class ApplicationCheckerRegistry:
    def __init__(self, base, events):
        self.base = base
        generated = base.checker("School")
        require(generated is not None,"The generated School checker must remain installed")
        self.school = OrderedSchoolRules(generated, events)

    def checker(self, entity):
        return self.school if entity == "School" else self.base.checker(entity)


async def current_school(context, fixture):
    school = await (Q.schools().with_name_is(fixture["name"]).limit(2)
        .comment("Load complete current School for the rule rejection control")
        .purpose("Validate custom rules without reconstructing identity or version").execute_for_one(context))
    require(school is not None,"The rule control requires the saved School")
    return school


async def run(options):
    fixture=json.loads(options.fixture.read_text());context,service,audit=create_context(options.database)
    telemetry=context.runtime_telemetry();events=[];violations=[]
    try:
        base=context.get_resource("checker_registry")
        require(base is not None,"Keep the generated registry; do not install an empty replacement")
        context.with_checker_registry(ApplicationCheckerRegistry(base,events))
        catalog=I18nCatalog.from_dict(json.loads(options.catalog.read_text()),I18nCatalog.builtin())
        context.install_i18n_catalog(catalog)
        await context.ensure_schema();seeds=audit.count
        await context.ensure_schema();require(audit.count==seeds,"Repeated readiness must not duplicate seeds")
        padded={**fixture,"name":"  Riverside   Primary   School  "}
        await create_school(context,padded)
        successful_audits=audit.count-seeds
        require(successful_audits==1,"The successful School save must emit its actual committed audit")
        saved=await read_school(context,fixture)
        require([e["stage"] for e in events]==["app-fix","app-check"],"One registered ordered application Fix/Checker pair must run")
        require(events[0]["beforeName"]==padded["name"] and events[1]["observedName"]==fixture["name"],"Checker must see the registered Fix result")
        positive_events=list(events)
        for locale in ("en","zh-CN"):
            context.set_locale_code(locale)
            school=await current_school(context,fixture)
            school.update_student_capacity(2000)
            before=audit.count;context.enable_mutation_sql_log()
            try:
                await school.audit_as("Reject School capacity above the application limit").save(context)
            except CheckException as error:
                require([v.rule_id for v in error.violations]==["max"],"Only the intended stable capacity rule should reject")
                require("student_capacity" in error.violations[0].location.model_path,"Preserve the canonical model path")
                require(not context.sql_logs() and audit.count==before,"Rejected checks must reach no mutation SQL or committed audit")
                violations.append({"locale":locale,"ruleIds":[v.rule_id for v in error.violations],"message":str(error),
                    "wire":[v.to_wire() for v in error.violations],"mutationSql":0,"committedAudits":0})
            else:
                raise RuntimeError("Capacity above the application limit was accepted")
            require(await read_school(context,fixture)==saved,"Rejected rule changed stored business state")
        require(violations[0]["message"]!=violations[1]["message"],"English/Chinese presentation must differ while rule identity stays stable")
        previous=context.language()
        try:
            context.set_locale_code("xx-unsupported")
        except UnsupportedLocaleError:
            require(context.language()==previous,"Unsupported locale must preserve previous context locale")
        else:
            raise RuntimeError("Unsupported locale was accepted")
        context.set_locale_code("en")
        school=await current_school(context,fixture)
        before=audit.count;context.enable_mutation_sql_log()
        try:
            school.update_name(None)
            await school.audit_as("Verify the generated required-name checker is preserved").save(context)
        except CheckException as error:
            require(any(v.rule_id.lower()=="required" and "name" in v.location.model_path for v in error.violations),"Retain the generated required-name rule")
            require(not context.sql_logs() and audit.count==before,"Generated rejection must remain before persistence/audit")
            generated_rejection={"ruleIds":[v.rule_id for v in error.violations],"mutationSql":0,"committedAudits":0}
        else:
            raise RuntimeError("The required non-null name was incorrectly accepted")
        require(await read_school(context,fixture)==saved,"Generated rule rejection changed the stored row")
        result={"status":"PASS","school":saved,"orderedPositiveEvents":positive_events,"allRuleEvents":events,
                "localeViolations":violations,"unsupportedLocalePreserved":previous,"generatedRequiredRulePreserved":generated_rejection,
                "successfulSchoolAudits":successful_audits,"repeatSeedAudits":0}
    finally:
        await service.close()
        await asyncio.to_thread(telemetry.shutdown)
    print("SCHOOL_RULES_RESULT "+json.dumps(result,ensure_ascii=False,sort_keys=True))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--database",type=Path,required=True);p.add_argument("--catalog",type=Path,required=True);p.add_argument("--fixture",type=Path,default=Path(__file__).with_name("school-fixture.json"));asyncio.run(run(p.parse_args()))
