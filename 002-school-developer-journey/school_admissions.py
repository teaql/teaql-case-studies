"""Concrete admissions invariant and trusted reviewer attribution for one School."""
import argparse
import asyncio
from dataclasses import replace
from datetime import date
import json
from pathlib import Path
from E import E
from Q import Q
from teaql.runtime.i18n import CheckException
from admissions_rules import (ACTOR_KEY, SCOPE_KEY, SchoolSaveScope, admissions_context,
    save_scoped_school, scoped_school_rules)
from school_app import create_school, require

FIXTURE = json.loads(Path(__file__).with_name('school-fixture.json').read_text())


def business_input(payload, creation=False):
    allowed = {'name', 'address', 'active', 'student_capacity'} | ({'established_date'} if creation else set())
    if type(payload) is not dict or set(payload)-allowed or (creation and set(payload) != allowed):
        raise ValueError('Unsupported School input')
    for field, value in payload.items():
        if field == 'active':
            valid = type(value) is bool
        elif field == 'student_capacity':
            valid = type(value) is int and 0 <= value <= 5000
        else:
            valid = isinstance(value, str) and bool(value.strip())
            if valid and field == 'established_date':
                try: date.fromisoformat(value)
                except ValueError: valid = False
        if not valid:
            raise ValueError('Invalid School input')
    return dict(payload)


async def load_school(context, identity=1):
    if type(identity) is not int or identity <= 0:
        raise ValueError('A positive School identity is required')
    school = await (Q.schools().with_id_is(identity).limit(1)
        .comment('Load the complete current School for its single-save admissions validation view')
        .purpose('Preserve the actual object and original version while validating cross-field edits')
        .execute_for_one(context))
    if school is None:
        raise LookupError('School not found')
    return school


def brief(school):
    e = E.school(school)
    return {'id': e.id().eval(), 'version': e.version().eval(), 'name': e.name().eval(),
        'address': e.address().eval(), 'active': e.active().eval(),
        'capacity': e.student_capacity().eval(), 'reviewedBy': e.reviewed_by_reference().eval()}


async def create_admissions_school(context, payload, events):
    data = business_input(payload, creation=True)
    scope = SchoolSaveScope.create(events)
    with scoped_school_rules(context, scope):
        entity = await create_school(context, data)
        require(scope.calls == 1 and scope.assigned_id == E.school(entity).id().eval(),
            'The create scope must describe exactly its returned School')
        return entity


async def edit_admissions_school(context, identity, payload, events):
    patch = business_input(payload)
    school = await load_school(context, identity)
    scope = SchoolSaveScope.update(school, events)
    # The complete view is captured before changing this same owned object.
    for field, value in patch.items():
        if field == 'name': school.update_name(value)
        elif field == 'address': school.update_address(value)
        elif field == 'active': school.update_active(value)
        elif field == 'student_capacity': school.update_student_capacity(value)
    await save_scoped_school(context, school, scope, 'Review the School admissions edit under the trusted actor context')
    return school


def safe_mutations(context):
    return [{'sql': row.sql, 'affectedRows': row.affected_rows, 'parameterCount': len(row.params)}
        for row in context.sql_logs()]


async def expect_rule_rejection(context, audit, payload, events):
    before = brief(await load_school(context)); audits = audit.count
    context.enable_mutation_sql_log()
    try:
        await edit_admissions_school(context, 1, payload, events)
    except CheckException as error:
        require([v.rule_id for v in error.violations] == ['min'], 'Require only the intended cross-field rule')
        require(error.violations[0].location.model_path.endswith('student_capacity'), 'Keep canonical field location')
        require(not context.sql_logs() and audit.count == audits, 'Rejected invariant must precede mutation SQL/audit')
        result = {'wire': [v.to_wire() for v in error.violations], 'mutationSql': 0, 'committedAudits': 0}
    else:
        raise RuntimeError('Invalid active/capacity combination was accepted')
    require(brief(await load_school(context)) == before, 'Rejected cross-field edit changed persisted values')
    return result


