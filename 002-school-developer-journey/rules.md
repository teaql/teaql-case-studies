# Normalize a School, reject invalid capacity, and locate the error

Save a padded School name as `Riverside Primary School`, then reject capacity
2000 before any write. Present that rejection in English and Chinese without
making a client parse either sentence. This is the executed companion for
TF-041, TF-044 and TF-045; its implementation is [school_rules.py](school_rules.py).

The verified profile is public **TeaQL Python 0.7.0, Python 3.10.12, Linux and
file SQLite**. Start with the [quick start](quick-start.md) for the client and
application setup. Other runtimes, providers and hosts are unverified here.

## Run the complete example

From this case directory, with Python/venv and cargo-teaql 2.0.14 available:

```sh
python3 verify_rules.py --report .case-runs/rules-first.json
```

Use a fresh report name each time. The runner evaluates a working model copy,
requires zero diagnostics, generates a fresh console library, requests entity
and relevant field Assist, installs pinned public dependencies, and runs the
application with `python -O`. It also reads SQLite independently and checks that
all 22 original generated files retain their bytes. Its temporary consumer and
venv are removed on success and failure; the sibling `.evidence` directory
retains the database, model and complete command diagnostics. Agents set
`TEAQL_SKILL_DIR` as described in the quick start; each model-aware request is
stamped immediately before submission.

The actual [receipt](verification-2026-12-09.rules.json) records `status: PASS`,
one committed School audit, no repeated seed audits, and `scratch_removed: true`.
The [captured native output](rules-diagnostics-2026-12-09.log) includes the real
callbacks, structured violations and warnings. This command runs the business
scenario locally; it does not depend on GitHub Actions.

## Install application rules once, preserving generated checks

`create_context` in [school_app.py](school_app.py) owns module, SQLite and audit
assembly. Before readiness or business saves, `run` adds an application registry
around the already installed generated registry:

```python
base = context.get_resource("checker_registry")
require(base is not None, "Keep the generated registry")
context.with_checker_registry(ApplicationCheckerRegistry(base, events))
```

The wrapper delegates other entity names to `base.checker(entity)`. For School
it requires the generated checker and executes these steps in order:

```python
def check_and_fix(self, context, record, location, results):
    self.fix.apply(record)
    self.base.check_and_fix(context, record, location, results)
    self.checker.check(record, location, results)
```

This is an application composition order, not a claim that every generated or
runtime rule in every language shares one global ordering. Preserve the base
checker: replacing it would lose the model's required-name validation.

Current public `runtime-custom`, `write` and `i18n` Assist omit this registration
recipe. [The retained MISSING_ASSIST report](missing-assist-rules-2026-12-09.json)
records that gap. Q/E and field methods come from current Assist; the registry,
callback and Value contracts come from the exact published runtime framework
wheel, whose URL, SHA-256 and reviewed interfaces are recorded in
[framework-rules-source.json](framework-rules-source.json). The verifier checks
installed framework bytes against it. No generated domain implementation is
read or changed, and this case does not claim the public Assist gap is fixed.

## Normalize supplied values, then check without changing them

The application Fix accepts a supplied text name through `Value`, collapses its
whitespace, and writes back a Value. The custom Checker sees that result and
remains read-only; the example compares the record before and after checking.
The real callback trace is:

```text
app-fix:   "  Riverside   Primary   School  " → "Riverside Primary School"
app-check: observedName="Riverside Primary School", capacity=800, readOnly=true
```

For a supplied capacity above 1000 the Checker appends this structured violation:

```python
results.append(CheckResult(
    "max", (location or ObjectLocation()).property("student_capacity"),
    input_value=capacity, system_value=1000, entity_type="School"))
```

The callback record is a **pending write delta**, not a complete entity. A
capacity-only edit omits `name`; omission means unchanged, not SQL NULL. The
Fix touches supplied text only, and the field Checker skips an absent capacity.
Do not derive a cross-field invariant from missing values in this callback.
TF-042 cross-field validation requires its own implementation and run.

Business code still loads the complete current School, changes capacity through
the Assist-discovered setter, and supplies a meaningful audit reason:

```python
school = await current_school(context, fixture)
school.update_student_capacity(2000)
await school.audit_as("Reject School capacity above the application limit").save(context)
```

The runner catches `CheckException`, verifies `rule_id == "max"`, checks the
canonical model location, and requires zero mutation SQL and zero committed
audits. Independent SQLite still finds capacity 800 and version 1.

## Let the client use structure, and localize presentation

Application setup installs the generated `teaql-i18n.json` catalog with the
built-in catalog as fallback. The trusted context selects `en` or `zh-CN` with
`context.set_locale_code(...)`; the business save stays identical. An unsupported
`xx-unsupported` locale raises `UnsupportedLocaleError` and preserves the prior
locale. This example does not expose a client-controlled context factory.

The two actual wire records share these fields:

```json
{
  "ruleId": "max",
  "entityType": "School",
  "location": [{"kind": "property", "name": "student_capacity"}],
  "instancePath": "/studentCapacity",
  "inputValue": 2000,
  "systemValue": 1000
}
```

Their `message` values differ:

| Locale | Captured message |
| --- | --- |
| `en` | `The student capacity must not exceed 1000.` |
| `zh-CN` | `student capacity不得大于1000。` |

Use the location for field placement and the stable rule identity for program
behavior. Show the message to a person; do not parse it to recover a field or
limit. The Chinese output deliberately retains the English field label: the
runtime emitted `CHECKER_MESSAGE_LABEL_FALLBACK`, which remains in the capture.
This run verifies that fallback, not a fully translated application catalog.

## Keep negative controls and scope explicit

Submitting actual `None` for the required name still triggers the generated
`required` rule before SQL/audit. A first development control incorrectly assumed
required text also meant nonempty text. Empty text is present in this model;
the original failure and repair are retained in
[development-rules-2026-12-09.json](development-rules-2026-12-09.json). A business
nonblank-name requirement would need an explicit extra rule and verification.

This case verifies ordered application rules, preserved generated checks, field
locations and two presentation locales on this profile. It does not qualify
cross-field checking, trusted tenant derivation, every locale, automatic
translation, browser hosting or another runtime. Generated-default mutation
policy warnings remain visible; this is not a production authorization policy.
