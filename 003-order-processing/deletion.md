# Delete an Order by saving audited intent

Remove an abandoned Order from normal queries while retaining its identity and
business values. Marking an object is only pending intent; the audited save is
the persistence boundary. [order_deletion.py](order_deletion.py) demonstrates
that distinction with the real generated Order library.

This is the TF-036 example for **public TeaQL Python 0.7.0, Python 3.10.12,
Linux and file SQLite**. It does not qualify recovery (TF-037), another runtime,
physical deletion, or an application retention policy.

## Run locally

Use the prerequisites in [the Order workflow](workflow.md). From this case
directory, with cargo-teaql 2.0.14 and Python/venv available:

```sh
python3 verify_deletion.py --report .case-runs/deletion-first.json
```

Choose a fresh report name. The runner evaluates the model, generates a fresh
console library, reads its instructions, requests current action/field Assist,
installs the pinned public dependencies, and initializes the synthetic fixture.
It runs deletion and a fresh-process readback under `python -O`. Independent
SQLite comparison covers every column and row in all four business tables.
All 24 original generated files must keep their bytes. The temporary consumer,
bytecode and venv are exit-cleaned; the report's sibling `.evidence` directory
retains the model, SQLite database and complete command diagnostics.

Agents set `TEAQL_SKILL_DIR` to the current Agent Kit `skills/build-teaql-app`
directory. The runner stamps the working model immediately before each
evaluation, generation and Assist request. Without a helper, unavailable caller
identity fields are declared `unknown`; the case's model UUID stays the same.

## Load current state and mark intent

Trusted application setup reuses `create_context` in
[order_app.py](order_app.py), installs the generated module, SQLite provider
and audit sink, then explicitly ensures schema readiness. Business queries are
bounded and supply a nonempty comment and purpose.

`lookup` loads the complete current Order by its business number and retains its
original ID/version. It requires at most one result. Do not reconstruct an
entity with a client-supplied ID/version or issue physical-delete SQL.

```python
pending = await lookup(context)
pending.mark_for_deletion()
```

The application then checks that there is no mutation SQL or new committed
audit, and a separate live query still returns the original Order. No save has
happened yet. A marked object in memory is not proof that storage changed.

## Save with a business reason

The reusable business function returns false when the live Order is absent:

```python
async def delete_order(context, number=NUMBER):
    order = await lookup(context, number)
    if order is None:
        return False
    await (order.mark_for_deletion()
        .audit_as("Remove the abandoned synthetic Order while retaining its identity")
        .save(context))
    return True
```

The actual captured SQL uses the authoritative optimistic version:

```sql
UPDATE customer_order_data SET version = ? WHERE id = ? AND version = ?
```

It affects one row, emits one committed deletion audit, and retains Order ID 1
with version **-2** in this run (previously 1). The row and all its business
values remain stored. No physical `DELETE` statement is issued. This observed
version is evidence for this operation, not a value to synthesize in client code.

## Choose the live or deleted population explicitly

The normal bounded query now returns no matching Order. The same query starts
from `Q.customer_orders().deleted_rows_only()` to inspect the tombstone:

```python
query = Q.customer_orders()
if deleted:
    query = query.deleted_rows_only()
```

`lookup` adds the business-number filter, limit 2, comment and purpose before
execution. The fresh-process check still finds no live Order and reads the
identical tombstone. This is inspection of retained state, not recovery or
creation of a replacement record.

## Exercise rejected and missing work

The [native receipt](verification-2026-12-09.deletion.json) and
[captured output](deletion-diagnostics-2026-12-09.log) retain these controls:

| Attempt | Observed result |
| --- | --- |
| Mark only, without save | No mutation SQL or committed audit; live row remains visible |
| Save deletion with blank audit reason | `RequestIntentError`, `REQUEST_COMMENT_REQUIRED`; no write SQL |
| Save a separately loaded stale live copy after deletion | Version-guarded UPDATE affects 0 rows; native `RuntimeError`; no committed audit |
| Delete already deleted or nonexistent live Order | Business function returns false |
| Restart and inspect deleted population | Same ID, note, number and negative version |

The stale-copy test requires the actual zero-row SQL. An unrelated exception,
timeout or preflight rejection cannot satisfy it. Independent before/after SQL
requires unchanged schema and physical row counts, unchanged unrelated rows,
and retained business values on the deleted root. All six item rows remain
unchanged in the table comparison. This does not qualify a cascade deletion,
relation-visibility policy or recovery of a whole graph.

Current public Write Assist supplies deletion but no recovery intent recipe;
[the missing-Assist report](missing-assist-recovery-2026-12-09.json) preserves
that gap. TF-037 remains unverified. No generated domain source was read or
changed. Generated-default mutation-policy warnings remain in the capture;
production authorization and retention policies belong to application setup.
