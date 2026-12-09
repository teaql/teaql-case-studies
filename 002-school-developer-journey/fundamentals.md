# Understand the first working School application

Complete [the quick start](quick-start.md) first. These focused lessons use that
same executed Python 0.7.0 / Linux / Python 3.10.12 / SQLite application,
[model](model.xml), [editable source](school_app.py) and
[seven-test receipt](verification-2026-12-09.json). They explain the demonstrated
path; they do not qualify another runtime or promise a production policy.

## Follow the task from model to stored result — TF-001

The concrete task is to create Riverside Primary School and read it in another
process. The model defines the domain; the public generator produces its library
and console workspace; the published runtime executes that library with the
configured SQLite service. Application-owned `create_school` and `read_school`
compose those APIs through trusted `context`.

Run `python3 verify.py --report .case-runs/fundamentals.json` from this directory.
The runner evaluates, generates, installs, starts and exercises the task rather
than stopping at code generation. Inspect its `captures` and `independent_sql`:
name is `Riverside Primary School`, capacity is `800`, and the saved identity is
positive. The fresh-process read matches the save. Generation readiness alone
would not prove any of those persisted values.

## Model the small domain before generation — TF-002

Open `model.xml`, an application-owned input. Platform is the seeded application
root. School Type contains complete PRIMARY/SECONDARY constant values. School
relates to those objects and declares name, address, established date, capacity
and active status. The root selects `data_service="sqlite"`.

The model keeps one stable `model_uuid` throughout this case. An independent
project copied from it needs a new identity; a continued version of this project
keeps its identity. This model describes a learning task, not an authorization
policy or an entire school information system. Evaluate the saved file using
`cargo teaql --input model.xml evaluate`; understand every diagnostic before
moving on to generation. Agent runs stamp provenance immediately before each
model-aware call as shown in the quick start.

## Generate and assemble the application — TF-004 / TF-070

From the editable workspace established in the quick start, run:

```sh
cargo teaql --input model.xml python-app-console --output python-app-console
python -m pip install --index-url https://pypi.org/simple \
  -c ../../dependencies.txt ./python-app-console
```

Read the generated **application** `AGENTS.md`, `README.md` and `pyproject.toml`.
They are instructions and setup metadata. They are different from the generated
domain implementation, which is not an API-discovery surface. The manifest pins
public `teaql==0.7.0`; the consumer receipt checks its installed package origin.

Start the console with the quick start's exact file connection setting. It
reports `school-management-service TeaQL console ready 3`. Next run the actual
save/read task; that startup banner does not mean the business School exists.
The library stays replaceable. Your fixture and application remain owned code.
The receipt fingerprints all 22 original generated files and checks them again
after the task, including failed-operation controls.

## Discover only the API you need — TF-005 / TF-067 / TF-068

Ask entity/action Assist before composing an operation:

```sh
cargo teaql --input model.xml python-assist-query/school
cargo teaql --input model.xml python-assist-write/school
```

Then request only fields used in that query, using their model names:

```sh
cargo teaql --input model.xml python-assist-query/school.name
cargo teaql --input model.xml python-assist-query/school.address
cargo teaql --input model.xml python-assist-query/school.student_capacity
```

`read_school` uses the returned `Q.schools_minimal()` entry, explicit selectors,
name predicate, identity ordering and limit of two. `create_school` uses the
Write Assist updaters and audited save. Read the actual generated application
instructions first; do not guess a plural or search emitted domain source for
method names. If the needed entity/action/field is missing after progressive
Assist and compiler diagnostics, retain those exact facts as `MISSING_ASSIST`
and stop that path. An imagined method is not a workaround.

## State why the query exists — TF-017

The business read uses these actual values before execution:

```python
.comment("Read the school saved by this quick start")
.purpose("Verify the selected school fields and persisted result")
.execute_for_list(context)
```

The comment describes what the operation does; the purpose explains the business
need. Fields, filter, order and limit are configured before the purpose stage.
The execution receives trusted context. A supplied purpose does not authenticate
an actor or grant row access.

After the one-time `create`, run `python school_app.py --database school.sqlite
--phase controls` in the installed workspace. The real controls reject blank
purpose, blank comment and blank audit reason with `RequestIntentError`, then
read the unchanged original values. The blank-audit diagnostic is
`REQUEST_COMMENT_REQUIRED`; retain its actual wording rather than inventing a
friendlier runtime error. The later address-edit lesson has its own runner.

## Read evaluation as a model check — TF-066

The complete model's retained evaluator result is zero errors, warnings and
suggestions. The deliberately incomplete `model-invalid-constant.xml` omits
SECONDARY's `display_order`; its separate report contains `KSML-CONSTANT-008`.
Read the rule, object/value and required field. Repair the model so that the
constant's value includes `display_order="2"`, then evaluate again. Do not
remove the negative fixture or edit generated code to hide the error.

The verifier expects that negative evaluation to reject, then generates from
the complete positive model only. Clean evaluation is followed by package
installation, compilation, real startup and business tests. It is not evidence
of completed runtime behavior, provider parity or security certification.

## Keep generated source replaceable — TF-069

Edit `model.xml`, `school_app.py` and fixtures in their owning case. Request
current Assist to discover model-derived APIs. Keep the generator-owned library
unchanged, so a later generation can replace it instead of erasing a hand patch.
The first task actually checks that its original 22 generated files remain
byte-identical. That is an integrity result for this task, not an assertion that
all future model changes are backward compatible.

[The separate regeneration lesson](growth.md) adds a field and reruns the
application unchanged with two fresh databases. Its own receipt distinguishes
that result from a database migration, which it does not test.

## Own the async task and its resources — TF-072 / TF-085

`create_context` performs trusted one-time assembly: install the generated
module, create the SQLite service, insert `dataService`, attach the audit sink
and disable ordinary SQL retention. `run` explicitly awaits `ensure_schema`;
repeating readiness produces no duplicate seed writes in this case.

Per-operation code receives the context and awaits each query/save. The command
uses one `asyncio.run` boundary. Its `finally` block awaits `service.close()` and
runs the owned telemetry shutdown through `asyncio.to_thread`. It does not close
a service before its awaited business operations finish. The tests exercise a
new process and independent file-SQLite verification, rather than relying on an
in-memory object still held by the creator.

This demonstrates the Python ownership path. It does not prescribe ownership of
a caller-borrowed SDK, browser resources or another runtime's executor.

## Read what the receipt actually proves — TF-096

Open `verification-2026-12-09.json` alongside source. It records actual versions,
commands, model evaluation, seven passed tests without skips, process captures,
independent stored values and 22 unchanged generated files. Negative tests must
reject the operation; a nonzero expected control is not a failed positive test.
The corrupt-capacity control is also exercised with `python -O`, so application
checks must remain active when Python assertions are disabled.

A package version alone does not prove a business task ran. This receipt applies
to its pinned sources and profile. The separately dated telemetry and growth
receipts add their own paths without changing this receipt's meaning. Look at
captured output and stored values before extending a claim to another feature,
language, host or provider.
