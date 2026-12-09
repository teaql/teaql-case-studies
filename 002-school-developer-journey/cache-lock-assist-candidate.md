<!-- ephemeral -->

# TeaQL Python Runtime Customization

The application lifespan owns the runtime module, provider, request policy, trusted tenant and
App audit sink. Never populate these resources from Pydantic/request or federation payloads.

```python
from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from teaql.runtime import RuntimeModule, UserContext


GOVERNANCE_KEYS = frozenset({
    "tenant", "trusted_tenant", "provider", "schema_provider", "data_service",
    "request_policy", "audit_sink", "app_audit_sink", "hard_limit", "continuous_page",
})


def configured_runtime(
    module: RuntimeModule,
    schema_provider: Any,
    request_policy: Any,
    trusted_tenant: str,
    app_audit_sink: Any,
) -> UserContext:
    if not trusted_tenant.strip():
        raise ValueError("a trusted tenant is required")
    return (
        module.into_context()
        .with_schema_provider(schema_provider)
        .with_request_policy(request_policy)
        .with_app_audit_event_sink(app_audit_sink)
        .insert_resource("trusted_tenant", trusted_tenant)
    )


async def readiness(context: UserContext) -> None:
    context.require_resource("request_policy")
    context.require_resource("schema_provider")
    context.require_resource("trusted_tenant")
    if not context.require_resource("trusted_tenant").strip():
        raise ValueError("a trusted tenant is required")
    await context.ensure_schema()


def reject_governance_override(value: Any) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            if key in GOVERNANCE_KEYS:
                raise ValueError(f"untrusted governance override: {key}")
            reject_governance_override(nested)
    elif isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        for nested in value:
            reject_governance_override(nested)
```

Generated query and audited mutation code receives only this context. `readiness` must reach the
real provider. Raw row audit remains module-owned and separate from masked App audit. Public DTOs
may contain allow-listed business fields, never the governance keys rejected above.

## Runtime telemetry

Observability is optional and application-owned. Construct
`teaql.runtime.opentelemetry.OpenTelemetryRuntimeTelemetry` from the
application's tracer and meter, then call
`context.with_runtime_telemetry(telemetry)`. Keep the no-op default when absent.
The application owns bounded SDK processors, OTLP exporters, `force_flush` and
shutdown; exporter failure must never change business results. Telemetry setup
does not call `ensure_schema`.
TeaQL derives `teaql.error.category` from the native error type. Sampling never
controls or replaces App Audit Sink delivery. Do not generate a Collector,
additional exporters, auto-discovery, or a telemetry configuration DSL.

## Process-local cache and local locks

The following framework surface is published in TeaQL Python 0.7.0. Keep
trusted application namespaces in keys and cache plain selected business views,
not live generated entities, contexts, providers or authorization decisions.
A hit does not reload the database. Invalidate after a confirmed application
write, or explicitly accept staleness; cache invalidation is not part of the
business transaction and is not durable delivery.

TTL is in seconds: a positive value expires by the process monotonic clock;
`None`, zero and negative values do not expire automatically. The optional type
argument makes a mismatched value a miss. Values are held in process-global
memory, so different contexts in the same process share keys. Copy mutable views
at the application boundary. Another process has separate memory, even with the
same key; this does not provide distributed exclusion or shared remote caching.

Timeout and lease are in milliseconds for the local lock. A non-positive timeout
means an immediate attempt; a non-positive lease has no automatic expiry.
Ownership is the context identity inside this process. A lease can expire while
work still runs; it does not fence a stale writer. Await business work before
releasing in `finally`. Local coordination never replaces database transactions,
version checks, application authorization or qualified distributed locking.

```python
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
```

The current unconfigured `context.try_remote_lock(key, timeout_millis, expire_millis)`
fallback returns `True`; it is not a
remote acquisition acknowledgement. Fail closed with the guard above before
using a remote-lock path. Configuring an object alone does not qualify its
transport, exclusion, expiry, recovery or fencing semantics. Remote cache/lock
providers, Redis, cloud hosts and other runtimes need independent real execution
and are not established by these process-local helpers.

