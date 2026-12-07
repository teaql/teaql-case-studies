"""Application-owned confirmation policy; generated TeaQL files stay unchanged."""
from __future__ import annotations

import hashlib
import json

from E import E
from Q import Q

PENDING, APPROVED, QUEUED = 1001, 1002, 1003


class ConfirmationRequired(ValueError):
    pass


def require_household(context, household_id):
    if household_id != context.require_resource("authorized_household_id"):
        raise PermissionError("outside the authenticated household")


async def load_request(context, request_id):
    request = await (Q.rsvp_requests().with_id_is(request_id).limit(2)
        .comment("Load the complete RSVP for a confirmation decision")
        .purpose("Check household ownership and the current RSVP state")
        .execute_for_one(context))
    if request is None:
        raise LookupError("RSVP not found")
    require_household(context, E.rsvp_request(request).household_id().eval())
    return request


async def load_event(context, event_id):
    event = await (Q.school_events().with_id_is(event_id).limit(2)
        .comment("Load the school event being reviewed")
        .purpose("Bind confirmation to the current trip details")
        .execute_for_one(context))
    if event is None:
        raise LookupError("event not found")
    require_household(context, E.school_event(event).household_id().eval())
    return event


async def load_member(context, member_id):
    member = await (Q.family_members().with_id_is(member_id).limit(2)
        .comment("Load a participant in this RSVP")
        .purpose("Check current household membership and confirmation authority")
        .execute_for_one(context))
    if member is None:
        raise PermissionError("family member not found")
    require_household(context, E.family_member(member).household_id().eval())
    return member


def reviewed_action(request, event):
    """This exact summary is displayed before the parent confirms its digest."""
    r, e = E.rsvp_request(request), E.school_event(event)
    return {
        "request_id": r.id().eval(), "household_id": r.household_id().eval(),
        "event_id": e.id().eval(), "child_id": r.child_id().eval(),
        "title": e.event_title().eval(), "date": e.event_date().eval().isoformat(),
        "location": e.event_location().eval(),
        "source": e.source_reference().eval(),
        "consent_revision": e.consent_revision().eval(),
        "response": r.response_choice().eval(),
        "recipient": r.recipient_address().eval(), "command_key": r.command_key().eval(),
    }


def action_digest(action):
    encoded = json.dumps(action, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


async def preview(context, request_id):
    request = await load_request(context, request_id)
    event = await load_event(context, E.rsvp_request(request).school_event_id().eval())
    action = reviewed_action(request, event)
    return action, action_digest(action)


async def confirm(context, request_id, reviewed_digest):
    async def work(tx):
        request = await load_request(tx, request_id)
        if E.rsvp_request(request).request_status_id().eval() == QUEUED:
            raise ValueError("a queued command cannot be approved again")
        members = await (Q.family_members()
            .with_login_subject_is(tx.require_resource("authenticated_subject")).limit(2)
            .comment("Resolve the parent from the authenticated session")
            .purpose("Authorize this household confirmation")
            .execute_for_list(tx))
        if len(members) != 1:
            raise PermissionError("a unique authenticated family member is required")
        parent = members[0]
        require_household(tx, E.family_member(parent).household_id().eval())
        if not E.family_member(parent).can_confirm().eval():
            raise PermissionError("this family member cannot confirm attendance")
        await load_member(tx, E.rsvp_request(request).child_id().eval())
        event = await load_event(tx, E.rsvp_request(request).school_event_id().eval())
        current_digest = action_digest(reviewed_action(request, event))
        if current_digest != reviewed_digest:
            raise ConfirmationRequired("the action changed after the parent viewed it")
        request.update_approved_by(parent)
        request.update_approved_digest(current_digest)
        request.update_request_status_to_approved()
        await request.audit_as("Parent confirmed the displayed child, trip and RSVP").save(tx)
        return current_digest

    return await context.transaction(work)


async def prepare_delivery(context, request_id):
    """Persist one authorized command. This function never sends email."""
    if context.require_resource("may_prepare_delivery") is not True:
        raise PermissionError("only the trusted delivery service may prepare a command")

    async def work(tx):
        request = await load_request(tx, request_id)
        r = E.rsvp_request(request)
        if r.request_status_id().eval() not in (APPROVED, QUEUED):
            raise ConfirmationRequired("a parent has not confirmed this RSVP")
        parent = await load_member(tx, r.approved_by_id().eval())
        if not E.family_member(parent).can_confirm().eval():
            raise PermissionError("the parent's confirmation authority was revoked")
        await load_member(tx, r.child_id().eval())
        event = await load_event(tx, r.school_event_id().eval())
        action = reviewed_action(request, event)
        if r.approved_digest().eval() != action_digest(action):
            raise ConfirmationRequired("the approved action changed; ask the parent again")
        if r.request_status_id().eval() == QUEUED:
            return {"result": "ALREADY_QUEUED", "command_key": r.command_key().eval()}
        request.update_request_status_to_queued()
        await request.audit_as("Queue the exact parent-confirmed RSVP command").save(tx)
        return {"result": "QUEUED", "command_key": r.command_key().eval(), "action": action}

    return await context.transaction(work)
