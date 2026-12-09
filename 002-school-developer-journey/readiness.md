# Own School startup readiness

Start the School application explicitly, then let ordinary storage reads report
what is available. A request that checks storage must not repair missing tables
or silently turn a provider failure into an empty successful list.

This [verified Python/SQLite example](verification-2026-12-10.readiness.json)
uses the original [model.xml](model.xml), public TeaQL Python0.7.0 and Linux/
Python3.10.12. It runs eight application phases and one real negative-control
process. It is a CLI storage-read scenario, not an HTTP liveness implementation.
The first School task and setup are in the [complete quick start](quick-start.md).

## Run the complete task

From this case directory, choose a fresh report name:

```sh
python3 verify_readiness.py --report .case-runs/readiness-first.json
```

Install Python3.10 with venv support and cargo-teaql2.0.14 as described in the
quick start. Agents set `TEAQL_SKILL_DIR` to the current Agent Kit's
`skills/build-teaql-app` directory. The runner needs the public generation
service and PyPI; business execution and verification happen locally. It
stamps a working model before each evaluation/generation/Assist call, requires
zero evaluator diagnostics, reads the generated application instructions and
requests current ensure-schema and progressive School/Platform Assist.

The runner generates a fresh consumer, installs the public pinned runtime,
checks that no source override is active, compiles the application and runs
nine real processes. It retains the database, command diagnostics and receipts
beside the chosen report and removes the temporary consumer/venv on exit.
Original model and generated library bytes remain unchanged.

## 1. Assemble without touching storage — TF-046

[school_app.py](school_app.py) installs `GENERATED_RUNTIME_MODULE` on a trusted
`UserContext` and supplies the SQLite data service and application audit sink.
Installation is passive. Driver instrumentation observes **zero SQLite
connections, statements and audits** during context/module assembly in every
application phase. The application does not maintain its own entity inventory
or handwritten setup DDL.

[school_readiness.py](school_readiness.py) keeps one explicit startup function:

```python
async def prepare_application(context):
    await context.ensure_schema()
```

Call it from the startup/admin/test boundary that owns reconciliation. Let
errors propagate; the real invalid-path control observes
`sqlite3.OperationalError: unable to open database file`, with no committed
seed audit. A liveness handler must not call this function.

## 2. Read without implicit readiness — TF-046

The same application defines this bounded storage read:

```python
rows = await (Q.schools_minimal().limit(1)
    .comment('Check bounded School storage without running startup reconciliation')
    .purpose('Keep ordinary reads separate from application readiness ownership')
    .execute_for_list(context))
```

Before startup, it raises the actual native
`TransportError: Transport error: no such table: school_data`. The database
still has zero schema objects and schema version0. SQLite may create its empty
file when opening the connection; no table or modeled seed is created. A
failed statement preparation is not emitted by SQLite's successful-statement
trace callback, so an empty trace is not described as a successful SELECT.

After explicit startup, a fresh context runs the same storage read successfully
with zero visible Schools. Its real driver trace contains a SELECT and **zero
DDL, mutations or audits**. This is a healthy empty result, distinct from the
cold provider failure. The returned length is bounded visibility, not an
unbounded School total.

The deliberate [bad-health control](probe_bad_health.py) calls readiness inside
its read check. It executes five real `CREATE TABLE IF NOT EXISTS` statements
on the prepared database. The same zero-DDL read gate rejects it even though
no seed row changes and no new audit is delivered. Idempotency does not make
reconciliation appropriate for every request.

## 3. Seed once, inspect again — TF-047

The first explicit readiness call creates the three domain tables and two ID
infrastructure tables from generated metadata. It commits one Platform and the
two modeled School Types, with **three application audit deliveries**. It does
not create the representative School from the model.

| Stored item | After startup | After repeated startup |
| --- | --- | --- |
| Platform | ID1, version1 | Same complete row and timestamps |
| School Types | IDs1001/1002, PRIMARY/SECONDARY, version1 | Same complete rows |
| School | No business row | No business row |
| New seed audits | 3 on the first call | 0 on later calls |

The application calls readiness twice in the first process and twice again in
new processes before and after the business create. Full independent snapshots
compare every domain column, allocator row and schema object. Repetition issues
schema guards and inspection SELECTs; **idempotent does not mean zero SQL or
zero DDL statements**. It means this unchanged model does not duplicate or
modify the established seeds or their allocator state.

## 4. Keep the business save separate

After readiness, the Assist-verified `create_school` function saves Riverside
School with its audit reason. It delivers one committed business audit and a
new process reads the same ID1/version1, references and business values. The
existing Platform and constants remain byte-for-value identical.

This public runtime's business ID allocation also executes two internal
`CREATE TABLE IF NOT EXISTS teaql_id_space` guards. The verifier checks those
exact observed guards, unchanged schema, and only the added School allocator
floor. It measures the following ordinary-read interval separately and keeps
its zero-DDL assertion. **The entire business save is not claimed to be free
of DDL statements.** The [development record](development-readiness-2026-12-10.json)
retains the two failed runs that initially measured the compound write/read
phase with the read-only assertion, including the diagnostic-only replay.

## Inspect the evidence and limits

The [primary receipt](verification-2026-12-10.readiness.json) includes exact
commands, published runtime origin, current service identity, eight application
phase results, the real bad-health rejection and independent snapshots. The
[literal reader receipt](reader-readiness-2026-12-10.json) identifies that same
final execution, not an additional counted acceptance run. Two corrupted
copies are rejected for a changed constant value and School capacity, including
an optimized-Python oracle run. All 22 generated files remain unchanged.

SQLite tracing delegates to real `sqlite3.connect` and `set_trace_callback`;
it replaces quoted string literals in retained diagnostic SQL. Inputs are
synthetic. This instrumentation is not a general privacy or SQL-redaction
qualification. Provider close and telemetry shutdown are really awaited on
all application paths, including both native errors.

The profile does not qualify changed/deleted constants, migration of an
existing schema, concurrent schema reconciliation, another provider/runtime,
an HTTP host, authorization policy or exporters. Existing historical receipts
keep their own dates, versions, scopes and outcomes.
