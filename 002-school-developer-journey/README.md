# 002 — School developer journey

## Problem and source

A developer needs a first application they can continue modifying: create one
School, query it back and retain its values across a new process. This synthetic
learning scenario underpins TF-000 and later feature lessons; it is not a report
of a customer's deployment.

Start with the **[complete quick-start tutorial](quick-start.md)**. Its model,
application and checks are maintained here, not in a website/video source copy.

## Design

[model.xml](model.xml) defines Platform, School Type constants and School.
[school_app.py](school_app.py) separates trusted provider/module assembly from
Assist-discovered create/read business functions. It loads the seeded Platform,
creates Riverside School with an audit reason and performs a bounded projection.
The provider closes after each task. Generated library files remain unchanged.

[school-fixture.json](school-fixture.json) holds the synthetic inputs.
[test_school.py](test_school.py) exercises real generated APIs in fresh processes,
independent stored-state checks and rejected operations. The malformed constant
[model fixture](model-invalid-constant.xml) is an expected evaluator rejection;
[its report](evaluation-invalid-2026-12-09.md) identifies KSML-CONSTANT-008.

The case's later lessons are assigned in the [delivery register](../video-series-deliverables.json).
Only the first Python/SQLite task is currently executed. The other native,
telemetry, regeneration, authorization and design topics do not inherit this pass.

## Run

The recorded profile is Python **3.10.12**, TeaQL Python **0.7.0**, Linux x86_64,
file SQLite and cargo-teaql **2.0.14**. See the tutorial for one-time setup and an
editable workspace. Runtime and test dependencies are pinned in
[dependencies.txt](dependencies.txt) and [test-dependencies.txt](test-dependencies.txt).

```sh
python3 002-school-developer-journey/verify.py --report /path/to/new-school-run.json
```

Run from any directory; the verifier resolves its own model/application files.
It evaluates before generating `python-app-console`, reads its instructions,
requests progressive Assist, installs the published runtime, compiles, runs the
console and executes seven business tests. Set `TEAQL_SKILL_DIR` to the current
Agent Kit `skills/build-teaql-app` directory when an agent runs the task.

The temporary generated consumer/venv are removed on success and failure. The
report's sibling evidence directory retains commands, captures and the original
and deliberately corrupted SQLite files. Earlier report/evidence paths are never
overwritten. This runner does not depend on the website/conformance checkout.

## Verification results

The [2026-12-09 standalone run](verification-2026-12-09.json) passes **7/7**:

- Audited creation and a new process reading the identical School.
- Blank purpose, blank comment and blank audit reason rejected with RequestIntentError.
- Repeated readiness without duplicate seed writes or constants.
- Independent SQLite verification of relation IDs and every persisted business value.
- Corrupted capacity rejected by the application under `python -O`.

Evaluation is 0 errors, 0 warnings and 0 suggestions. All 22 original generated
files retain their bytes; no local runtime override is used. Temporary consumer
cleanup is confirmed. [The earlier development check](development-check-2026-12-09.json)
and [failed test-diagnostic assumption](development-negative-control-2026-12-09.log)
are preserved separately; the repair asserts the actual typed rejection.

## Scope and limitations

This is a first create/read task, not full runtime conformance. It has no HTTP
endpoint, production authorization policy or enabled telemetry exporter.
`MUTATION-POLICY-001` generated-default policy warnings remain in the evidence.
Other languages/providers/hosts require independent execution; historical
seven-runtime reports do not extend to C++.

TF-092 and TF-095 remain design-only tutorial notes, with no implemented feature
promised. Future model, fixture, code, tutorial and receipt changes stay together
under this stable case number. The video target is about eight edited minutes,
not cold installation time. Video production lives in the Conformance campaign.
