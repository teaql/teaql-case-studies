# Retry Order intent only after identifying the transaction outcome

Change an Order note, fail after a real save, and determine whether another
business write is appropriate. The task distinguishes confirmed rollback,
uncertain commit acknowledgement and committed data with failed completion.
A single generic error cannot make that decision for the application.

The executed profile is **published Python 0.7.0 / Python 3.10.12 / Linux /
file SQLite**, using the original Order model and three-Order/six-item fixture.
The runtime and generated SDK are public artifacts without a source override.
The bundled transaction-outcome Assist recipe is an **undeployed source
candidate**; public Write Assist currently omits the detailed outcome recipe.
Neither the fixture nor this task is a production authorization policy.

## Run the complete task

Use Git, Python 3.10 with venv/pip, cargo-teaql 2.0.14 and the prerequisites in
the [Order workflow](workflow.md). Agents follow the current
[Agent Kit](https://github.com/teaql/teaql-agent-kit), setting `TEAQL_SKILL_DIR`
to its `skills/build-teaql-app` directory. From `003-order-processing`, run:

```sh
python3 verify_outcomes.py --report .case-runs/order-outcomes-first.json
```

Use a fresh report path each time. The runner stamps/evaluates before public
generation, requires zero errors/warnings/suggestions, reads the application
instructions, requests action and used-field Assist and installs exact public
dependencies. It compiles the application and runs nine processes: seed, four
independent outcome tasks and four fresh-process readbacks. Feature phases run
under `python -O`; checks use explicit guards, not removable assertions.

The final result is PASS with `scratch_removed: true`. Original SQLite files,
model, Assist, SQL evidence, logs and complete independent snapshots remain
beside the report. The temporary consumer/venv and its child processes are
cleaned up. The [primary receipt](verification-2026-12-10.outcomes.json) and
[literal reader record](reader-outcomes-2026-12-10.json) identify the same final
reader execution, not two counted acceptance runs.

## Assemble once and keep one context argument

[order_app.py](order_app.py) owns trusted module/provider/audit assembly.
[order_outcomes.py](order_outcomes.py) awaits explicit readiness and closes its
owned provider and telemetry in `finally`. Business methods receive the trusted
context. The callback to `context.transaction(work)` receives the transaction-
bound context; every query/save inside it uses that context.

The [bundled rendered Assist](transaction-assist-customer-order.md) supplies
[transaction_setup.py](transaction_setup.py):

```python
from teaql.runtime import GraphCommittedError, TransactionOutcomeUnknown

async def save_customer_order_in_transaction(context, entity, audit_reason):
    async def work(transaction_context):
        return await entity.audit_as(audit_reason).save(transaction_context)
    return await context.transaction(work)
```

Load the complete current entity through `load_order`, validate the intended
business edit and retain its original version. Do not reconstruct the entity
from request JSON or use a reduced projection for a save. The original model,
generated library and existing edit/conflict tutorials remain unchanged.

## 1. Confirm rollback before retrying retained intent — TF-039

The application loads Order 1, whose note is `Leave at reception`, version 1.
It edits the note, then saves through the callback's context:

```python
async def work(transaction_context):
    await order.audit_as('Stage note intent before the planned rollback control').save(transaction_context)
    staged = brief(order)
    raise planned
```

The actual implementation records `staged` outside the callback for verification.
The deliberate application exception occurs **after** a real one-row Order
UPDATE. Inside the transaction, readback has staged version 2. The outer
transaction rolls back and preserves the exact original callback error.

An independent context observes the original stored note and version 1. No
committed App Audit is delivered for that failed transaction. The original
object has its original version **1** and still carries the **edited note**.
The task retries that same object without another `update_order_note` call;
its new transaction persists the intended note at version 2 with one committed
root audit. Independent SQL confirms every unrelated field and child unchanged.

This verifies this specific prepared scalar edit. It does not promise that
every arbitrary object/callback/provider can be retried after any exception.
The classifier deliberately calls a generic error
`operation_failed_verify_rollback`, rather than claiming rollback from its type.

## 2. Treat an unconfirmed outcome as unknown — TF-039

[outcome_adapter.py](outcome_adapter.py) is an explicit **test adapter**, installed
only in trusted context assembly for the two uncertainty controls. Real reads,
mutations and transaction work go to the published SQLite provider. The adapter
injects acknowledgement loss either before delegating commit, or after the real
delegate commit returns. These are controlled boundary injections, not observed
natural SQLite network failures.

Both executions report:

```text
TransactionOutcomeUnknown
transaction outcome unknown; reload the affected records
```

Yet their independently observed stored outcomes differ:

| Injected boundary | Actual stored note/version | Application decision |
| --- | --- | --- |
| Before delegate commit | Original note / 1 | Reload and reconcile |
| After delegate commit | Edited note / 2 | Reload and reconcile |

Both affected entities reject another save with the native unknown-outcome
error. A fresh context does not bypass that entity fence. Neither rejection
starts another provider transaction or issues mutation SQL. A fresh **load**
through an independent context reads the actual database outcome; restarting
the process confirms it. The application does not automatically replay either
business mutation.

A conservative unknown outcome is not a confirmed rollback. Reconcile the
current row and the original business intent, including any external effects,
before deciding whether new work is needed. This sample has no durable business
idempotency key or external payment operation.

## 3. Separate committed data from failed delivery — TF-040

The delivery task installs a real application-owned App Audit Sink that fails
its safe-event callback. The Order UPDATE commits before completion delivery.
The native result is:

```text
GraphCommittedError
committed = True
graph committed; one or more completion actions failed
```

Its failure tuple contains the actual application delivery error. The entity
and independent database both contain the edited note at version **2**. An
error response here does not mean that persistence rolled back.

The sample's sink temporarily retains the failed safe event **in memory**.
After the local delivery becomes available, it calls only that application's
`on_safe_event` callback again. The second delivery attempt succeeds and issues
**zero additional UPDATEs**. The code never re-saves the business graph to retry
the callback. A fresh process independently reads the committed note/version.

This demonstrates the separation of persistence and completion failure. The
volatile pending event is **not a durable Outbox**, crash recovery, remote
acknowledgement, deduplication or a guarantee of eventual delivery. Those tasks
belong to the separate [planned change-delivery case](../004-order-change-delivery/).
Raw row audit and the customizable App Audit Sink also remain separate paths.

## Inspect the evidence and preserve the boundary

The independent oracle reads all columns in all four domain tables, checks
SQLite integrity/foreign keys, and permits exactly the intended note/version/
update-time change for a committed task. The pre-commit unknown control leaves
the full stored graph unchanged. Optimized oracle commands pass for all four
outcomes. Deliberately changing the Order version or an unrelated child is
rejected; both damaged copies and exact diagnostics are retained.

[Assist source identity](transaction-assist-source.json), the
[original missing-recipe record](missing-assist-outcomes-2026-12-10.json) and
[published framework authority](outcome-framework-authority.json) separate
public runtime behavior from the candidate guidance. The fixture's commit
acknowledgement faults and local callback failure are explicit controls. They do
not qualify another runtime/provider, natural network outage, authorization
policy, telemetry exporter or durable message-delivery system.
