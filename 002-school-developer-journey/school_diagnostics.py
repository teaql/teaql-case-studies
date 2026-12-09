"""Follow an actual selected School graph without exposing private bindings."""
import argparse
import asyncio
from dataclasses import asdict
import json
from pathlib import Path
from E import E
from Q import Q
from runtime_module import GENERATED_RUNTIME_MODULE
from teaql.provider.sqlite import create_sqlite_service
from teaql.runtime import UserContext
from school_app import create_school, require
from sql_evidence import json_value, public_sql

ROOT_COMMENT = 'Load the campus diagnostic view'
CHILD_COMMENT = 'Load bounded schools belonging to this campus'
TYPE_COMMENT = 'Load each selected school type'
PURPOSE = 'Explain the campus school view through native execution evidence'


class SafeAuditCapture:
    """Application-owned safe sink, independent of optional telemetry export."""
    def __init__(self): self.events = []

    async def on_safe_event(self, context, event):
        # SafeAuditEvent also carries opaque governance metadata; it is not a
        # general JSON document. Project only the fields this application uses.
        self.events.append({'kind': event.kind.value, 'entity': event.entity,
            'fields': [asdict(field) for field in event.fields]})


async def campus_view(context):
    types = (Q.school_types_minimal().select_name().limit(2)
        .comment(TYPE_COMMENT))
    schools = (Q.schools_minimal().select_name()
        .select_school_type_with(types).order_by_id_ascending().limit(2)
        .comment(CHILD_COMMENT))
    rows = await (Q.platforms_minimal().with_id_is(1).select_name()
        .select_school_list_with(schools).limit(1)
        .comment(ROOT_COMMENT).purpose(PURPOSE).execute_for_list(context))
    require(len(rows) == 1, 'One seeded campus')
    platform = E.platform(rows[0])
    require(platform.school_list().size().eval() == 1, 'One saved school in selected relation')
    return {'platform': platform.name().eval(),
        'school': platform.school_list().first().name().eval(),
        'school_type': platform.school_list().first().school_type().name().eval()}


async def private_lookup(context, address):
    return await (Q.schools_minimal().select_name().with_address_is(address)
        .order_by_id_ascending().limit(2)
        .comment('Look up the diagnostic school with a private address binding')
        .purpose('Verify declared private bindings stay outside public diagnostics')
        .execute_for_list(context))


def no_canaries(value, private):
    text = json.dumps(value, sort_keys=True)
    require(all(value not in text for value in [private['address'], private['updated_address']]),
        'Private canary escaped a public projection')


