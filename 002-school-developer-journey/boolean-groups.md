# Compose School filters with explicit parentheses

Find Schools that are inactive or have at least 800 places, then compare two
ways of applying a name condition. The same three predicates return different
populations when their parentheses change. This tutorial runs those reads on
the real generated School application; it does not filter an in-memory list.

The executed profile is published TeaQL Python **0.7.0**, Python **3.10.12**,
Linux and file SQLite. It uses [model-value-states.xml](model-value-states.xml)
and the synthetic [directory fixture](directory-fixture.json) on a fresh database.
The base generated checkers are installed; the separate application's optional
1000-place capacity rule is not installed here (Maple has 1200 places).

## Run the complete task

Use the [quick-start prerequisites](quick-start.md#get-the-complete-example)
and run from this case directory with a new report name:

```sh
python3 verify_boolean_groups.py --report .case-runs/python-boolean-first.json
```

For agent work, load the current TeaQL Agent Kit and set `TEAQL_SKILL_DIR`.
The runner stamps its working model before each model-aware CLI operation,
evaluates it with zero errors/warnings/suggestions, generates a public Python
console workspace, reads its instructions and requests entity/action then
used-field Assist. It installs the pinned public dependency and compiles the
editable application without changing the generated library.

One process seeds four Schools through audited native saves. Two subsequent
processes execute the grouped reads, the second under `python -O`. A fourth
process checks the same queries against a controlled tombstone copy. Full
commands, diagnostics, databases and independent snapshots remain beside the
report in `.evidence/`. The generated workspace and virtual environment are
disposable owned outputs and are removed after their processes exit. Existing
report paths are protected; rerun using a different name.

## Separate installed APIs from Assist delivery

The public generator used here is **20261203.115143 / f8e3f230**. Its query
Assist discloses the individual predicates but omits a Boolean grouping recipe;
the original [MISSING_ASSIST record](missing-assist-directory-2026-12-09.json)
remains unchanged. Absence from that response does not establish absence of
runtime support.

This case bundles [source-rendered query Assist](boolean-assist-school.md) from
an independently tested producer fix, with its
[exact source and published-wheel identities](boolean-assist-source.json).
The application copies that rendered recipe, then verifies it using the
unchanged public generated SDK and published runtime. No private producer
checkout, runtime source override or deployment is needed to run this case.
The fix is a source candidate, **not a deployed public Assist change**.
API discovery did not inspect generated domain-library implementation.

## Build the three predicate branches

The application [school_boolean_groups.py](school_boolean_groups.py) receives
the trusted context assembled by [school_app.py](school_app.py). That one-time
setup installs the generated module and SQLite service. The owner explicitly
awaits schema readiness and closes the service/telemetry after the business
task. Business filter input supplies neither context nor a provider.

The three generated predicates are:

```python
def a(): return Q.schools_minimal().which_are_not_active()
def b(): return Q.schools_minimal().with_student_capacity_greater_than_or_equal_to(800)
def c(): return Q.schools_minimal().with_name_is('Maple School')
```

The fixture gives A = Hill (ID 2), B = Riverside and Maple (IDs 1, 3),
C = Maple (ID 3). Chaining generated predicates adds AND: an inactive
School with capacity at least 800 matches none of these rows.

## Form a group, then configure its outer read

The retained Assist defines `group_schools(left, right, operator)`. It combines
the two branch filter expressions with `Expr.new_and` or `Expr.new_or`, copies
the result and adds it with `and_filter` to a fresh `Q.schools_minimal()` request.
That outer AND preserves the fresh request's default live-row predicate.
An unrecognized operator raises `ValueError` before execution.

Both branches must be requests for School populated only with generated
predicates or other groups. Only their filters are copied. Branch selections,
pagination, ordering, Facets and intent do not become outer settings.
The actual read configures those settings on the returned group:

```python
request = group_schools(group_schools(a(), b(), 'or'), c(), 'and')
rows = await (request.select_name().order_by_id_ascending().limit(10).count()
    .comment('Read the bounded synthetic School population for (A OR B) AND C')
    .purpose('Compare explicitly grouped business filters without changing stored data')
    .execute_for_list(context))
```

The selected name and minimal identity/version are sufficient for the result.
Generated E reads selected IDs/names. `count()` reports the whole matching
population independently of the visible limit. The runtime receives exactly
one execution argument, the trusted context.

Use `group_schools(a(), group_schools(b(), c(), 'and'), 'or')` for the second
meaning. Its outer OR includes inactive Hill even though Hill is not Maple.
It does not mean that every returned School must match the name predicate.

## Check the observed populations

The native run captures these results, repeated in the new process:

| Expression | Actual IDs | Total |
| --- | --- | --- |
| `(A OR B) AND C` | 3 | 1 |
| `A OR (B AND C)` | 2, 3 | 2 |
| `A OR B` | 1, 2, 3 | 3 |
| Chained `A AND B` | none | 0 |

For each expression, captured parameterized SQLite SQL contains the nested
AND/OR conditions. The name projection is bounded with
`ORDER BY id ASC LIMIT 10`; the companion count uses the same filter.
No handwritten SQL is used to execute the application's business query.

After a group is built, the application adds an impossible name to its original
A branch. The previously built group still returns IDs 1, 2, 3, proving that
later branch edits did not mutate its copied expression. `xor` is rejected
before any SELECT is logged.

## Preserve the live-row boundary

The verifier copies the seeded database and changes only School 2's version
to -2 using independent SQLite fixture control. This deliberately creates a
tombstone for the query test; it is **not** verification of a TeaQL delete API.
The independently checked domain tables are Platform, School Type and School.

In this copy, `A OR B` returns IDs 1, 3, while `A OR (B AND C)` returns only 3.
Hill stays hidden even though its inactive field satisfies A. The root live-row
filter remains outside the OR. Do not append an OR directly to the whole query
filter or replace its default filter to express this business condition.

Independent SQL checks every row/column of all three domain tables before and
after each read. A deliberately corrupted capacity copy must fail that oracle.
All 22 original generated files retain their bytes, and disposable consumers
are removed. See the [native receipt](verification-2026-12-10.boolean-groups.json)
and [literal tutorial record](reader-boolean-groups-2026-12-10.json).

Boolean grouping is application query composition, not a permission boundary.
This run does not qualify request-policy enforcement, arbitrary dynamic filter
input, snapshots, TFP endpoints, other providers or other runtimes. The public
Assist delivery gap and source-candidate status remain explicit.
