# Validate a School edit without losing its unchanged fields or trusted reviewer

An active School must have capacity of at least one. An inactive School may
have zero capacity. Reject a capacity-only patch when the existing School is
active, and reject reactivation when its existing capacity is zero. Attribute
accepted edits to the trusted context's reviewer rather than a client field.

The executed profile is **public Python 0.7.0 / Python 3.10.12 / Linux / file
SQLite**. The additive [model-admissions.xml](model-admissions.xml) has version
1.0.3 and preserves the original model UUID; it adds `reviewed_by_reference`.
This example creates a **fresh database**, not an existing-database migration.
The original model, rules, directories and earlier receipts remain independent.

## Run the complete example

Use Git, Python 3.10 with venv/pip and cargo-teaql 2.0.14, as in the
[quick start](quick-start.md). Agents follow the current
[Agent Kit](https://github.com/teaql/teaql-agent-kit) and set `TEAQL_SKILL_DIR`
to its `skills/build-teaql-app` directory. From this case directory, run:

```sh
python3 verify_admissions.py --report .case-runs/school-admissions-first.json
```

Choose a fresh report path. The runner stamps/evaluates the saved complete
additive model before public generation, requires zero errors/warnings/
suggestions, reads the generated application instructions, obtains entity/action
and used-field Assist, and installs exact public dependencies without a runtime
source override. It runs all eleven application processes under `python -O`.
Two independent complete-table oracle commands also run under optimization.

The result is PASS with `scratch_removed: true`. Model, Assist, SQL/error logs,
original databases, full snapshots and deliberately corrupted copies remain
beside the report. Temporary consumer/venv and owned child processes are
cleaned up. The [primary receipt](verification-2026-12-10.admissions.json) and
[literal reader record](reader-admissions-2026-12-10.json) identify the same
final reader execution, not two separately counted acceptance runs.

## Assemble trusted context and preserve the generated Checker

[admissions_rules.py](admissions_rules.py) builds on the existing module,
SQLite provider and audit setup in [school_app.py](school_app.py). The trusted
composition code sets the actor resource and runtime user identifier; callers
cannot submit either through the business dictionary. A permanent School guard
requires an application save scope. Other entity types delegate to the generated
registry, so root/constants readiness and generated checks remain installed.

Each command awaits `ensure_schema`, awaits its business work, then closes the
owned provider and telemetry in `finally`. Use a context per application owner;
this sample rejects an already-active School save scope rather than sharing
its mutable scope across concurrent request handlers.

The [bundled Assist recipe](delta-assist-school.md) provides
[delta_setup.py](delta_setup.py): registry overlay, validation-only value merging
and context text derivation. Its producer revision is recorded in
[delta-assist-source.json](delta-assist-source.json). It is an **undeployed
source candidate**, not a claim that public runtime-custom Assist already
contains this recipe. The application and SDK use public Python 0.7.0.

## 1. Load the complete current School — TF-042

[school_admissions.py](school_admissions.py) accepts only declared business
fields and loads the current entity through bounded, purpose/comment-bearing Q.
It captures `SchoolSaveScope.update(school, events)` **before** applying edits.
The immutable `SchoolBefore` view retains ID, original version, active and
capacity from that same loaded object. An incomplete projection raises the
native NotLoaded error; missing values are not replaced with null or defaults.

The application save adapter checks object identity and original ID/version
before entering its single-save context. It closes the scope and restores the
permanent guard in `finally`, including failures. Another object, an altered
original-version binding, closed scope and direct unbound SDK save are rejected
before mutation SQL. This is an application boundary for **one School root**,
not a generic graph-wide identity API supplied by the runtime.

## 2. Merge only a validation view — TF-042

The real published callback is `check_and_fix(context, record, location,
results)`. Its `record` is a pending delta. A capacity-only update actually
contains `student_capacity` and omits **active, ID and version**. The application
must not infer that the School is inactive, empty or unidentified from those
omissions. Its bound loaded-object view supplies the unchanged fields.

After its application Fix and retained generated Checker, the custom Checker
uses this actual helper call:

```python
candidate = validation_view(
    record, previous, ('active', 'student_capacity'))
```

`previous` comes from the bound `SchoolBefore`, never the incoming dictionary.
The custom rule reads active/capacity from the candidate and appends a structured
`min` violation on `student_capacity` when active is true and capacity is below
one. It keeps the checked delta read-only. The baseline is not written back:
an address-only edit emits no active/capacity assignments in its actual UPDATE.

The observed sequence is:

| Operation | Result | Stored active / capacity / version |
| --- | --- | --- |
| Create | Accepted | true / 800 / 1 |
| Capacity-only → 0 | Rejected, min | true / 800 / 1 |
| Active-only → false | Accepted | false / 800 / 2 |
| Capacity-only → 0 | Accepted | false / 0 / 3 |
| Active-only → true | Rejected, min | false / 0 / 3 |
| Active true + capacity 400 | Accepted | true / 400 / 4 |
| Address-only correction | Accepted | true / 400 / 5 |

Both rejected combinations execute **zero mutation SQL** and deliver zero
committed School audits. Their complete stored snapshots, including timestamps
and reviewer reference, remain unchanged. The generated required-name rule is
also exercised and still rejects before mutation SQL/audit.

## 3. Derive reviewer attribution from context — TF-043

The application Fix runs before the generated validation:

```python
derive_context_text(
    context, record, 'reviewed_by_reference', ACTOR_KEY)
```

Both canonical field name and resource key are trusted code constants. The
helper requires nonblank context text and writes it as `Value`; it never takes
this value from the request. The generated required field is therefore checked
after trusted derivation. Current E/used-field Assist supplies the exact query
and read APIs for the new modeled property.

The created School records `registry-admin-7`. Accepted edits from the second
trusted context record `registry-admin-9`; a later address edit from the first
context records `registry-admin-7` again. The failed capacity edit under actor 9
preserves the stored actor 7 reference because nothing committed. Independent
SQL checks the exact reviewer in every phase. The development probe also uses
actor `registry-probe-9`, different from the model's representative literal,
and observes that exact persisted value.

The business boundary rejects `reviewed_by_reference`, its camelCase spelling,
actor/context/provider/identity/version overrides and invalid scalar types
before any provider query or audit. A missing trusted actor fails preparation
before mutation SQL. Attribution is **not row authorization**, tenant isolation
or evidence that an external user was authenticated by this CLI fixture.

## 4. Preserve the real version guard

A separate database exercises a controlled interleaving with two independent
contexts. One School is inactive at version 2 when the stale object and its
validation view are loaded. Another context enables it and commits version 3.
The old view's capacity-zero edit is logically valid for its old inactive state,
but its actual `UPDATE ... WHERE id = ? AND version = ?` affects **zero rows**.
No committed audit is delivered for the failed stale save; the independent
winner remains active, capacity 800, version 3. Fresh-process readback confirms
both the main and concurrency database outcomes.

A validation view does not replace optimistic concurrency, transactions or
provider qualification. This task does not establish behavior for arbitrary
nested School graphs, another runtime/provider or shared request contexts.

## Inspect the evidence

The [independent oracle](check_admissions_database.py) reads all columns in the
three domain tables, validates original constants/root/relations/timestamps,
and permits only each phase's intended edits. It rejects a forged reviewer and
a changed constant in separate damaged copies. Seventeen input/scope/generated-
check/NotLoaded controls and eleven real application processes are retained.
No generated domain-library implementation was read or modified.

The [original gap record](missing-assist-admissions-2026-12-10.json),
[published framework identity](framework-rules-source.json) and
[development record](development-admissions-2026-12-10.json) preserve discovery
and earlier attempts. The first full run correctly rejected `updated_address`,
an expected-output fixture field accidentally passed to the create boundary.
The repair explicitly forms the five-field fixture DTO; it does not weaken the
allowlist. Do not pass fixture metadata as client input.
