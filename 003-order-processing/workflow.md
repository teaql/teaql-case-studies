# Edit a draft Order without losing its graph or its winner

Run a small Order application, read three Orders and their two-item graphs,
change Notebook quantity from 2 to 3 and verify total 5100 cents after restart.
Then reject an independently loaded stale edit and prove rollback when the root
UPDATE has already succeeded before a stale child UPDATE fails.

The executed profile is **public TeaQL Python 0.7.0, Python 3.10.12, Linux x86_64
and file SQLite**. This example has no HTTP endpoint, customer deployment or
production row-access policy. Money is integer USD cents; application code
validates quantity/price bounds and recomputes totals. The model does not enforce
those business rules automatically.

## Run the complete example

Install Git, Python with `venv`/pip and cargo-teaql 2.0.14. Follow the current
[TeaQL Agent Kit](https://github.com/teaql/teaql-agent-kit) for agent runs and set
`TEAQL_SKILL_DIR` to its `skills/build-teaql-app` directory. Clone the public case
repository, then run:

```sh
git clone https://github.com/teaql/teaql-case-studies.git
cd teaql-case-studies/003-order-processing
python3 verify.py --report .case-runs/order-first-run.json
```

The runner evaluates before public generation, reads the application instructions,
requests entity/action and used-field Assist, installs exact public dependencies
and compiles the application. It uses a fresh temporary consumer and venv.
Twelve real processes cover bootstrap/seed, eight first-flow operations and two
conflict controls. Three independent oracle checks also run with Python
optimization enabled. Original databases, evaluated model and complete diagnostics
remain beside the report; temporary consumer/build dependencies are removed.
Choose a new report path on subsequent runs.

The completed run ends with `"status": "PASS"` and `"scratch_removed": true`.
Inspect `runtime`, `evaluation`, `cases` and the independent snapshots, rather
than treating that final label as the whole result. The recorded evaluation is
zero errors, warnings and suggestions; all 24 original generated files retain
their bytes. The existing School and historical Order receipts are unchanged.

## Keep an editable workspace

From the case directory, create a new workspace and install its generated library:

```sh
mkdir -p .case-runs/workspace
cp model.xml order_app.py fixture.json .case-runs/workspace/
cd .case-runs/workspace
python3 -m venv .venv
. .venv/bin/activate
```

Agent runs stamp the working model immediately before **each** evaluate, generation
or Assist call, retaining its case UUID:

```sh
python3 "$TEAQL_SKILL_DIR/scripts/model_provenance.py" stamp --input model.xml
```

Evaluate, generate and install after that preparation:

```sh
cargo teaql --input model.xml evaluate
cargo teaql --input model.xml python-app-console --output python-app-console
python -m pip install --index-url https://pypi.org/simple \
  -c ../../dependencies.txt ./python-app-console
```

Read `python-app-console/AGENTS.md`, `README.md` and `pyproject.toml`. Keep generated
library files unchanged. The editable business code is `order_app.py`, outside
that library. Obtain current action help, then only the fields you use:

```sh
cargo teaql --input model.xml python-assist-write/customer_order
cargo teaql --input model.xml python-assist-write/order_item
cargo teaql --input model.xml python-assist-query/customer_order
cargo teaql --input model.xml python-assist-query/customer_order.order_item_list
cargo teaql --input model.xml python-assist-query/customer_order.order_note
cargo teaql --input model.xml python-assist-debug/customer_order
```

The runner retains the full progressive discovery path, including expressions,
ordering/filter fields and item arithmetic fields. Never discover APIs by searching
generated domain implementation. Report a precise missing action/field and native
diagnostic as `MISSING_ASSIST` if this path cannot supply an operation.

## Configure once, seed once

`create_context` installs the passive generated module, configures the SQLite
service, attaches the application's safe audit sink and disables ordinary SQL
retention. Each command explicitly awaits schema readiness before business work.
The owned service and telemetry resources close in `finally` after awaited work.
Run against one new file:

```sh
python order_app.py --database order.sqlite --phase bootstrap
python order_app.py --database order.sqlite --phase seed
python order_app.py --database order.sqlite --phase draft-graph
```

`seed` creates the fixture; it is not an upsert and must not be rerun to simulate
an idempotent read. Each Order and its two items form one graph before one audited
root save. Creation uses the awaited `new_entity(context)` calls returned by
current Write Assist; no entity is reconstructed from untrusted JSON. Separate
Orders in the fixture are separate saves, not one all-fixture transaction.

The saved fixture has three Orders, six items and total 3850 for each Order.
The notebook contributes 2 × 1250 and the pen contributes 3 × 450. Status badge
colors/progress are fully specified constant metadata; they do not implement
state transitions or payment behavior.

## Load the complete graph deliberately — TF-025

The Order query explicitly selects its item relation:

```python
.select_order_item_list_with(
    Q.order_items().order_by_sku_code_ascending().order_by_id_ascending().limit(101))
```

The application bounds parents separately. Before recomputing an Order total,
`load_order` requires exactly one Order and at most 100 children. The 101-row read
is an overflow detector, not a truncated preview used for arithmetic. `Q` loads;
`E` reads the selected values without an implicit database query. A relation that
was not selected is different from a loaded empty list. This first task tests
complete two-item graphs; deeper graphs and optimization plans need separate runs.

## Distinguish loaded note states

Run these reads before editing:

```sh
python order_app.py --database order.sqlite --phase note-value
python order_app.py --database order.sqlite --phase note-null
python order_app.py --database order.sqlite --phase note-empty
python order_app.py --database order.sqlite --phase note-not-loaded
```

The first three explicitly select `order_note`: a value remains `Leave at
reception`, SQL NULL gets the null-only fallback `No note`, and empty text stays
empty. The fourth deliberately omits the field from a minimal projection. Both
`eval()` and `or_if_null(...)` must raise `TeaQLNotLoadedError`, retaining the
missing canonical `order_note` path in `to_wire()`. A default is not a hidden load.

## Recompute and save one graph — TF-033 / TF-034

Run the business mutation and read it in a new process:

```sh
python order_app.py --database order.sqlite --phase invalid-quantity
python order_app.py --database order.sqlite --phase draft-edit
python -O order_app.py --database order.sqlite --phase restart-readback
```

`edit_order` loads the complete current Order and children, requires DRAFT and
USD, validates every line and computes from the complete bounded population.
It rejects 0, -1, 1.5, 101 and Boolean `true` through that same business entry point
before a save. Rejected quantities leave every stored field/version/timestamp
unchanged, verified independently.

The intended change updates the existing notebook quantity to 3, line total to
3750 and root total to 5100. The loaded child belongs to this graph's mutation
ledger. Save the root **once** with the actual business reason:

```python
await order.audit_as(
    "Correct Notebook quantity and recompute the complete Order total").save(context)
```

Do not separately save the child to approximate that atomic graph operation. The
new process reads the same result. Independent SQLite checks root/item versions
advance to 2, pen and other Orders remain unchanged, and total equals the sum of
all active lines. Buyer-reference filters are not tenant authorization.

## Reject a stale winner and prove real rollback — TF-035 / TF-038

The complete verifier makes two independent copies of the seeded database before
the positive edit. On one copy it loads two separate current Order graphs, commits
`Reviewed winner` from one, then attempts the other copy's stale note. The captured
parameterized SQL has the real optimistic precondition:

```sql
UPDATE customer_order_data SET order_note = ?, update_time = ?, version = ?
WHERE id = ? AND version = ?
```

That actual UPDATE affects zero rows. The native error is `RuntimeError` with
`Mutation provider did not return authoritative persisted state for CustomerOrder`.
The error name alone would not establish a conflict. The run requires the actual
version-guarded zero-row statement and independently verifies that the committed
winner survives at version 2.

On the other copy, an independently loaded item first commits its product-name
winner. The stale composed graph then attempts quantity/total correction. Its
retained statement order is:

```text
CustomerOrder UPDATE: 1 affected row
OrderItem UPDATE with original version: 0 affected rows
Graph save rejected; 0 committed audits from that failed graph
```

Independent SQLite confirms the earlier root UPDATE was rolled back: total 3850,
root version 1, original quantities/totals and the independent item winner at
version 2. It does not accept a generic exception, timeout, busy database or a
preflight-only failure as proof of this rollback path. Safe diagnostic output
omits raw parameters and interpolated SQL.

## Read the scope and retained diagnostics

The [new native receipt](verification-2026-12-09.json) binds model, fixtures,
expected inputs, owned application/oracle/runner and public dependencies. It
records the actual SQL, native errors, database snapshots, generated fingerprints
and cleanup. A deliberately damaged item quantity is rejected by the independent
oracle under `python -O`; the original positive databases remain unchanged. SQLite timestamp fields in this public profile are integer Unix
milliseconds. [An earlier oracle assumed ISO text](development-oracle-2026-12-09.json);
its failure remains separate. [Earlier model findings](development-model-2026-12-09.md)
were repaired in model source before generation.

This is the first graph/edit/conflict task. Summaries, Facets, retained-ID pages,
deep graphs, cross-save transactions, multi-tenant authorization and incremental
aggregation are not granted verification by this receipt. TF-094 remains a
design-only lesson. Other languages, hosts, providers, HTTP endpoints and cloud
infrastructure need separate evidence.

Episode mapping correction: the composed atomic-save/rollback demonstration belongs
to TF-038. TF-037 is reserved for deleted-record recovery and remains unverified
by this case receipt. This heading/register correction changes no commands or
native source; the dated reader receipt retains its original guide hash.
