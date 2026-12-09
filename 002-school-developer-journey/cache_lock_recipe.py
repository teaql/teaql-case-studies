from teaql.runtime import UserContext


def cached_school_view(context: UserContext, key: str) -> dict | None:
    view = context.get_from_local_cache(key, dict)
    return None if view is None else dict(view)


def remember_school_view(
    context: UserContext, key: str, view: dict, ttl_seconds: int | None = 30,
) -> None:
    context.put_to_local_cache(key, dict(view), ttl_seconds)


def forget_school_view(context: UserContext, key: str) -> None:
    context.remove_from_local_cache(key)


def try_school_lock(
    context: UserContext, key: str, timeout_millis: int, expire_millis: int,
) -> bool:
    return context.try_local_lock(key, timeout_millis, expire_millis)


def release_school_lock(context: UserContext, key: str) -> None:
    context.unlock_local(key)


def require_remote_lock_provider(context: UserContext):
    provider = context.get_resource("RemoteLockProvider")
    if provider is None or not all(
        callable(getattr(provider, name, None))
        for name in ("try_remote_lock", "unlock_remote")
    ):
        raise RuntimeError("a remote lock provider is required")
    return provider
