# Correct a School address, then regenerate the library

Continue the [first School task](quick-start.md) with a real existing-row edit.
Load the complete current entity, change the address and save with a business
reason. Then add an optional model field, generate a replacement library and run
the same application source again. The executed profile remains public TeaQL
Python 0.7.0 / Python 3.10.12 / Linux / SQLite.

## Run the complete verification

From this case directory, with the quick start's client/Python prerequisites:

```sh
python3 verify_growth.py --report .case-runs/growth-first-run.json
```

Agent runs first load the current Agent Kit and set `TEAQL_SKILL_DIR`, as in the
quick start. The runner stamps and evaluates each model before generation,
reads generated application instructions, requests current entity/action and
field Assist, installs pinned public dependencies, compiles and runs the task.
It uses two fresh consumers and databases. Each temporary library/venv is removed
after execution; independent SQLite files, copied evaluated models, commands and
complete runtime diagnostics remain beside the report. Choose a new report name
for a later run so earlier receipts cannot be overwritten.

## Edit a loaded record — TF-007

[school_edit.py](school_edit.py) imports the first task's trusted context setup
and `read_school`; it does not assemble a provider inside each business edit.
The complete load deliberately uses `Q.schools()`, rather than the minimal
projection used for the read-only view:

```python
school = await (Q.schools().with_id_is(identity).limit(2)
    .comment("Load the current School for its address correction")
    .purpose("Preserve the original version and complete fields for audited editing")
    .execute_for_one(context))
```

Keep the loaded identity/version and complete scalar state. Do not reconstruct
the object from an external ID/version DTO. If the current row is absent, this
application returns `False` and emits no committed audit. The filter does not
establish application authorization; the synthetic case does not install a
production row-access policy.

Prepare the one intended change, then persist it using that same context:

```python
school.update_address(address)
await school.audit_as(reason).save(context)
```

The application's actual reason is `Correct Riverside School's address after
staff review`. It is a business explanation, not a placeholder or an actor
identity. In the installed editable workspace from the quick start, copy
`school_edit.py` beside `school_app.py`, after creating the School once. Run:

```sh
cp ../../school_edit.py .
python school_edit.py --database school.sqlite --phase update
python -O school_edit.py --database school.sqlite --phase read
python school_edit.py --database school.sqlite --phase reject
python school_edit.py --database school.sqlite --phase missing
```

The read now returns `18 River Road, Springfield`, identity 1 and capacity 800.
Independent SQL observes version 2, rather than creating another School. Exactly
one committed audit is emitted by the successful edit. The blank-audit control
rejects with `REQUEST_COMMENT_REQUIRED` and leaves those values intact. The
not-found control also leaves the database intact. The receipt does not claim a
stale-version conflict test or a production audit archive from these checks.

## Add a field without hand-patching emitted code — TF-008

The runner's [retained second model](model-growth.xml) keeps the original model UUID, advances the model
version from 1.0.0 to 1.0.1 and adds this declaration to School:

```xml
website="https://school.example.org?"
```

The trailing question mark makes this concrete typical string optional. It is
not an automatically assigned business default. Evaluation remains zero errors,
warnings and suggestions. A generic `string()?` was an earlier attempted model
and produced `KSML-BUSINESS-002`; that diagnostic is retained separately.

Generate a new `python-app-console` from the evaluated changed model and install
it in a fresh environment. The runner then executes the identical
`school_app.py` and `school_edit.py`: create, update, optimized new-process read,
blank-audit rejection and not-found handling. Their source hashes remain exactly
the same across the two runs. Nine generated outputs change, including the School
entity/request and model metadata; they are generated changes, not hand edits.
The run compares original/final hashes without searching their implementation
for APIs.

The new database contains the `website` column with SQL NULL. The address is the
corrected value, the old fields retain their expected values and version is 2.
Each library's original 22 files remain byte-identical throughout its task.
Model version 1.0.1 does not upgrade runtime 0.7.0.

## Read the compatibility boundary

The [separate execution receipt](verification-2026-12-09.growth.json) contains two
positive profile runs, ten business process results, both zero-diagnostic model
evaluations, public runtime origins, independent SQL and cleanup confirmation.
The [earlier failures](development-growth-2026-12-09.json) are preserved rather
than relabeled as successful runs.

In particular, adding website as a **required** field caused the unchanged
create code to fail its required-field checker. That is a meaningful model/API
compatibility difference. The successful optional-field scenario does not show
that arbitrary new required fields, renames or removals preserve application
behavior.

Both positive runs use **fresh databases**. This lesson verifies regeneration
and application compatibility, not upgrading an existing database, migrating
stored values, production row authorization or another runtime/provider. Those
are separate tasks with separate evidence.
