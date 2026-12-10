"""Application policy and generated TeaQL APIs; no generated files are edited."""
from __future__ import annotations

import hashlib

from E import E
from Q import Q
from runtime_module import GENERATED_RUNTIME_MODULE
from teaql.provider.sqlite import create_sqlite_service
from teaql.runtime import ContextEntityRef, UserContext
from teaql.sql.executor import SimpleSchemaProvider

from history_store import canonical


def trusted_context(database, sink, subject="analyst-alex", workspace_id=1):
    """Synthetic server-owned identity, not authentication or client JSON."""
    context = UserContext.new().install(GENERATED_RUNTIME_MODULE)
    schema = SimpleSchemaProvider()
    for descriptor in context.require_resource("entities"):
        schema.register_entity(descriptor)
    context.insert_resource("dataService", create_sqlite_service(str(database), schema))
    context.with_user_identifier(subject)
    context.with_active_root(ContextEntityRef("FilingWorkspace", workspace_id))
    context.insert_resource("authorized_workspace_id", workspace_id)
    context.with_app_audit_event_sink(sink)
    return context


def workspace_id(context):
    return context.require_resource("authorized_workspace_id")


async def load_workspace(context):
    row = await (Q.filing_workspaces_minimal().with_id_is(workspace_id(context)).limit(1)
        .comment("Load the authorized filing workspace")
        .purpose("Bind a filing operation to its trusted workspace")
        .execute_for_one(context))
    if row is None:
        raise PermissionError("WORKSPACE_NOT_AVAILABLE")
    return row


async def add_source(context, *, key, text, supersedes="NONE"):
    if not key or not text or not supersedes:
        raise ValueError("SOURCE_FIELDS_REQUIRED")
    row = await (Q.source_documents()
        .comment("Prepare a synthetic source document")
        .purpose("Preserve the exact source text and its declared predecessor")
        .new_entity(context))
    row.update_filing_workspace(await load_workspace(context))
    row.update_source_key(key)
    row.update_source_uri("https://example.invalid/filings/" + key + ".txt")
    row.update_content_sha256(hashlib.sha256(text.encode("utf-8")).hexdigest())
    row.update_source_text(text)
    row.update_supersedes_key(supersedes)
    await row.audit_as("Register synthetic filing source " + key).save(context)
    return row


async def load_filing(context, filing_id):
    row = await (Q.financial_filings().with_id_is(filing_id)
        .filter_by_filing_workspace(workspace_id(context)).limit(1)
        .comment("Load a complete authorized filing")
        .purpose("Read the current filing with its original optimistic version")
        .execute_for_one(context))
    if row is None:
        raise PermissionError("FILING_NOT_AVAILABLE")
    return row


async def load_source(context, source_id):
    row = await (Q.source_documents().with_id_is(source_id)
        .filter_by_filing_workspace(workspace_id(context)).limit(1)
        .comment("Load an authorized source document")
        .purpose("Resolve a revision source within the filing workspace")
        .execute_for_one(context))
    if row is None:
        raise PermissionError("SOURCE_NOT_AVAILABLE")
    return row


def source_snapshot(source):
    value = E.source_document(source)
    return {"id": str(value.id().eval()),
            "filing_workspace": str(value.filing_workspace_id().eval()),
            "source_key": value.source_key().eval(), "source_uri": value.source_uri().eval(),
            "content_sha256": value.content_sha256().eval(), "source_text": value.source_text().eval(),
            "supersedes_key": value.supersedes_key().eval()}


def capture_snapshot(row, source):
    value = E.financial_filing(row)
    body = {"id": value.id().eval(), "filing_workspace": value.filing_workspace_id().eval(),
            "filing_key": value.filing_key().eval(), "reporting_period": value.reporting_period().eval(),
            "revenue_minor": value.revenue_minor().eval(), "currency_code": value.currency_code().eval(),
            "source_document": value.source_document_id().eval(), "source_locator": value.source_locator().eval(),
            "revision_note": value.revision_note().eval(), "revision_number": value.revision_number().eval(),
            "source": source_snapshot(source)}
    row.update_snapshot_json(canonical(body))


async def create_filing(context, source_id, revenue_minor=12500000):
    source = await load_source(context, source_id)
    row = await (Q.financial_filings()
        .comment("Prepare the first synthetic annual filing")
        .purpose("Create a filing whose source is explicit in the model")
        .new_entity(context))
    row.update_filing_workspace(await load_workspace(context))
    row.update_filing_key("EXAMPLE-FY2026")
    row.update_reporting_period("FY2026")
    row.update_revenue_minor(revenue_minor)
    row.update_currency_code("USD")
    row.update_source_document(source)
    row.update_source_locator("Statement of operations: revenue")
    row.update_revision_note("Initial filing")
    row.update_revision_number(1)
    capture_snapshot(row, source)
    await row.audit_as("Record the initial annual filing").save(context)
    return row


async def revise_filing(context, filing_id, source_id, revenue_minor, note,
                        expected_version, *, fail_before_commit=False):
    if type(revenue_minor) is not int or revenue_minor < 0 or not note.strip():
        raise ValueError("INVALID_REVISION")

    async def work(transaction_context):
        row = await load_filing(transaction_context, filing_id)
        if E.financial_filing(row).version().eval() != expected_version:
            raise ValueError("STALE_REVISION")
        source = await load_source(transaction_context, source_id)
        row.update_revenue_minor(revenue_minor)
        row.update_source_document(source)
        row.update_revision_note(note)
        row.update_revision_number(E.financial_filing(row).revision_number().eval() + 1)
        capture_snapshot(row, source)
        await row.audit_as(note).save(transaction_context)
        if fail_before_commit:
            raise RuntimeError("INJECTED_ROLLBACK")
        return row

    return await context.transaction(work)


async def revision_history(context, store, filing_id):
    row = await load_filing(context, filing_id)
    return store.filing_history(workspace_id(context), filing_id,
                                E.financial_filing(row).revision_number().eval(),
                                E.financial_filing(row).version().eval())
