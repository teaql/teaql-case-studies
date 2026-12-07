"""Run with a generated family-rsvp-service Python workspace on PYTHONPATH."""
from __future__ import annotations

from contextlib import closing
from datetime import date
from pathlib import Path
import sqlite3
import tempfile
import unittest

from E import E
from Q import Q
from runtime_module import GENERATED_RUNTIME_MODULE
from teaql.provider.sqlite import create_sqlite_service
from teaql.sql.executor import SimpleSchemaProvider
from teaql.runtime import ContextEntityRef, UserContext

from rsvp_service import (
    APPROVED, PENDING, QUEUED, ConfirmationRequired,
    confirm, load_event, load_member, load_request, prepare_delivery, preview,
)


def trusted_context(database, subject="example-parent", household_id=1, delivery=False):
    """Fixture-owned identities stand in for authenticated server sessions."""
    context = UserContext.new().install(GENERATED_RUNTIME_MODULE)
    schema = SimpleSchemaProvider()
    for descriptor in context.require_resource("entities"):
        schema.register_entity(descriptor)
    context.insert_resource("dataService", create_sqlite_service(str(database), schema))
    context.with_user_identifier(subject).with_active_root(ContextEntityRef("Household", household_id))
    context.insert_resource("authenticated_subject", subject)
    context.insert_resource("authorized_household_id", household_id)
    context.insert_resource("may_prepare_delivery", delivery)
    return context


async def seed(context):
    await context.ensure_schema()
    root = await (Q.households_minimal().with_id_is(1).limit(2)
        .comment("Load the generated fixture root")
        .purpose("Attach synthetic family records to their household")
        .execute_for_one(context))
    if root is None:
        raise AssertionError("generated root bootstrap did not run")
    members = []
    for name, subject, allowed in [("Example parent", "example-parent", True),
                                   ("Example child", "example-child", False)]:
        member = await (Q.family_members().comment("Create a synthetic family member")
            .purpose("Initialize the isolated RSVP example").new_entity(context))
        member.update_household(root)
        member.update_display_name(name)
        member.update_login_subject(subject)
        member.update_can_confirm(allowed)
        await member.audit_as("Seed a synthetic family member").save(context)
        members.append(member)
    event = await (Q.school_events().comment("Import the synthetic school date")
        .purpose("Add a calendar event without confirming attendance").new_entity(context))
    event.update_household(root)
    event.update_event_title("Science museum field trip")
    event.update_event_date(date(2026, 12, 15))
    event.update_event_location("Example science museum")
    event.update_source_reference("school-message-example-001")
    event.update_consent_revision(1)
    await event.audit_as("Add the extracted date to the family calendar").save(context)
    request = await (Q.rsvp_requests().comment("Prepare the synthetic RSVP")
        .purpose("Ask a parent before committing to attendance").new_entity(context))
    request.update_household(root)
    request.update_school_event(event)
    request.update_child(members[1])
    request.update_response_choice("ATTENDING")
    request.update_recipient_address("school@example.invalid")
    request.update_request_status_to_pendingconfirmation()
    request.update_approved_by(None)
    request.update_approved_digest("not-approved")
    request.update_command_key("rsvp-example-001")
    await request.audit_as("Create an RSVP awaiting parent confirmation").save(context)
    return (E.rsvp_request(request).id().eval(), E.school_event(event).id().eval(),
            E.family_member(members[0]).id().eval())


