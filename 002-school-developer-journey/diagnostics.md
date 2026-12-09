# Follow a School query through native diagnostics

Explain why a selected School view returns its rows, share bounded SQL evidence,
and keep a declared private address outside diagnostic output. This runnable
case uses the published TeaQL Python 0.7.0 wheel on Linux/Python 3.10/SQLite.
Start with the [first application](quick-start.md). The original model and
application remain unchanged; this task uses the complete
[diagnostic model](model-diagnostics.xml), version 1.0.4, with the same model
UUID/parent and `_audit_mask_fields="address"` on School. Use a fresh database;
this task does not qualify migration of an existing installation.

## Run the complete task

Install Python 3.10 with venv support and cargo-teaql 2.0.14 as in the quick
start. Install the current [TeaQL Agent Kit](https://github.com/teaql/teaql-agent-kit)
and set `TEAQL_SKILL_DIR` to its absolute `skills/build-teaql-app` directory.
Run from the current agent shell so actual caller metadata can be discovered.
From `teaql-case-studies/002-school-developer-journey`, choose a new report path:

```sh
python3 verify_diagnostics.py --report .case-runs/diagnostics-first.json
```

The runner copies the saved complete model, captures and stamps actual caller
metadata before each model call, evaluates it, generates the advertised
application, reads its application instructions, and requests progressive
query/field/expression/debug Assist. It installs the pinned published package
and compares all 92 framework modules against the immutable public wheel.
No generated domain implementation is read for API discovery or edited.
All 22 original generated files are fingerprinted again at exit.

Five fresh-process tasks use the same committed application code: a cold read
on an empty SQLite file; explicit startup and an audited School save; a selected
relationship graph; a lookup with a private address binding; and a healthy
empty lookup. The runner independently checks every value in all three domain
tables, schema and allocators, and exercises optimized oracles on retained
damaged copies. Its report/evidence directory retains commands, original exit
codes, evaluated/submitted models, databases and full diagnostics. Temporary
consumers and virtual environments are removed after their children exit.

## Compose once, then run business requests

[school_diagnostics.py](school_diagnostics.py) installs the generated Runtime
Module, supplies the SQLite service and application safe-audit sink on trusted
`context`, and explicitly awaits `context.ensure_schema()` before saving.
Startup inserts one Platform and two SchoolType constants; repeating readiness
adds no audit event. Creating the School adds one committed audit event.
This is ordinary application initialization, outside the query below.

Use `context.enable_select_sql_log()` immediately before the diagnostic read.
Use `enable_all_sql_log()` when investigating a save, or
`enable_mutation_sql_log()` for mutation-only collection. These mode changes
clear prior entries. `context.disable_sql_log()` disables both categories;
`sql_logs()` reads the current retained entries. The original quick-start
factory disables retention explicitly. A new unmodified UserContext enables
query/mutation diagnostics and its default diagnostic sink; those defaults are
not the same as the quick-start factory's deliberate choice.

## Follow the actual selected relationship graph — TF-049

The application builds bounded child requests, attaches explicit local comments,
selects both relations and executes the root once with its purpose and trusted
context. The complete function in the source is the executable example:

```python
async def campus_view(context):
    types = (Q.school_types_minimal().select_name().limit(2)
        .comment(TYPE_COMMENT))
    schools = (Q.schools_minimal().select_name()
        .select_school_type_with(types).order_by_id_ascending().limit(2)
        .comment(CHILD_COMMENT))
    rows = await (Q.platforms_minimal().with_id_is(1).select_name()
        .select_school_list_with(schools).limit(1)
        .comment(ROOT_COMMENT).purpose(PURPOSE).execute_for_list(context))
    require(len(rows) == 1, 'One seeded campus')
    platform = E.platform(rows[0])
    require(platform.school_list().size().eval() == 1, 'One saved school in selected relation')
    return {'platform': platform.name().eval(),
        'school': platform.school_list().first().name().eval(),
        'school_type': platform.school_list().first().school_type().name().eval()}

```

The captured view is `Campus Learning Platform` → `Riverside Primary School`
→ `Primary`. This execution produced three real SELECT observations. The leaf
SchoolType observation retains this ordered business ancestry:

```text
purpose: Explain the campus school view through native execution evidence
Platform: Load the campus diagnostic view
Platform: select_school_list_with(...)
School: Load bounded schools belonging to this campus
School: select_school_type_with(...)
SchoolType: Load each selected school type
```

Its separate physical `trace_path` includes operation/request, the two relation
frames, provider `sqlite` and SQL operation `select`. Business intent is not
reconstructed from a SQL string. These are native parent/child request nodes,
not a source file/line stack. Three SELECTs are the observed plan for this exact
profile, not a promise of one SQL statement per builder call or a universal
query count across providers and optimizations.

## Share bounded SQL execution evidence — TF-050

Convert retained entries with [sql_evidence.py](sql_evidence.py), which follows
the current Debug Assist projection. It exposes operation, parameterized SQL,
parameter count, elapsed microseconds, result/affected-row cardinality, summary,
business `trace_chain` and physical `trace_path`. The application does not add
raw `params` or interpolated `debug_sql` to `SafeSQLExecutionEvidence`.

```python
context.enable_select_sql_log()
rows = await private_lookup(context, address)
evidence = public_sql(context.sql_logs())
```

The actual private lookup returns one row. Its SQL keeps provider placeholders;
its parameter count and cardinality come from the real entry, rather than an
illustrative query. Timings describe this execution and are not benchmarks.
The separately retained, runtime-projected expanded SQL is marked
`-- TeaQL MASKED; NOT REPLAYABLE`. Keep raw execution bindings and any trusted
plaintext debugging inside the authorized process boundary. Diagnostics still
contain schema and business intent; this example is not an anonymous public
query endpoint.

## Check masking against actual stored data — TF-052

[diagnostics-fixture.json](diagnostics-fixture.json) contains public synthetic
canaries, not customer information or credentials. The selected model explicitly
declares School.address private for audit/SQL logging. The saved address remains
the original canary in direct read-only SQLite inspection, while the observed
expanded SQL and application safe-audit field show `TE` + masking stars + `9C`.
Both public projections are checked for absence of the complete canary. The
bounded SQL projection omits bindings altogether.

Masking changes diagnostic representations; it does not encrypt the database or
change the value used by the driver. Only this declared address/profile and
these paths are verified here. Plaintext-debug opt-in and telemetry export of
this new private-field profile were not exercised by this task. See the separate
[standard telemetry case](opentelemetry.md) for its own version and execution
scope; its historical receipt is unchanged.

## Choose a safe audit projection — TF-055

The application supplies `on_safe_event(context, event)` at trusted startup.
After the audited save, the committed School event has kind `created` and its
address field has `masked=true`. The application copies only kind, entity and
the safe field records it needs. Read-only phases deliver no committed event.

Do not treat the entire SafeAuditEvent as an arbitrary JSON document: its opaque
governance metadata can contain native objects. Three earlier runs failed the
unchanged three-seed audit gate while a whole-event serializer was used. The
successful revision uses a bounded field projection. A separate synthetic
[protocol control](audit_projection_control.py) preserves the original opaque
Value rejection and confirms the bounded projection; it is not another business
save. The application sink in this case is in memory. Neither a callback nor
optional telemetry is a durable Outbox or a delivery guarantee.

## Distinguish an empty success from failure — TF-056

The cold ordinary read fails with native `teaql.sql.executor.TransportError`:
`Transport error: no such table: school_data`. It neither bootstraps the schema
nor produces a successful empty list. On this path no successful SqlLogEntry
is retained, so the report preserves the exception separately. After startup
and save, the absent-address lookup succeeds with zero rows and a real SELECT
cardinality of zero. Never catch a provider failure merely to return `[]`.
All five processes actually close their provider and shut down their owned
telemetry adapter.

## Evidence and limits

The [dated primary receipt](verification-2026-12-10.diagnostics.json),
[literal reader receipt](reader-diagnostics-2026-12-10.json) and
[development record](development-diagnostics-2026-12-10.json) preserve exact
source identities, failures and validation scope. Primary and reader references
may describe the same final literal execution; they are not two native runs.
[Framework provenance](diagnostics-framework-source.json) binds the public
wheel to committed upstream framework bytes, distinct from the generated SDK.

| Runtime | Qualification from this task |
| --- | --- |
| Python 0.7.0 / Linux / SQLite | Exact five-process diagnostics task verified |
| Java | Not executed by this case |
| Rust | Not executed by this case |
| TypeScript | Not executed by this case |
| Go | Not executed by this case |
| .NET | Not executed by this case |
| Swift | Not executed by this case |
| C++ | Separate release/profile path; not executed by this case |

The task does not extend historical seven-runtime receipts, qualify other
providers/hosts/exporters, prove source-line mapping, or qualify an existing
schema migration. Follow the runtime-owned trace-chain and logging contracts
for the design; use this receipt for its exact observed behavior.
