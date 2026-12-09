# TeaQL Quick Start: Run Your First School App

Build a small School application, save Riverside Primary School and query it
back from SQLite in a new process. The model, application, fixtures, runner and
[execution receipt](verification-2026-12-09.json) are all in this case.

The recorded profile is **TeaQL Python 0.7.0, Python 3.10.12, Linux x86_64 and
file SQLite**. The public console generator was exercised with cargo-teaql
2.0.14. This guide does not qualify another runtime, provider or host.

## Get the complete example

You need Git, Python 3.10+ with `venv`/pip, the Cargo-based TeaQL client and
network access to the generation service and public package index. Install a
missing client with `cargo install cargo-teaql --version 2.0.14 --locked` after
installing Rust/Cargo from rustup.rs. First-time installation time varies.

```sh
git clone https://github.com/teaql/teaql-case-studies.git
cd teaql-case-studies/002-school-developer-journey
python3 --version
cargo teaql --version
python3 verify.py --report .case-runs/first-run.json
```

The verifier evaluates the saved model before generation, requests current
Assist, generates/installs the console library, runs its actual startup and
executes seven business tests. It uses a fresh temporary consumer, then removes
its generated/build/venv outputs. Your editable model and application stay here;
the report's sibling evidence directory retains the databases and captures.
Choose a new report name for a later run: earlier receipts are protected.