class RsvpExample(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.scratch = tempfile.TemporaryDirectory(prefix="teaql-rsvp-db-")
        self.addCleanup(self.scratch.cleanup)
        self.database = Path(self.scratch.name) / "family.sqlite"
        self.parent = trusted_context(self.database)
        self.worker = trusted_context(self.database, "example-worker", delivery=True)
        self.request_id, self.event_id, self.parent_id = await seed(self.parent)

    def durable_request(self):
        # Independent read-only oracle. It never creates or edits business tables.
        with closing(sqlite3.connect(f"file:{self.database}?mode=ro", uri=True)) as db:
            return db.execute("SELECT request_status, approved_digest, version FROM rsvp_request_data WHERE id = ?",
                              (self.request_id,)).fetchone()

    async def approve_current(self):
        action, digest = await preview(self.parent, self.request_id)
        await confirm(self.parent, self.request_id, digest)
        return action, digest

    async def test_calendar_date_does_not_confirm_attendance(self):
        event = await load_event(self.parent, self.event_id)
        self.assertEqual(E.school_event(event).event_date().eval(), date(2026, 12, 15))
        self.assertEqual(self.durable_request()[0], PENDING)
        with self.assertRaises(ConfirmationRequired):
            await prepare_delivery(self.worker, self.request_id)
        self.assertEqual(self.durable_request()[0], PENDING)

    async def test_parent_confirmation_queues_one_command_and_replays(self):
        action, _ = await self.approve_current()
        result = await prepare_delivery(self.worker, self.request_id)
        self.assertEqual(result["result"], "QUEUED")
        self.assertEqual(result["action"], action)
        committed = self.durable_request()
        self.assertEqual(committed[0], QUEUED)
        replay = await prepare_delivery(self.worker, self.request_id)
        self.assertEqual(replay["result"], "ALREADY_QUEUED")
        self.assertEqual(self.durable_request(), committed)

    async def test_child_cannot_confirm(self):
        _, digest = await preview(self.parent, self.request_id)
        child = trusted_context(self.database, "example-child")
        with self.assertRaises(PermissionError):
            await confirm(child, self.request_id, digest)
        self.assertEqual(self.durable_request()[0], PENDING)

    async def test_other_household_cannot_access_request(self):
        other = trusted_context(self.database, household_id=2)
        with self.assertRaises(PermissionError):
            await preview(other, self.request_id)

    async def test_old_preview_cannot_approve_a_changed_trip(self):
        _, digest = await preview(self.parent, self.request_id)
        event = await load_event(self.parent, self.event_id)
        event.update_event_date(date(2026, 12, 16))
        await event.audit_as("Change the trip date before confirmation").save(self.parent)
        with self.assertRaises(ConfirmationRequired):
            await confirm(self.parent, self.request_id, digest)
        self.assertEqual(self.durable_request()[0], PENDING)

    async def test_trip_change_invalidates_approval_until_reconfirmed(self):
        await self.approve_current()
        event = await load_event(self.parent, self.event_id)
        event.update_event_location("Example park")
        await event.audit_as("Move the trip after parent approval").save(self.parent)
        with self.assertRaises(ConfirmationRequired):
            await prepare_delivery(self.worker, self.request_id)
        self.assertEqual(self.durable_request()[0], APPROVED)
        await self.approve_current()
        self.assertEqual((await prepare_delivery(self.worker, self.request_id))["result"], "QUEUED")

    async def test_changed_recipient_cannot_reuse_approval(self):
        await self.approve_current()
        request = await load_request(self.parent, self.request_id)
        request.update_recipient_address("different@example.invalid")
        await request.audit_as("Change the recipient under a synthetic approval").save(self.parent)
        with self.assertRaises(ConfirmationRequired):
            await prepare_delivery(self.worker, self.request_id)

    async def test_revoked_parent_authority_blocks_preparation(self):
        await self.approve_current()
        parent = await load_member(self.parent, self.parent_id)
        parent.update_can_confirm(False)
        await parent.audit_as("Revoke synthetic household confirmation authority").save(self.parent)
        with self.assertRaises(PermissionError):
            await prepare_delivery(self.worker, self.request_id)

    async def test_untrusted_caller_cannot_prepare_delivery(self):
        await self.approve_current()
        with self.assertRaises(PermissionError):
            await prepare_delivery(self.parent, self.request_id)
        self.assertEqual(self.durable_request()[0], APPROVED)

    async def test_failure_after_queue_write_rolls_back(self):
        await self.approve_current()
        before = self.durable_request()

        async def abort_after_write(tx):
            await prepare_delivery(tx, self.request_id)
            raise RuntimeError("injected failure after the queue write")

        with self.assertRaisesRegex(RuntimeError, "injected failure"):
            await self.worker.transaction(abort_after_write)
        self.assertEqual(self.durable_request(), before)


if __name__ == "__main__":
    unittest.main(verbosity=2)
