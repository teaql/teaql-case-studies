"""Real rollback, uncertain acknowledgement and post-commit delivery tasks."""
import argparse
import asyncio
import json
from pathlib import Path
from E import E
from teaql.runtime import GraphCommittedError, TransactionOutcomeUnknown
from order_app import create_context, load_order, safe_mutations, require
from outcome_adapter import AcknowledgementFaultService
from transaction_setup import save_customer_order_in_transaction, classify_customer_order_save_failure

FIXTURE = json.loads(Path(__file__).with_name('outcome-fixture.json').read_text())


class PlannedAfterSaveFailure(RuntimeError):
    pass


class ApplicationDeliveryUnavailable(RuntimeError):
    pass


class RetryableLocalDelivery:
    """Demonstration-only volatile safe-event capture, not a durable delivery log."""
    def __init__(self):
        self.fail = True
        self.attempts = 0
        self.delivered = 0
        self.pending = []

    async def on_safe_event(self, context, event):
        self.attempts += 1
        if self.fail:
            self.pending.append(event)
            raise ApplicationDeliveryUnavailable('local App Audit delivery unavailable')
        self.delivered += 1


async def close_owned(service, telemetry):
    try:
        await service.close()
    finally:
        await asyncio.to_thread(telemetry.shutdown)


def brief(order):
    view = E.customer_order(order)
    return {'id': view.id().eval(), 'note': view.order_note().eval(), 'version': view.version().eval()}


async def independent_read(database):
    context, service, audit = create_context(database)
    telemetry = context.runtime_telemetry()
    try:
        await context.ensure_schema()
        value = brief(await load_order(context))
        require(audit.count == 0, 'Independent readiness/read must not deliver committed mutation audits')
        return value
    finally:
        await close_owned(service, telemetry)


async def confirmed_rollback(context, audit, database):
    order = await load_order(context)
    original = brief(order)
    order.update_order_note(FIXTURE['confirmed_note'])
    planned = PlannedAfterSaveFailure('planned application failure after the first real save')
    audit_before = audit.count
    context.enable_mutation_sql_log()
    staged = None

    async def work(transaction_context):
        nonlocal staged
        await order.audit_as('Stage note intent before the planned rollback control').save(transaction_context)
        staged = brief(order)
        raise planned

    try:
        await context.transaction(work)
    except PlannedAfterSaveFailure as error:
        require(error is planned, 'Preserve the actual callback failure')
        classification = classify_customer_order_save_failure(error)
        require(classification == 'operation_failed_verify_rollback', 'Generic errors do not prove rollback')
    else:
        raise RuntimeError('Planned callback failure was lost')
    rejected_sql = safe_mutations(context)
    require(any('UPDATE customer_order_data' in e['sql'] and e['affectedRows'] == 1 for e in rejected_sql),
        'Require a real successful root UPDATE before rollback')
    require(audit.count == audit_before, 'Rolled-back graph must deliver no committed App Audit')
    stored_after = await independent_read(database)
    require(stored_after == original, 'Independent provider must observe original rows/version after rollback')
    retained = brief(order)
    require(staged['version'] == original['version'] + 1, 'Explicit transaction staged real persisted readback')
    require(retained == {**original, 'note': FIXTURE['confirmed_note']},
        'Confirmed rollback must restore original version while retaining the intended note')
    # No second update_order_note call: this really retries the retained intent.
    context.enable_mutation_sql_log()
    await save_customer_order_in_transaction(context, order, 'Retry validated note intent after confirmed rollback')
    retry_sql = safe_mutations(context)
    require(audit.count == audit_before + 1, 'Exactly one committed root audit from the successful retry')
    stored_retry = await independent_read(database)
    require(stored_retry == {**original, 'note': FIXTURE['confirmed_note'], 'version': original['version'] + 1},
        'Retry must persist the retained note exactly once')
    return {'classification': classification, 'before': original, 'staged': staged,
        'independentAfterRollback': stored_after, 'retainedAfterRollback': retained,
        'independentAfterRetry': stored_retry, 'rolledBackSql': rejected_sql, 'retrySql': retry_sql,
        'committedAuditsFromFailedTransaction': 0, 'committedAuditsFromRetry': 1,
        'secondBusinessEditApplied': False}


