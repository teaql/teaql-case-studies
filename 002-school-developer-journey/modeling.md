# Model the first School domain

Save a School that belongs to the application Platform and uses one modeled
School Type. Follow the [complete quick start](quick-start.md) for installation,
progressive Assist, editable application setup and individual create/read
commands. This lesson explains the domain decisions in that working task.

The [fresh modeling rerun](verification-2026-12-09.modeling.json) uses public
TeaQL Python 0.7.0, Python 3.10.12, Linux and SQLite. Seven native tests pass,
including repeated readiness and new-process business readback. The separate
[read-only SQL inspection](modeling-inspection-2026-12-09.json) checks every
modeled constant and the actual stored relationships. Other runtimes and
providers need their own runs. The [literal reader rerun](reader-modeling-2026-12-09.json)
separately repeats both commands below against another fresh consumer.

## Reproduce the task

From this case directory, choose a new report name:

```sh
python3 verify.py --report .case-runs/modeling-first.json
```

An agent sets `TEAQL_SKILL_DIR` to the current Agent Kit before running it. The
runner stamps a working copy immediately before each model-aware call, evaluates
the complete model, generates a fresh consumer, requests current Assist,
installs the public pinned runtime and runs startup plus business tests. It
removes the temporary consumer at exit and retains the report's sibling
`.evidence/` directory. Do not erase an earlier database to reuse its identity.

The final run reports `Model Ready — 0 errors, 0 warnings, 0 suggestions`, then
`PASS console-startup` and `PASS business-tests`. Read the report to check the
seven test names, runtime origin, unchanged generated files and exit cleanup.

## Give the application a root — TF-009

The XML `<root>` is the model container. The `platform` entity is the installation
anchor used by this example. They serve different purposes. [model.xml](model.xml)
keeps the three entity declarations flat beneath `<root>`:

| Declaration | Responsibility | When its rows enter this application |
| --- | --- | --- |
| Platform | Name and URL for this installation | Explicit startup readiness |
| School Type | Finite PRIMARY and SECONDARY classifications | Explicit startup readiness |
| School | The School the developer creates | Audited business save |

`school_app.py` installs `GENERATED_RUNTIME_MODULE`, supplies the SQLite service
and calls `await context.ensure_schema()`. That is one-time application setup,
not part of every business function. The task then loads Platform 1 with a
bounded, commented and purposeful query before associating the new School.

The generated console reporting three entities means the application is ready.
It does not mean Riverside School exists. The business `create` phase must still
run. A fresh-process `read` and independent SQL prove the saved row exists and
references Platform 1 and School Type 1001.

This small example has no merchant or tenant-isolation qualification. Its
installation Platform does not establish a production authorization boundary.

## Choose module responsibilities — TF-010

The same file declares these explicit review groups:

| Entities | `_module` | `_module_key` | Review responsibility |
| --- | --- | --- | --- |
| Platform | Organization | organization | Installation identity and URL |
| School Type, School | Academics | academics | School classification and business data |

Keep School Type with the School task because the classification and its use
change together. Review the installation anchor separately: a change to a
platform URL is a different decision from a new academic classification. For
this three-entity app, one flat model remains easy to review.

The two keys do not create separate servers, databases, runtime modules or
transaction boundaries. The actual application installs one generated runtime
module and uses one SQLite service. This receipt does not exercise multi-file
`_include`, cross-module deployment or moving an existing database between
models. A larger model needs its own evaluated and executed change before those
operations become a working tutorial.

## Declare complete constants — TF-014

School Type declares `id="id()"`, `name="string()"`, `code="string()"`,
`display_order="number()"`, `_constant="true"` and `_identifier="code"`.
Its two complete `_value` rows are:

```xml
<_value id="1001" name="Primary" code="PRIMARY" display_order="1" />
<_value id="1002" name="Secondary" code="SECONDARY" display_order="2" />
```

Ordinary School instances do not declare these technical IDs in KSML.
The application uses the Assist-provided `school.update_school_type_to_primary()`
setter, then saves the School with a nonblank business audit reason. It does not
insert another PRIMARY row inside each business operation.

The negative [constant fixture](model-invalid-constant.xml) omits SECONDARY's
`display_order`. Evaluation rejects it with `KSML-CONSTANT-008`. Repair the model
before generation; do not delete that negative test or edit emitted files.

Readiness has an explicit owner. `school_app.py` calls `ensure_schema()` twice
and requires no extra seed audits from the second call. The tests also open a
new process and verify exactly one Platform plus the two original School Type
IDs/codes. This proves repeatability for the recorded unchanged model. It does
not qualify renaming, deleting or migrating constants in an existing database.

## Inspect the persisted boundary

After the verifier finishes, use Python's independent SQLite reader. This
opens its retained original database read-only and prints actual values:

```sh
python3 - <<'PY'
import sqlite3
from pathlib import Path
p = Path('.case-runs/modeling-first.evidence/school.sqlite').resolve()
with sqlite3.connect(f'file:{p}?mode=ro', uri=True) as db:
    print('Platform:', db.execute('SELECT id,name,version FROM platform_data').fetchall())
    print('Types:', db.execute('SELECT id,code,display_order,version FROM school_type_data ORDER BY id').fetchall())
    print('School:', db.execute('SELECT id,platform,school_type,version FROM school_data ORDER BY id').fetchall())
PY
```

Captured output from the fresh run:

```text
Platform: [(1, 'Campus Learning Platform', 1)]
Types: [(1001, 'PRIMARY', '1', 1), (1002, 'SECONDARY', '2', 1)]
School: [(1, 1, 1001, 1)]
```

School Type display order is stored as exact decimal text on this SQLite path.
The independent inspection also checks each classification's name and Platform
reference. The business fixture's School values and its version are checked by
the seven-test runner. Model examples, startup seeds and saved business rows
therefore have separate, observable roles.

`MUTATION-POLICY-001` generated-default policy warnings remain in the native
captures. Nothing here approves that default policy for production, grants
another runtime/provider coverage or expands historical seven-runtime receipts.