async def run(options):
    case = Path(__file__).resolve().parent
    private = json.loads((case/'diagnostics-fixture.json').read_text())
    fixture = {**json.loads((case/'school-fixture.json').read_text()), 'address': private['address']}
    context = UserContext.new().install(GENERATED_RUNTIME_MODULE)
    service = create_sqlite_service(str(options.database))
    audit = SafeAuditCapture()
    context.insert_resource('dataService', service).with_app_audit_event_sink(audit)
    context.disable_sql_log()
    telemetry = context.runtime_telemetry(); result = {'phase': options.phase}
    cleanup = {'provider_closed': 0, 'telemetry_shutdown': 0}
    try:
        if options.phase == 'cold':
            context.enable_select_sql_log()
            try: await private_lookup(context, private['address'])
            except Exception as error:
                require(type(error).__name__ == 'TransportError'
                    and str(error) == 'Transport error: no such table: school_data',
                    'Preserve precise native missing-table failure')
                result.update(outcome='failed', error_type=type(error).__name__,
                    error_module=type(error).__module__, diagnostic=str(error))
            else: raise RuntimeError('Missing storage cannot become an empty success')
            require(not audit.events, 'Failed read has no committed audit')
        elif options.phase == 'create':
            await context.ensure_schema(); seed_count = len(audit.events)
            await context.ensure_schema()
            require(len(audit.events) == seed_count == 3,
                'Exactly three startup seed events: '+json.dumps({'first': seed_count,
                    'after_repeat': len(audit.events), 'kinds': [e['kind'] for e in audit.events]}))
            context.enable_all_sql_log()
            await create_school(context, fixture)
            require(len(audit.events) == 4, 'Committed School save has one additional safe audit')
            event = audit.events[-1]
            require(event['entity'] == 'School' and event['kind'] == 'created', 'Actual committed School event')
            address = [f for f in event['fields'] if f['field'] == 'address']
            require(len(address) == 1 and address[0]['masked'] and '*' in address[0]['value'],
                'Modeled private address is masked in safe audit')
            no_canaries(audit.events, private)
            result.update(outcome='committed', audit_events=audit.events,
                sql=public_sql(context.sql_logs()))
        elif options.phase == 'graph':
            context.enable_select_sql_log()
            result['view'] = await campus_view(context)
            entries = context.sql_logs(); projected = public_sql(entries)
            require(entries and all(e.elapsed.total_seconds() >= 0 for e in entries), 'Actual timed SQL observations')
            chain = json.dumps([e['trace_chain'] for e in projected])
            for intent in [ROOT_COMMENT, CHILD_COMMENT, TYPE_COMMENT, PURPOSE]:
                require(intent in chain, 'Native business ancestry must retain '+intent)
            leaf = projected[-1]['trace_chain']
            require([(n['kind'], n['name'], n['comment']) for n in leaf] == [
                ('purpose','Platform',PURPOSE), ('comment','Platform',ROOT_COMMENT),
                ('comment','Platform','select_school_list_with(...)'),
                ('comment','School',CHILD_COMMENT),
                ('comment','School','select_school_type_with(...)'),
                ('comment','SchoolType',TYPE_COMMENT)], 'Preserve actual ordered leaf request ancestry')
            require(all(any(n['kind'] == 'provider' and n['name'] == 'sqlite'
                for n in e['trace_path']) for e in projected), 'Separate native SQLite provider paths')
            require(not audit.events, 'Selected graph is read-only')
            result.update(outcome='selected', sql=projected, audit_events=[])
        else:
            context.enable_select_sql_log()
            address = private['address'] if options.phase == 'private' else 'Absent synthetic address'
            rows = await private_lookup(context, address)
            require(len(rows) == (1 if options.phase == 'private' else 0), 'Successful native cardinality')
            entries = context.sql_logs(); projected = public_sql(entries)
            require(entries and sum(e.result_count or 0 for e in entries) == len(rows), 'Observed result cardinality')
            result.update(outcome='found' if rows else 'empty', rows=len(rows), sql=projected, audit_events=[])
            if options.phase == 'private':
                masked = [e.debug_sql for e in entries]
                require(all(s.startswith('-- TeaQL MASKED; NOT REPLAYABLE') for s in masked), 'Marked masked SQL is not replay SQL')
                no_canaries(masked, private)
                result['masked_debug_sql'] = masked
        no_canaries(result, private)
        require(all('params' not in entry and 'debug_sql' not in entry for entry in result.get('sql', [])),
            'SafeSQL projection has no raw params or expanded SQL')
        await asyncio.to_thread(telemetry.flush)
        result['telemetry'] = type(telemetry).__name__
    finally:
        await service.close(); cleanup['provider_closed'] += 1
        await asyncio.to_thread(telemetry.shutdown); cleanup['telemetry_shutdown'] += 1
    if hasattr(telemetry, 'health'): result['export_health'] = telemetry.health()
    result.update(status='PASS', cleanup=cleanup)
    print('DIAGNOSTICS_RESULT '+json.dumps(result, sort_keys=True))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', type=Path, required=True)
    parser.add_argument('--phase', choices=['cold', 'create', 'graph', 'private', 'empty'], required=True)
    asyncio.run(run(parser.parse_args()))