async def negative_controls(context, audit, events):
    controls = []
    invalid = [{'reviewed_by_reference': 'client-spoof'}, {'reviewedByReference': 'client-spoof'},
        {'actor': 'client-spoof'}, {'trusted_actor_reference': 'client-spoof'}, {'context': {}},
        {'dataService': {}}, {'version': 999}, {'id': 2}, {'student_capacity': True}, {'active': 1}]
    for payload in invalid:
        context.enable_all_sql_log(); before = audit.count
        try: await edit_admissions_school(context, 1, payload, events)
        except ValueError as error:
            require(not context.sql_logs() and audit.count == before, 'Invalid DTO reached provider or audit')
            controls.append({'case': 'untrusted-or-invalid-input', 'diagnostic': str(error), 'sql': 0, 'audits': 0})
        else: raise RuntimeError('Invalid School input was accepted')
    async def must_reject(label, action, expected):
        context.enable_mutation_sql_log(); before = audit.count
        try: await action()
        except RuntimeError as error:
            require(str(error) == expected and not context.sql_logs() and audit.count == before,
                'Precise scope rejection must precede persistence')
            controls.append({'case': label, 'diagnostic': str(error), 'mutationSql': 0, 'audits': 0})
        else: raise RuntimeError('Unsafe save scope was accepted: '+label)
    one = await load_school(context); other = await load_school(context)
    scope = SchoolSaveScope.update(one, events); other.update_address('Must not persist')
    await must_reject('other-object', lambda: save_scoped_school(context, other, scope, 'Reject wrong scope object'),
        'School save scope belongs to another object')
    scope = SchoolSaveScope.update(one, events); scope.before = replace(scope.before, version=scope.before.version+1)
    await must_reject('wrong-original-version', lambda: save_scoped_school(context, one, scope, 'Reject scope version mismatch'),
        'School save scope identity or original version changed')
    unbound = await load_school(context); unbound.update_address('Unbound save must not persist')
    await must_reject('unbound-sdk-save', lambda: unbound.audit_as('Reject direct save without required application scope').save(context),
        'Bound School validation scope required')
    missing_actor = await load_school(context); missing_actor.update_address('Missing actor must not persist')
    failed_scope = SchoolSaveScope.update(missing_actor, events); actor = context.get_resource(ACTOR_KEY)
    context.insert_resource(ACTOR_KEY, None); context.enable_mutation_sql_log(); before = audit.count
    try:
        await save_scoped_school(context, missing_actor, failed_scope, 'Reject missing trusted actor during preparation')
    except ValueError as error:
        require(str(error) == 'trusted text resource required' and not context.sql_logs() and audit.count == before,
            'Missing actor must fail before mutation/audit')
        controls.append({'case': 'missing-trusted-actor', 'diagnostic': str(error), 'mutationSql': 0, 'audits': 0})
    else: raise RuntimeError('Missing trusted actor was accepted')
    finally: context.insert_resource(ACTOR_KEY, actor)
    await must_reject('closed-scope', lambda: save_scoped_school(context, missing_actor, failed_scope, 'Reject reuse of a closed failed scope'),
        'School save scope is closed')
    generated = await load_school(context); base_scope = SchoolSaveScope.update(generated, events)
    generated.update_name(None); context.enable_mutation_sql_log(); before = audit.count
    try: await save_scoped_school(context, generated, base_scope, 'Keep the generated required-name checker')
    except CheckException as error:
        require(any(v.rule_id == 'required' for v in error.violations) and not context.sql_logs()
            and audit.count == before, 'Generated required check must remain installed')
        controls.append({'case': 'generated-required', 'rules': [v.rule_id for v in error.violations], 'mutationSql': 0, 'audits': 0})
    else: raise RuntimeError('Generated required-name validation was lost')
    partial = await (Q.schools_minimal().select_name().with_id_is(1).limit(1)
        .comment('Deliberately omit cross-field values for the incomplete-load control')
        .purpose('Reject a NotLoaded validation view rather than treating absent fields as null').execute_for_one(context))
    context.enable_mutation_sql_log()
    try: SchoolSaveScope.update(partial, events)
    except Exception as error:
        require(type(error).__name__ == 'TeaQLNotLoadedError' and not context.sql_logs(), 'Require the native NotLoaded rejection')
        controls.append({'case': 'incomplete-entity', 'type': type(error).__name__, 'mutationSql': 0})
    else: raise RuntimeError('An incomplete entity supplied a full validation view')
    require(context.get_resource(SCOPE_KEY) is None, 'Every failed scope must be released')
    return {'controls': controls}


