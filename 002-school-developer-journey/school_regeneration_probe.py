"""Use the actual newly generated website API, then read it in another process."""
import argparse
import asyncio
import json
from pathlib import Path
from E import E
from Q import Q
from school_app import create_context, require


async def run(options):
    website = json.loads(Path(__file__).with_name('regeneration-fixture.json').read_text())['website']
    context, service, audit = create_context(options.database); telemetry = context.runtime_telemetry()
    events = []; result = {'phase': options.phase}
    try:
        context.enable_mutation_sql_log()
        if options.phase == 'roundtrip':
            entity = await (Q.schools().with_id_is(1).limit(1)
                .comment('Load the complete current School before adopting its newly generated website API')
                .purpose('Preserve all existing fields and original version while setting the reviewed optional field')
                .execute_for_one(context))
            require(entity is not None and E.school(entity).website().eval() is None
                and E.school(entity).version().eval() == 2, 'Require the actual loaded NULL and original version')
            result['beforeWebsite'] = None
            entity.update_website(website)
            await entity.audit_as('Adopt the reviewed School website after additive model regeneration').save(context)
        selected = await (Q.schools_minimal().with_id_is(1).select_website().limit(1)
            .comment('Read the explicitly selected optional website through its new generated API')
            .purpose('Verify the reviewed field value, loaded state and persistence after regeneration')
            .execute_for_one(context))
        require(selected is not None, 'The saved School must remain visible')
        view = E.school(selected)
        result.update(id=view.id().eval(), version=view.version().eval(), website=view.website().eval())
        require(result['id'] == 1 and result['version'] == 3 and result['website'] == website, 'Actual new-field round trip')
        mutations = [{'sql': entry.sql, 'affectedRows': entry.affected_rows, 'parameterCount': len(entry.params)}
            for entry in context.sql_logs()]
        require(audit.count == (1 if options.phase == 'roundtrip' else 0)
            and len(mutations) == (1 if options.phase == 'roundtrip' else 0), 'Only the audited website save may write')
        if mutations:
            require(mutations[0]['affectedRows'] == 1 and 'website = ?' in mutations[0]['sql']
                and 'WHERE id = ? AND version = ?' in mutations[0]['sql'], 'Real guarded website update required')
        result.update(committedAudits=audit.count, mutations=mutations)
    finally:
        try: await service.close(); events.append('provider-closed')
        finally: await asyncio.to_thread(telemetry.shutdown); events.append('telemetry-stopped')
    require(events == ['provider-closed', 'telemetry-stopped'], 'Await real resource cleanup')
    print('REGENERATION_FIELD_RESULT '+json.dumps({'status': 'PASS', **result, 'cleanupEvents': events}, sort_keys=True))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('--database', type=Path, required=True)
    parser.add_argument('--phase', choices=['roundtrip', 'restart'], required=True)
    asyncio.run(run(parser.parse_args()))
