"""Exact bundled source-rendered transaction-outcome Assist recipe."""
from teaql.runtime import GraphCommittedError, TransactionOutcomeUnknown


async def save_customer_order_in_transaction(context, entity, audit_reason):
    async def work(transaction_context):
        return await entity.audit_as(audit_reason).save(transaction_context)
    return await context.transaction(work)


def classify_customer_order_save_failure(error):
    if isinstance(error, GraphCommittedError):
        return "committed_delivery_failed"
    if isinstance(error, TransactionOutcomeUnknown):
        return "unknown_reload"
    return "operation_failed_verify_rollback"