If a coding agent runs the example, first load the current
[TeaQL Agent Kit](https://github.com/teaql/teaql-agent-kit) and set
`TEAQL_SKILL_DIR` to its `skills/build-teaql-app` directory. The verifier stamps
fresh caller provenance on a working model copy before each model-aware call.
Without that helper it declares unavailable actor fields `unknown`, preserving
the model UUID. No additional TeaQL API key is required for the standard path.

The captured final run includes:

```text
Model Ready — 0 errors, 0 warnings, 0 suggestions
PASS console-startup
PASS business-tests
```

The receipt records seven passed tests, zero failed/skipped, runtime `0.7.0`,
22 original generated files unchanged and `scratch_removed: true`.

## Keep an editable application workspace

The following steps expose the same path for development rather than deleting
the generated library after verification. Run them from this case directory.
Use a new workspace if you already have one; do not overwrite an earlier project.

```sh
mkdir -p .case-runs/workspace
cp model.xml .case-runs/workspace/model.xml
cp school_app.py school-fixture.json .case-runs/workspace/
cd .case-runs/workspace
python3 -m venv .venv
. .venv/bin/activate
cargo teaql services
```

For agent-driven work, stamp the working model immediately before each
following `evaluate`, generation or Assist command:

```sh
python3 "$TEAQL_SKILL_DIR/scripts/model_provenance.py" stamp --input model.xml
```

Keep the case's model UUID when reproducing or modifying this project. A newly
independent project copied as a template receives a new UUID; do not edit
provenance fields by copying another agent's identity.

### Evaluate the model

[model.xml](model.xml) defines Platform, School Type constants and School.
Its complete values connect the graph and describe the SQLite profile.

```sh
cargo teaql --input model.xml evaluate
```

Read the entire diagnostic. This saved model passed with zero errors, warnings
and suggestions. The deliberately incomplete
[constant fixture](model-invalid-constant.xml) is rejected with
`KSML-CONSTANT-008`; [its actual diagnostic](evaluation-invalid-2026-12-09.md)
points to the missing SECONDARY `display_order`. Repair the model and reevaluate;
never generate from that negative fixture or patch emitted code to hide it.

### Generate, install and start

```sh
cargo teaql --input model.xml python-app-console --output python-app-console
python -m pip install --index-url https://pypi.org/simple \
  -c ../../dependencies.txt ./python-app-console
```

Read `python-app-console/AGENTS.md`, `README.md` and `pyproject.toml`. The generated
manifest pins `teaql==0.7.0`. Keep its library unchanged; write business behavior
in `school_app.py`.

Start the generated console against the same file the business task will use:

```sh
(cd python-app-console && TEAQL_DATABASE_CONNECTION_STRING=../school.sqlite python -m app.main)
```

The actual console reports `school-management-service TeaQL console ready 3`.
It installs the passive runtime module, configures the SQLite provider and
explicitly ensures schema. Readiness alone is not evidence that a School was saved.

### Discover the API

Request the entity/action first, then only the query fields used by the task:

```sh
cargo teaql --input model.xml python-assist-write/school
cargo teaql --input model.xml python-assist-query/school
cargo teaql --input model.xml python-assist-expression/school
cargo teaql --input model.xml python-assist-query/school.name
cargo teaql --input model.xml python-assist-query/school.address
cargo teaql --input model.xml python-assist-query/school.student_capacity
```

The verifier also retains Platform query and ensure-schema Assist. Generated
library source is not an API discovery tool. If Assist is insufficient, retain
the exact missing action/field and compiler diagnostic as `MISSING_ASSIST`.

## Save one School

Application setup belongs in `create_context`: install the generated module,
configure the file provider, attach the application's audit sink and explicitly
ensure schema. The business function receives that trusted context.

`create_school` loads the seeded Platform, creates a School with
`Q.schools().comment(...).purpose(...).new_entity(context)`, then applies the
updaters returned by Write Assist. The complete function is in
[school_app.py](school_app.py); the saved input is [school-fixture.json](school-fixture.json).
Its save is:

```python
await school.audit_as("Create Riverside School for the developer quick start").save(context)
```

Execute the actual application:

```sh
python school_app.py --database school.sqlite --phase create
```

Run `create` once for this workspace. It creates a record; it is not an upsert.
The initial identity is 1 in a fresh database. Do not rerun creation to simulate
an idempotent read or silently delete an existing database to reuse that identity.

## Read it back in a new process

```sh
python school_app.py --database school.sqlite --phase read
```

The query is bounded and selects only the values needed by this view:

```python
rows = await (Q.schools_minimal()
    .select_name().select_address().select_student_capacity()
    .with_name_is(fixture["name"]).order_by_id_ascending().limit(2)
    .comment("Read the school saved by this quick start")
    .purpose("Verify the selected school fields and persisted result")
    .execute_for_list(context))
```

`E.school(row)` reads loaded values. The captured School result is:

```json
{"id": 1, "name": "Riverside Primary School", "address": "12 River Road, Springfield", "student_capacity": 800}
```

The two-row bound detects an unexpected duplicate instead of silently choosing
one. The application requires exactly one row and checks every displayed value.
It closes its owned provider and telemetry pipeline when the task ends.

## Check the failure boundaries

```sh
python school_app.py --database school.sqlite --phase controls
```

Blank purpose, blank comment and blank mutation audit reason all raise
`RequestIntentError`; the failed change leaves the stored address intact.
The standalone verifier also reads all persisted business fields with an
independent SQLite connection, confirms seed counts and verifies that a damaged
capacity is rejected even when `school_app.py` runs with `python -O`.

The runtime emits `MUTATION-POLICY-001` warnings for its generated default policy.
They remain in the receipt. Audit intent and successful persistence do not
establish a production authorization policy; this example does not expose an
HTTP endpoint or accept caller-supplied trusted context.

## Continue from this project

Edit the model and the application-owned code here, obtain current Assist and
rerun the affected checks. Keep generated library files replaceable. Follow the
series' regeneration lesson for a separately executed model-change workflow;
this first run does not claim that later lesson has already passed.

The tutorial and source are maintained together in Case Studies 002. Video
scripts and TA-001 visuals live in the Conformance campaign; website articles
link this case. The video target is about eight edited minutes, not a claim
that cold setup completes within eight minutes.

The [OpenTelemetry continuation](opentelemetry.md) now has its own executed
Python/SQLite/Collector profile and separate receipt. It adds optional startup
configuration while reusing this same application-owned School task.

Continue with [an audited address correction and library regeneration](growth.md),
or [focused explanations of this first task](fundamentals.md).
