"""Exact source-rendered retained-ID Assist recipe; no generated SDK edits."""
from Q import Q

from teaql.runtime.context import InMemoryIdSetStore


def install_customer_order_id_store(context, trusted_actor, store=None):
    if not isinstance(trusted_actor, str) or not trusted_actor.strip():
        raise ValueError("a trusted actor is required")
    context.with_user_identifier(trusted_actor)
    if store is None:
        store = InMemoryIdSetStore(max_entries=16, max_bytes=1048576)
    context.set_id_set_store(store)
    return store


async def retained_customer_order_page(
    context, offset, limit, namespace, ttl_seconds, max_ids
):
    if (type(offset) is not int or offset < 0 or type(limit) is not int
            or not 1 <= limit <= 10000):
        raise ValueError("invalid retained page bounds")
    if (not isinstance(namespace, str) or not namespace.strip()
            or type(ttl_seconds) is not int or ttl_seconds <= 0
            or type(max_ids) is not int or max_ids <= 0):
        raise ValueError("invalid retained page configuration")
    page = await (Q.customer_orders_minimal().order_by_id_ascending()
        .offset(offset).limit(limit)
        .optimize_pagination_with_id_set_config(namespace, ttl_seconds, max_ids)
        .count()
        .comment("Read a bounded Customer Order page from its retained identities")
        .purpose("Browse the same matching ID set with explicit state lifetime")
        .execute_for_list(context))
    return page, context.id_set_plan(), context.id_set_count()
