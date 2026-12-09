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

## Delta Checker registration and trusted derivation

A Checker record is a pending write delta, not a complete entity. On updates,
id and version may also be absent. Omitted fields mean unchanged, not null.
For a cross-field rule, the application must load the complete current entity
and bind a single-save validation view to that same object and original version.
The callback does not provide an implicit entity identity or full-row snapshot.
Merge supplied values into a validation-only view;
do not add unchanged fields to the write delta. Keep the final Checker read-only and retain the generated
checks and Fixes. The database version guard still rejects concurrent changes.

```python
from teaql.core import Value


def derive_context_text(context, record, field_name, resource_key):
    value = context.get_resource(resource_key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError("trusted text resource required")
    record[field_name] = Value.from_any(value)


def validation_view(record, previous, fields):
    view = {}
    for name in fields:
        if name in record:
            view[name] = Value.from_any(record[name])
        elif name in previous:
            view[name] = Value.from_any(previous[name])
        else:
            raise ValueError("complete validation view missing")
    return view


class _DeltaRegistryOverlay:
    def __init__(self, base, entity_type, composed):
        self.base, self.entity_type, self.composed = base, entity_type, composed

    def checker(self, entity_type):
        if entity_type == self.entity_type:
            return self.composed
        return self.base.checker(entity_type)


def install_delta_checker(context, entity_type, wrap):
    base = context.get_resource("checker_registry")
    if base is None:
        raise RuntimeError("generated checker registry missing")
    generated = base.checker(entity_type)
    if generated is None:
        raise RuntimeError("generated checker missing")
    composed = wrap(generated)
    if not callable(getattr(composed, "check_and_fix", None)):
        raise TypeError("a check_and_fix adapter is required")
    context.with_checker_registry(_DeltaRegistryOverlay(base, entity_type, composed))
    return base
```

The composed adapter implements
`check_and_fix(context, record, location, results)`: run the application Fix,
call the retained generated Checker's `check_and_fix`, then append structured
`CheckResult` values without changing the checked record. Other entity types
must delegate to the retained registry. Bind and close the application-owned
single-save scope, restore its registry in finally, and reject saves missing
that required scope. Never infer an absent update ID/version from the delta.

Choose canonical field names, entity types and resource keys in trusted code
from the model and current used-field Assist, never from a request dictionary.
Set actor/tenant resources when composing context; derive their business fields
before generated validation. Reject client attempts to override these sources.
Context-derived attribution is not row authorization or proof of tenancy.
Verify actual create/partial-update/rejection/concurrent-save paths for the
selected runtime/provider; this recipe does not grant cross-language parity.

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