async def concurrent_guard(context, audit, database, events):
    await edit_admissions_school(context, 1, {'active': False}, events)
    stale = await load_school(context); stale_scope = SchoolSaveScope.update(stale, events)
    stale.update_student_capacity(0)
    winner_context, winner_service, winner_audit = admissions_context(database, 'registry-admin-7')
    try:
        await winner_context.ensure_schema()
        winner = await edit_admissions_school(winner_context, 1, {'active': True}, [])
        winner_state = brief(winner)
        require(winner_audit.count == 1, 'Exactly one independently committed winner audit')
    finally:
        try: await winner_service.close()
        finally: await asyncio.to_thread(winner_context.runtime_telemetry().shutdown)
    context.enable_mutation_sql_log(); before = audit.count
    try: await save_scoped_school(context, stale, stale_scope, 'Reject a stale inactive view after a concurrent active winner')
    except RuntimeError as error:
        sql = safe_mutations(context)
        require(len(sql) == 1 and 'UPDATE school_data' in sql[0]['sql']
            and 'WHERE id = ? AND version = ?' in sql[0]['sql'] and sql[0]['affectedRows'] == 0
            and audit.count == before, 'Require the actual version-guarded zero-row UPDATE with no committed audit')
        diagnostic = str(error)
    else: raise RuntimeError('Stale inactive view overwrote a now-active School with zero capacity')
    require(events[-1]['active'] is False and events[-1]['capacity'] == 0,
        'The old logical view passes the invariant; concurrency must be stopped by the actual version guard')
    require(brief(await load_school(context)) == winner_state, 'Stale write changed the independently committed winner')
    return {'winner': winner_state, 'staleOriginalVersion': stale_scope.before.version,
        'staleLogicalActive': False, 'staleLogicalCapacity': 0, 'sql': sql,
        'diagnostic': diagnostic, 'committedAuditsFromFailedSave': 0}


async def run(options):
    actor = 'registry-admin-7' if options.phase in {'create', 'unrelated-edit', 'restart'} else 'registry-admin-9'
    context, service, audit = admissions_context(options.database, actor)
    telemetry = context.runtime_telemetry(); events = []
    try:
        await context.ensure_schema(); seed_audits = audit.count
        if options.phase == 'create':
            payload = {field: FIXTURE[field] for field in
                ('name', 'address', 'established_date', 'student_capacity', 'active')}
            value = brief(await create_admissions_school(context, payload, events))
        elif options.phase == 'capacity-reject': value = await expect_rule_rejection(context, audit, {'student_capacity': 0}, events)
        elif options.phase == 'close': value = brief(await edit_admissions_school(context, 1, {'active': False}, events))
        elif options.phase == 'zero-capacity': value = brief(await edit_admissions_school(context, 1, {'student_capacity': 0}, events))
        elif options.phase == 'reopen-reject': value = await expect_rule_rejection(context, audit, {'active': True}, events)
        elif options.phase == 'positive-reopen': value = brief(await edit_admissions_school(context, 1, {'active': True, 'student_capacity': 400}, events))
        elif options.phase == 'unrelated-edit':
            context.enable_mutation_sql_log()
            value = brief(await edit_admissions_school(context, 1, {'address': '18 River Road, Springfield'}, events))
            value['sql'] = safe_mutations(context)
            require(len(value['sql']) == 1 and 'student_capacity' not in value['sql'][0]['sql']
                and 'active' not in value['sql'][0]['sql'], 'Validation-only baseline must not add unchanged rule fields to SQL')
        elif options.phase == 'guards': value = await negative_controls(context, audit, events)
        elif options.phase == 'concurrency': value = await concurrent_guard(context, audit, options.database, events)
        else: value = brief(await load_school(context))
        result = {'status': 'PASS', 'phase': options.phase, 'value': value, 'events': events,
            'trustedActor': actor, 'schoolCommittedAudits': audit.count-seed_audits,
            'scopeReleased': context.get_resource(SCOPE_KEY) is None}
    finally:
        try: await service.close()
        finally: await asyncio.to_thread(telemetry.shutdown)
    print('SCHOOL_ADMISSIONS_RESULT '+json.dumps(result, sort_keys=True))


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--database',type=Path,required=True)
    p.add_argument('--phase',choices=['create','capacity-reject','close','zero-capacity','reopen-reject',
        'positive-reopen','unrelated-edit','guards','concurrency','restart','restart-concurrency'],required=True)
    asyncio.run(run(p.parse_args()))