---

## TeaQL seven-language assist contract

Apply the verified Rust semantic ceiling while using only the exact PYTHON generated and
runtime APIs. Discover APIs through the generated application AGENTS.md and progressive
model-aware Assist. Do not inspect generated domain-library source.

- Do not create plurals by appending `s` or `es`; use the centralized generated plural.
- Human and non-human entities use different generated predicate vocabularies. Preserve
  forms such as “who are active” and “whose email is”; never infer them from English.
- Configure filters, projection, paging, and other query options before `purpose(...)`.
  Comment may appear anywhere in the chain. Purpose enters the executable stage; execution
  requires both values, but comment does not have to immediately precede purpose.
- Every execute/list/stream and every save accepts exactly one context argument:
  `UserContext`. Name that argument `context`, never `runtime`; data services and global
  policy are injected when the context is built. Reserve `runtime` for process-level
  runtime ownership, provider/pool setup, and module assembly.
- Tenant, merchant, identity, permissions, request policy, purpose policy, hard limit,
  and continuous-page cursor policy come only from trusted context, never dynamic JSON or TFP.
- If the required operation is absent after current entity/action and required field
  Assist, stop that path and report MISSING_ASSIST. Do not guess an API or search the
  generated library as a fallback.
- Create each application-owned source file once. After its first compile attempt,
  repair only the smallest block identified by the exact compiler or test diagnostic.
  Preserve unrelated code; do not rewrite the complete file as an error-recovery loop.
- Before a repair that would replace more than 25% of an existing application file,
  stop and report LARGE_REWRITE_REQUEST with the file, exact diagnostic, reason, and
  estimated scope. Initial creation and model-driven regeneration are not repairs.

Capability: `runtime-custom`.

- Keep trusted dependencies and global runtime policy in UserContext initialization.
  Custom providers, policy hooks, and audit sinks must not add execute/save arguments.
- Preserve immutable row audit events and a separate customizable App Audit Sink.
  Include health, integration, and negative governance tests for every customization.


## Standard OpenTelemetry module

Use the optional standard module supplied by the selected TeaQL runtime. Match
its version to the runtime dependency selected by the model and workspace;
keep local source or internal Registry overrides during development. Do not
upgrade to an unrelated public release just to enable telemetry. A runtime
without this module reports `module_unavailable`; package installation alone
does not enable export.

On a supported backend, configure these trusted process variables before startup, never
through a query, JSON or TFP payload:

```bash
export TEAQL_TELEMETRY_ENABLED=true
export TEAQL_TELEMETRY_SERVICE_NAME=payment-service
export TEAQL_TELEMETRY_OTLP_ENDPOINT=http://localhost:4318
```

Without enablement, startup reports `disabled` and all three activation variables;
no SDK export resources are created. Enabled startup reports safe effective
settings, full recording and masking. Invalid settings produce a fixed safe
diagnostic, not a claim of successful export. Never print credentials or raw
configuration values.

The module automatically records supported Q, graph mutation and physical SQL
operations as traces, logs and metrics. SQL is expanded with masked parameters;
plaintext debugging never authorizes plaintext telemetry export. Full recording
does not promise lossless delivery when bounded queues or exporters fail.
Do not add per-method spans or replace the customer's global SDK providers.

Keep schema reconciliation explicit. Run the generated ensure-schema and seed
flow through the same configured runtime to observe startup settings and audited,
idempotent seeding. Telemetry setup must not run ensure-schema implicitly.
Flush and shut down the owned pipeline at application shutdown, not per query.
Exporter failures do not change business results; durable business audit remains
an independent path.


### Python assembly

Select the `telemetry` extra on the application's existing `teaql` dependency
(`teaql[telemetry]`), retaining the version and source or Registry selected by the
workspace. UserContext startup loads the module only when enabled. No application
SDK initialization or per-method spans are required; set the three variables
before starting the process.
