# Load the School relationship and preserve its values

Build a School view that can tell an unselected relationship from a genuinely
empty collection, then save an optional website without losing exact business
values or confusing a campus label with a technical ID. The model, editable
application and runner live together in this case.

This is an **additive learning profile on a fresh database**: public TeaQL Python
0.7.0, Python 3.10.12, Linux and file SQLite. It preserves the School project's
UUID and uses model version 1.0.2. It does not migrate an existing School database
or qualify another runtime/provider. The original quick-start model and all its
receipts remain separate.

## Run the complete example

Use the [quick-start prerequisites](quick-start.md#get-the-complete-example),
then run from this case directory with a fresh report name:

```sh
python3 verify_value_states.py --report .case-runs/value-states-first.json
```

For agent work, load the current TeaQL Agent Kit and set `TEAQL_SKILL_DIR` before
running the verifier. The runner stamps a working model copy immediately before
every evaluation, generation and current Assist request. It requires zero
errors, warnings and suggestions, reads the generated application instructions,
installs the pinned public package, compiles the application and runs seven
separate processes. It hashes the generated files before/after and removes its
owned consumer and virtual environment at exit. Databases and diagnostics stay
in the report's sibling `.evidence/` directory. Use another report name to rerun.

[model-value-states.xml](model-value-states.xml) extends this project's model with
three fields, whose rationale is in [the model source note](value-states-model-source.json):

```xml
website="https://school.example.org?"
annual_budget="12345.6700001"
campus_code="CAMPUS-0042"
```

The trailing `?` marks the website optional. Budget is a decimal value. Campus
code is an application business label. These are model declarations, not a seed
School: the application still creates the business row explicitly.

## Assemble the application once

[school_app.py](school_app.py) supplies the trusted context factory: install the
generated runtime module, configure one file SQLite service and attach the
application audit sink. Each application process explicitly ensures schema,
awaits its work, then closes the provider and shuts down its owned telemetry.
The business functions in [school_value_states.py](school_value_states.py) take
that context rather than configuring a provider themselves.

The runner uses `python-app-console` for this model, then requests entity/action
Assist followed by only its used fields. Its [consumer helper](value_states_consumer.py)
records exact commands and public runtime origin. Generated domain-library
implementation is neither searched for API discovery nor edited.

The phase sequence is `empty`, `create`, `inspect`, `empty-string`, `clear`,
`required`, `restart`. All use the same retained database; the final process runs
under `python -O`. Each phase prints one `SCHOOL_VALUE_STATES_RESULT` JSON record
alongside any retained runtime diagnostics. The independent verifier compares
all rows and columns in all three tables after every phase.

## Express the references and their bounds — TF-011

School references its Platform and School Type through attributes:
`platform="platform()"` and `school_type="school_type()"`. The entities stay
flat in XML. The reverse `Platform.school_list` is model-derived, not a nested
copy of the School declaration. School has a single required Platform reference; the reverse side is a
collection of Schools. That collection shape is not a three-School cardinality
constraint. The original saved row references Platform 1 and Primary type 1001.

Select a reverse relation explicitly. This actual application supplies a
separately bounded child request with deterministic order, then bounds the
parent as well:

```python
child=(Q.schools_minimal().select_name().select_website()
    .order_by_id_ascending().limit(3)
    .comment('Select at most three Schools for the platform value-state lesson'))
entity=await (Q.platforms_minimal().with_id_is(1)
    .select_school_list_with(child).limit(1)
    .comment('Load one Platform and explicitly select its bounded School relation')
    .purpose('Distinguish an unloaded relation from an observed empty or populated collection')
    .execute_for_one(context))
```

The `empty` process runs before business creation and observes a loaded size of
zero. After creation, the `inspect` process reads one School. It also explicitly
selects the forward Platform reference and reads `Campus Learning Platform`.
Neither E traversal nor reading the loaded child list performs another query.

The limits bound this lesson's returned graph; a three-row child selection is
not a proof that an arbitrary installation has at most three Schools. This is
a single-parent example, not batch Top-N or a production ownership policy.
No cascade-delete, authorization or multi-tenant isolation claim follows from
the modeled references.

## Keep missing selection distinct — TF-016

The same Platform loaded without `select_school_list_with(...)` has no observed
School collection. Calling this expression raises the actual
`TeaQLNotLoadedError`:

```python
E.platform(partial).school_list().size().eval()
```

Its structured diagnostic identifies canonical `school_list`, client path
`/schoolList` and a preload suggestion. The test verifies zero additional SQL
from that failed expression; it never substitutes `[]` or `0` for the error.

| Observed state | Native result | Meaning |
| --- | --- | --- |
| School relation unselected | `TeaQLNotLoadedError` | Membership has not been read |
| Relation selected before School creation | size `0` | This bounded selection found no children |
| Relation selected after creation | size `1` | This selection contains the saved School |
| School website unselected | `TeaQLNotLoadedError` | No website projection was read |
| Website explicitly selected with SQL NULL | `None` | The optional value is known to be absent |

`E.school(partial).website().or_if_null('fallback')` also raises for an
unselected website. On a complete loaded School whose website is SQL NULL,
`or_if_null` returns the fallback. A null-only fallback does not authorize a
hidden query or hide a missing projection.

## Decide whether a value may be absent — TF-012

The create phase uses `entity.update_website(None)` and saves with a nonblank
business audit reason. The optional model becomes a nullable physical website
column and a loaded native `None`. Required name remains `NOT NULL`.

The `empty-string` phase loads the complete current School, then performs:

```python
entity.update_website(website)
await entity.audit_as('Record the deliberate optional website value without changing identity').save(context)
```

That phase passes `''`; `clear` passes `None`. Each save produces one actual
version-guarded UPDATE and one committed audit. Independent SQLite sees:

| Phase | Stored website | Version |
| --- | --- | --- |
| create | SQL NULL | 1 |
| empty-string | `''` | 2 |
| clear and fresh-process restart | SQL NULL | 3 |

The `required` process tries `entity.update_name(None)`. The generated
`required` rule rejects it at canonical `name` / client path `/name`, before
mutation SQL or committed audit. All values and row counts in all three tables remain unchanged
from the preceding stored snapshot. Required and nonempty are different rules;
this control says nothing about a blank-name policy.

## Choose precise carriers — TF-013

The application constructs `Decimal('12345.6700001')` from text, never a binary
floating-point intermediate. It saves and reads that exact budget while website
edits and required-name rejection occur. This executed profile observes:

| Meaning | Native E result | Independent SQLite |
| --- | --- | --- |
| Annual budget | `Decimal('12345.6700001')` | exact text `12345.6700001`, `TEAQL_DECIMAL_TEXT` |
| School establishment | `date(1995, 9, 1)` | ISO calendar text `1995-09-01` |
| Creation instant | UTC `datetime`, millisecond precision | integer Unix milliseconds |

The verifier reconstructs the native UTC instant from SQLite milliseconds and
compares it exactly, without a floating-point timestamp conversion. Creation
time stays unchanged across both edits; update time is checked independently.
A calendar establishment date has no time zone. A creation instant does.

The exact tested value and host do not establish arbitrary Decimal precision,
other providers' physical mappings, general time-zone parsing or other runtime
carriers. Those paths need their own examples and receipts.

## Keep technical identity separate — TF-015

`new_entity(context)` reserves a positive technical identity before save. The
create phase reads that actual generated ID, saves and verifies that the stored
row retains it. The fresh database allocates ID `1`; the application supplies
the separate label `CAMPUS-0042`. Both survive website edits and a new process.

Do not parse the campus label to reconstruct a numeric ID, assign the label to
the ID field or use either as proof of authorization. The fixture's bounded
business-label query requires exactly one result, but this example does not
implement a uniqueness constraint, external reference validation, a custom
allocator or allocator exhaustion/concurrency tests. The portable ID-range
policy is a separate enforcement scope; one successful normal allocation does
not certify every accepted input or wire boundary.

## Read the evidence and limits

The [current receipt](verification-2026-12-09.value-states.json) and
[literal tutorial execution](reader-value-states-2026-12-09.json) describe the same
final run, without counting it twice.
They retain exact model/application hashes, public runtime origin, current
Assist commands, generated-file integrity, seven native phases, full independent
stored snapshots and the damaged-website oracle rejection. The corrupted
fixture stays separate from the actual application database.

Generated-default mutation-policy warnings remain in the diagnostics. This
learning profile does not approve a production policy. Historical School and
seven-runtime receipts retain their original dates and source identities;
C++ and the other runtime/provider combinations do not inherit this run.
