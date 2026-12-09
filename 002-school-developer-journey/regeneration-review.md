# Review a regenerated School library

Review the intended model change, regenerate in an isolated consumer, and rerun
the actual application before accepting the replacement. Also exercise the new
field: unchanged old code compiling is only part of the task.

This tutorial uses the original School model and its optional-website extension
with public TeaQL Python 0.7.0 on Linux/Python 3.10/SQLite. Both databases are fresh;
this is regeneration/API compatibility, not an existing-database migration.
Start with the [complete first application](quick-start.md) and
[existing-row address correction](growth.md).

## Run the complete review

Install Python 3.10 with venv support and cargo-teaql 2.0.14 as in the quick start.
Use the current [TeaQL Agent Kit](https://github.com/teaql/teaql-agent-kit).
From a workspace containing your cloned `teaql-case-studies`, install the kit
once if you do not already have it:

```sh
git clone https://github.com/teaql/teaql-agent-kit.git
export TEAQL_SKILL_DIR="$PWD/teaql-agent-kit/skills/build-teaql-app"
```

With an existing installation, set `TEAQL_SKILL_DIR` to that installation's
absolute skill directory instead. Run from the current agent shell so its
actual session context reaches the provenance helper. Then, from
`teaql-case-studies/002-school-developer-journey`, choose a fresh report name:

```sh
python3 verify_regeneration.py --report .case-runs/regeneration-first.json
```

The runner copies each complete committed model into its own temporary project,
captures current caller metadata, stamps before every model operation, evaluates,
generates an advertised application target, reads its instructions and requests
progressive Assist. It installs the pinned public runtime and matches all 92
runtime Python modules to the exact public wheel. It then compiles and runs the
business tasks and independent database oracles. Temporary consumers/venvs are
removed after their children exit; reports, evaluated/submitted model copies,
original/corrupted databases and complete diagnostics remain beside the report.
The committed model fixtures and original generated files are not modified.

## 1. Review the intended model change — TF-048

[model.xml](model.xml) is version 1.0.0. [model-growth.xml](model-growth.xml)
is version 1.0.1 and adds this concrete optional attribute on School:

```xml
website="https://school.example.org?"
```

The model UUID and parent UUID remain the same. Actor metadata is reviewed
separately from domain changes and refreshed on the working copies. The model
intent gate accepts exactly the version change and optional website declaration.
Three altered in-memory copies demonstrate rejection of a replaced UUID,
removed address and required-instead-of-optional website. These are local
intent controls, not fabricated Generation Service evaluator diagnostics.

The actual submitted models both evaluate with zero errors, warnings and
suggestions. Model version 1.0.1 does not upgrade runtime 0.7.0. The representative
website literal does not assign a business default: the initial new column
really contains SQL NULL.

## 2. Inspect changed output without discovering APIs from source

The runner fingerprints generated files before any application execution and
again afterward. Each library retains all 22 original file bytes during its
own task. Comparing the two generated inventories reports these nine changed
outputs in the recorded run:

```text
E.py
models/school.py
requests/school_request.py
generated_search_models.py
runtime_module.py
domain.zip
teaql-i18n.json
teaql/checker-model.json
teaql/model-provenance.json
```

These are file-byte comparisons, including the archive hash; the runner does
not inspect generated implementation text or unpack it to discover APIs.
A changed hash identifies an output to account for. It does not establish API
compatibility or justify hand-patching that output.

Use current Assist for the affected field. The runner first requests School
query/expression/write guidance, then `python-assist-query/school.website`.
The actual response supplies `select_website()`; expression and write Assist
supply `E.school(entity).website().eval()` and `entity.update_website(value)`.
Other predicates listed by Assist are guidance, not claims that this example
executed every displayed API.

## 3. Rerun the old business task unchanged

Both consumers use the identical [school_app.py](school_app.py) and
[school_edit.py](school_edit.py) bytes. Each runs create, audited address update,
new-process read, blank-audit rejection and explicit not-found handling.
The existing edit still uses the loaded complete entity:

```python
school.update_address(address)
await school.audit_as(reason).save(context)
```

After the edit, independent SQL finds School ID 1/version 2 at
`18 River Road, Springfield`, capacity 800, with the same classification and
Platform references. It checks every domain column, schema object and allocator
row after each phase; rejected/read-only phases preserve complete snapshots,
including timestamps. The two fresh profiles have equivalent established
business values, without pretending their separate wall clocks are identical.

## 4. Exercise the new field, then restart

[school_regeneration_probe.py](school_regeneration_probe.py) loads the complete
current School through bounded Q with nonblank comment and purpose. Its actual
E read observes the selected website as loaded `None`, not NotLoaded. Using the
[new synthetic fixture](regeneration-fixture.json), it performs:

```python
entity.update_website(website)
await entity.audit_as('Adopt the reviewed School website after additive model regeneration').save(context)
```

A separate bounded minimal query explicitly calls `select_website()`. The
observed value is `https://riverside.example.org`, identity 1/version 3. The real
mutation SQL assigns website under `WHERE id = ? AND version = ?`, affects one
row and delivers one committed audit. Independent SQL verifies that all other
business fields, seeds, schema and allocator state remain intact.

A fresh process repeats the selected website read and sees the same value and
version with no mutation or audit. Its complete stored snapshot is unchanged.
The original five-task application stays unchanged; the additional probe
verifies the newly adopted API.

## 5. Keep model identity and refresh the caller — TF-065

[regeneration_consumer.py](regeneration_consumer.py) uses the current kit's
`model_provenance.py capture` and `stamp --input <owned-model>` immediately
before every evaluate/generation/Assist call. Every stamp is checked against
fresh actual-host discovery. A detected actor change triggers evaluation again
before the next generation or Assist operation. The model UUID and parent UUID
must survive every operation. The recorded run uses a stable caller; the
mid-run actor-switch/re-evaluation path is implemented but is not exercised
by this receipt.

The recorded pair has 25 fresh capture/stamp pairs, all belonging to the actual
current Codex session and the same continuing model UUID. `agent`,
`agent_version`, `llm_provider`, `llm_model` and `skill_version` are recorded from
discovery, including explicit `unknown` when unavailable. Never copy a plausible
model name from an earlier XML root or another session. A new independent
project needs its own model UUID; continuing this School domain does not.

Detached/remote launchers must preserve actual current host context using the
kit's [provenance contract](https://github.com/teaql/teaql-agent-kit/blob/main/skills/build-teaql-app/references/runtime-provenance.md).
The [development record](development-regeneration-2026-12-10.json) retains a
first detached run that lost this handoff and correctly wrote unknown actor
fields. Its business checks passed; it is not the final current-host provenance
qualification. The repaired launcher forwards the real session environment;
it does not substitute values from the committed model.

Caller metadata is a declaration from the observed agent host, not signed
provider attestation, authentication, row authorization or application user
identity. Model identity also does not prove that a query or save executed;
the actual native results above supply that separate evidence.

## Evidence and limits

The [primary receipt](verification-2026-12-10.regeneration.json) retains exact
source/runtime/service/Assist/fingerprint identities and twelve actual business
processes. Seven independent optimized-Python oracle processes include four
corrupted-copy rejections, each retaining its original exit 1. The
[literal reader receipt](reader-regeneration-2026-12-10.json) identifies the
same final execution, not another counted run.

No source override, generated-file edit, HTTP host, existing-database migration,
changed/removed required-field compatibility, other-runtime/provider or exporter
qualification is claimed. The earlier [required-field failure](development-growth-2026-12-09.json)
keeps its own original date and outcome. No hosted Actions is required.