async def uncertain_outcome(context, service, audit, database, mode):
    order = await load_order(context)
    original = brief(order)
    note = FIXTURE['unknown_'+mode+'_note']
    order.update_order_note(note)
    adapter = AcknowledgementFaultService(service, mode)
    context.insert_resource('dataService', adapter)
    audit_before = audit.count
    context.enable_mutation_sql_log()
    try:
        await save_customer_order_in_transaction(context, order, 'Exercise the explicitly injected commit acknowledgement boundary')
    except TransactionOutcomeUnknown as error:
        diagnostic = str(error)
        require(classify_customer_order_save_failure(error) == 'unknown_reload', 'Require the native unknown outcome category')
    else:
        raise RuntimeError('Injected acknowledgement loss must not look like a confirmed success')
    sql = safe_mutations(context)
    require(any('UPDATE customer_order_data' in e['sql'] and e['affectedRows'] == 1 for e in sql),
        'Unknown outcome control must have executed a real SQLite update')
    require(audit.count == audit_before, 'Unconfirmed transaction must not deliver completion audits')
    before_sql, before_begin = len(sql), adapter.begins
    try:
        await order.audit_as('Unsafe replay of an outcome-unknown object must be fenced').save(context)
    except TransactionOutcomeUnknown:
        pass
    else:
        raise RuntimeError('Unknown-outcome entity was accepted for a blind mutation retry')
    require(len(safe_mutations(context)) == before_sql and adapter.begins == before_begin,
        'Fenced retry must reach neither another provider begin nor mutation SQL')
    fresh, fresh_service, fresh_audit = create_context(database)
    try:
        fresh.enable_mutation_sql_log()
        try:
            await order.audit_as('A new context must not bypass the entity outcome fence').save(fresh)
        except TransactionOutcomeUnknown:
            pass
        else:
            raise RuntimeError('A fresh context bypassed the unknown outcome fence')
        require(not safe_mutations(fresh) and fresh_audit.count == 0, 'Fresh-context fence must precede writes/audits')
    finally:
        await close_owned(fresh_service, fresh.runtime_telemetry())
    observed = await independent_read(database)
    expected = original if mode == 'before' else {**original, 'note': note, 'version': original['version'] + 1}
    require(observed == expected, 'Independent stored outcome disagrees with the selected injection boundary')
    return {'classification': 'unknown_reload', 'nativeErrorType': 'TransactionOutcomeUnknown', 'diagnostic': diagnostic,
        'testInjection': 'acknowledgement loss '+mode+' the delegate commit; not a natural SQLite network failure',
        'providerEvents': adapter.events, 'providerBegins': adapter.begins, 'sql': sql,
        'independentBefore': original, 'independentAfter': observed,
        'sameObjectRetryFenced': True, 'freshContextRetryFenced': True,
        'additionalRetrySql': 0, 'committedAppAuditDeliveries': 0,
        'automaticBusinessReplay': False}


async def post_commit_delivery(context, audit, database):
    order = await load_order(context)
    original = brief(order)
    sink = RetryableLocalDelivery()
    context.with_app_audit_event_sink(sink)
    order.update_order_note(FIXTURE['delivery_note'])
    context.enable_mutation_sql_log()
    try:
        await save_customer_order_in_transaction(context, order, 'Commit the business note despite the failing completion delivery')
    except GraphCommittedError as error:
        require(error.committed is True and len(error.failures) == 1
            and isinstance(error.failures[0], ApplicationDeliveryUnavailable), 'Require the actual committed-delivery failure')
        require(classify_customer_order_save_failure(error) == 'committed_delivery_failed', 'Preserve the committed category')
        diagnostic = str(error)
    else:
        raise RuntimeError('The failing App Audit sink was not reported')
    sql = safe_mutations(context)
    require(len([e for e in sql if 'UPDATE customer_order_data' in e['sql'] and e['affectedRows'] == 1]) == 1,
        'Require exactly one real business UPDATE')
    require(sink.attempts == 1 and sink.delivered == 0 and len(sink.pending) == 1,
        'Require the actual failed callback and its volatile pending safe event')
    expected = {**original, 'note': FIXTURE['delivery_note'], 'version': original['version'] + 1}
    require(brief(order) == expected and await independent_read(database) == expected,
        'Completion failure must preserve committed database and entity state')
    # Retry the application-owned delivery only; never re-save the business graph.
    sink.fail = False
    for event in sink.pending:
        await sink.on_safe_event(context, event)
    sink.pending.clear()
    require(sink.attempts == 2 and sink.delivered == 1 and not sink.pending, 'Require a separate successful local delivery retry')
    require(safe_mutations(context) == sql, 'Delivery retry must not repeat mutation SQL')
    return {'classification': 'committed_delivery_failed', 'committed': True,
        'nativeErrorType': 'GraphCommittedError', 'diagnostic': diagnostic,
        'before': original, 'independentAfter': await independent_read(database), 'sql': sql,
        'deliveryAttempts': sink.attempts, 'successfulDeliveryCallbacks': sink.delivered,
        'additionalDeliveryRetrySql': 0, 'businessMutationReplayed': False,
        'scope': 'Safe-event App Audit callback in this process; volatile pending capture is not a durable Outbox'}


async def run(options):
    context, service, audit = create_context(options.database)
    telemetry = context.runtime_telemetry()
    try:
        await context.ensure_schema()
        if options.phase == 'confirmed':
            value = await confirmed_rollback(context, audit, options.database)
        elif options.phase in {'unknown-before', 'unknown-after'}:
            value = await uncertain_outcome(context, service, audit, options.database, options.phase.split('-')[1])
        elif options.phase == 'delivery':
            value = await post_commit_delivery(context, audit, options.database)
        else:
            value = brief(await load_order(context))
            kind = options.phase.removeprefix('restart-')
            note = {'confirmed': FIXTURE['confirmed_note'], 'unknown-before': 'Leave at reception',
                'unknown-after': FIXTURE['unknown_after_note'], 'delivery': FIXTURE['delivery_note']}[kind]
            require(value['note'] == note and value['version'] == (1 if kind == 'unknown-before' else 2),
                'Fresh process must read the independently expected transaction result')
    finally:
        await close_owned(service, telemetry)
    print('ORDER_OUTCOME_RESULT '+json.dumps({'status': 'PASS', 'phase': options.phase, 'value': value}, sort_keys=True))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', type=Path, required=True)
    parser.add_argument('--phase', choices=['confirmed', 'unknown-before', 'unknown-after', 'delivery',
        'restart-confirmed', 'restart-unknown-before', 'restart-unknown-after', 'restart-delivery'], required=True)
    asyncio.run(run(parser.parse_args()))
