# Build a bounded School directory

Read a small School directory through typed fields, accept only an explicit
input vocabulary and explain what a page and its total actually represent.
Then insert a School between two offset-page requests and observe why live
offset browsing does not promise a snapshot.

The application uses the same additive
[School value-state model](model-value-states.xml) on a **fresh database** with
public TeaQL Python 0.7.0, Python 3.10.12, Linux and SQLite. This task does not
migrate an existing database or qualify another runtime/provider.

## Run the complete task

Follow the [quick-start prerequisites](quick-start.md#get-the-complete-example).
From this case directory, choose a new report name:

```sh
python3 verify_directory.py --report .case-runs/directory-first.json
```

An agent loads the current TeaQL Agent Kit and sets `TEAQL_SKILL_DIR`. The
verifier stamps a working model before every model-aware operation, requires
zero evaluation diagnostics, generates a fresh console library, reads its
instructions, requests current entity/field/list-page Assist and installs the
public pinned runtime. It compiles [school_directory.py](school_directory.py)
and runs four real processes: `seed`, `inspect`, `insert`, `after`.

The verifier removes its owned generated consumer and virtual environment on
exit. Its sibling `.evidence/` directory retains the original and deliberately
damaged databases, full command diagnostics and structured results. Earlier
report paths are protected; choose another name for another execution.

One-time trusted setup comes from [school_app.py](school_app.py): generated
runtime module, file provider, audit sink and explicit schema readiness. The
directory functions receive that context; the input dictionary never supplies
context, policy or a provider. Each process awaits its work and closes its owned
resources before exiting.

This directory installs the base generated Checker registry. The custom
1000-capacity rule in [the rule-registration exercise](rules.md) belongs to that
separate application profile. Installing it here would reject Maple at 1200;
combine policies and fixtures only as an explicitly reverified business change.

The [fixture](directory-fixture.json) first creates these Schools through actual
audited saves, rather than direct SQL inserts:

| ID in this fresh run | School | Active | Capacity |
| --- | --- | --- | --- |
| 1 | Riverside | true | 800 |
| 2 | Hill | false | 400 |
| 3 | Maple | true | 1200 |
| 4 | Pine | true | 400 |

Elm, capacity 100, is created in a later process between page requests.
Allocation is observed in this fresh run; these are not portable ID constants.

## Filter through a discovered field — TF-018

The actual capacity predicate is
`with_student_capacity_greater_than_or_equal_to(800)`, obtained from
`python-assist-query/school.student_capacity`. It returns Riverside and Maple,
with IDs 1 and 3. No application SQL string is assembled for that read.

Boolean spelling is also model-aware. Current field Assist provides
`which_are_active()` for this non-human entity. Do not invent a method by
translating an example from another language or pluralizing a label.

The captured capacity read is parameterized:

```sql
SELECT id, version, name, student_capacity FROM school_data
WHERE ((version >= ?) AND (student_capacity >= ?))
ORDER BY student_capacity ASC, id ASC LIMIT 10
```

This is retained native execution evidence. Applications still use the typed
Q request; raw SQL is only shown here to explain the observed boundary.

## Accept a small input vocabulary — TF-020

The application-owned `allowed_request` accepts only `active` and
`minimum_capacity`. It checks exact Python types and a bounded integer range,
then maps them into specific typed calls:

```python
if 'active' in payload:
    request=request.which_are_active() if payload['active'] else request.which_are_not_active()
if 'minimum_capacity' in payload:
    request=request.with_student_capacity_greater_than_or_equal_to(payload['minimum_capacity'])
```

The complete validator is in the application, before these calls. Unknown keys,
string `"true"`, boolean capacity, negative capacity and capacity above 100000
raise `ValueError` before SQL. Inputs trying to introduce `merchant_id`,
`context` or raw sort syntax also reject. Nothing uses reflection to turn an
input field into an arbitrary generated method.

The verified payload `{'active': True, 'minimum_capacity': 400}` returns Pine and
Riverside on its two-row page with total 3. Trusted comment, purpose and context
are applied by application code after validation. This is an application mapper,
not a TFP endpoint, generic runtime JSON query adapter or authorization policy.

## Select the response you need — TF-021

The focused School view uses `Q.schools_minimal().select_name()`, an ID filter
and limit 1. Identity/version are native minimal metadata; the requested business
field is name. `E.school(projected).name().eval()` reads that loaded value.

Trying `E.school(projected).address().eval()` raises the actual
`TeaQLNotLoadedError`, identifying canonical `address` and client path
`/address`. It issues no additional SQL. Projection does not turn the omitted
address into NULL or silently fetch another record. See the
[value-state lesson](value-states.md) for selected NULL and empty-collection
controls on this same model.

## Sort and bound before execution — TF-022

`page_request` validates offset and limit, then builds the observed order:

```python
return (Q.schools_minimal().select_name().select_student_capacity()
    .order_by_student_capacity_ascending().order_by_id_ascending()
    .offset(offset).limit(limit))
```

Both 400-capacity Schools appear in ID order: Hill 2, then Pine 4. The ID
provides the unique tie-breaker. The application rejects negative offsets,
zero/oversized limits and boolean offsets before execution. It does not provide
a raw sort field or a client-controlled hard-limit override.

The selected page size is 2. The wrapper's accepted `1..10000` bound follows
current list-page Assist; this run exercises its listed rejection controls and
small pages, not stress behavior at every materialization boundary.

## Count the filtered population — TF-023

The active request adds `which_are_active().count()` before comment, purpose
and `execute_for_list(context)`. Its two returned rows are Pine and Riverside,
but `page.total_count` is 3: Maple also belongs to the active population.

The actual native count and visible rows share the active predicate:

```sql
SELECT COUNT(id) AS count FROM school_data
WHERE ((version >= ?) AND (active = ?))
```

```sql
SELECT id, version, name, student_capacity FROM school_data
WHERE ((version >= ?) AND (active = ?))
ORDER BY student_capacity ASC, id ASC LIMIT 2
```

Counting is explicitly requested. Count excludes this visible limit and order;
page length is not total membership. This single run does not establish an
atomic count/row snapshot under concurrent changes.

## Observe a live offset boundary — TF-024

The first unfiltered offset page, ordered by capacity then ID, returns
`[2, 4]`. A separate process creates Elm with capacity 100 and ID 5. The next
request uses offset 2 and returns `[4, 1]`, with current total 5. Pine 4 appears
in both pages because the new leading row moved the offsets.

Stable ordering makes each request predictable for its current population.
It does not freeze membership between requests. The example observes a real
insert between separate processes; it does not claim a concurrent snapshot,
retained-ID page set, cursor expiry or continuous-page optimization.

## Inspect the independent result

The runner checks all columns and row counts in Platform, School Type and
School after every phase. Directory reads and rejected inputs leave all stored
values unchanged; insertion preserves the four existing Schools and adds only
Elm. A deliberately corrupted capacity in a separate database must fail the
independent oracle. The final `after` process runs under `python -O`.

The [primary receipt](verification-2026-12-09.directory.json) and
[literal tutorial record](reader-directory-2026-12-09.json) describe the same final
execution without counting it twice. Each run retains `SCHOOL_DIRECTORY_RESULT` records, exact source/model hashes,
public dependency origin, parameterized SQL evidence and generated-file
integrity. Generated-default mutation-policy warnings remain in diagnostics.
The fixture is synthetic, and this exercise approves no production policy.

TF-019 grouped AND/OR composition is a separate task. Current entity/field
Assist discloses these individual predicates but lacks its grouping recipe;
that [exact `MISSING_ASSIST`](missing-assist-directory-2026-12-09.json) is retained. This guide does not guess a grouping API,
search generated implementation or promote chained filters into a grouped-OR
qualification. Other languages, hosts and providers require independent runs.
