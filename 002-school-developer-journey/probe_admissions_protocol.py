"""Development probe of the published Checker delta and trusted derived field."""
import argparse
import asyncio
import json
from pathlib import Path
from E import E
from Q import Q
from teaql.core import Value
from school_app import create_context, create_school, require


class ProbeRegistry:
    def __init__(self, base, events):
        self.base, self.events = base, events
        self.school = base.checker('School')
        require(self.school is not None, 'Preserve the generated School checker')

    def checker(self, entity):
        return self if entity == 'School' else self.base.checker(entity)

    def check_and_fix(self, context, record, location, results):
        self.events.append({'keys': sorted(record),
            'id': Value.from_any(record.get('id')).try_i64(),
            'version': Value.from_any(record.get('version')).try_i64(),
            'active': Value.from_any(record.get('active')).try_bool(),
            'capacity': Value.from_any(record.get('student_capacity')).try_i64(),
            'reviewedFieldSuppliedBeforeFix': 'reviewed_by_reference' in record})
        record['reviewed_by_reference'] = Value.from_any(context.require_resource('trusted_actor_reference'))
        self.school.check_and_fix(context, record, location, results)


async def main(options):
    fixture = json.loads(Path(__file__).with_name('school-fixture.json').read_text())
    context, service, audit = create_context(options.database)
    telemetry = context.runtime_telemetry(); events = []
    try:
        await context.ensure_schema()
        context.insert_resource('trusted_actor_reference', 'registry-probe-9').with_user_identifier('registry-probe-9')
        context.with_checker_registry(ProbeRegistry(context.get_resource('checker_registry'), events))
        await create_school(context, fixture)
        row = await (Q.schools().order_by_id_ascending().limit(1)
            .comment('Load one complete School after the trusted actor derivation probe')
            .purpose('Verify the published callback delta and derived field without generated-source discovery')
            .execute_for_one(context))
        row.update_student_capacity(700)
        await row.audit_as('Observe a capacity-only write delta after the derived create').save(context)
        current = await (Q.schools().order_by_id_ascending().limit(1)
            .comment('Read the actually persisted actor reference and updated capacity')
            .purpose('Capture exact current checker behavior for the later cross-field task')
            .execute_for_one(context))
        view = E.school(current)
        result = {'status': 'PASS', 'events': events, 'id': view.id().eval(), 'version': view.version().eval(),
            'active': view.active().eval(), 'capacity': view.student_capacity().eval(),
            'reviewedBy': view.reviewed_by_reference().eval(), 'committedAudits': audit.count}
        require(result['capacity'] == 700 and result['reviewedBy'] == 'registry-probe-9' and result['version'] == 2,
            'The exact context-derived value must persist through the public runtime')
    finally:
        try: await service.close()
        finally: await asyncio.to_thread(telemetry.shutdown)
    print('ADMISSIONS_PROBE_RESULT '+json.dumps(result,sort_keys=True))


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--database',type=Path,required=True)
    asyncio.run(main(p.parse_args()))
