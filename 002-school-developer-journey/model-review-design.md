# Prepare a model review handoff

**Design discussion and executable review-packet worksheet. This does not
implement a TeaQL Workbench application or UI.** The engineering project name
remains **`teaql-harness-workbench`**. A descriptive model Review Workbench
artifact does not rename that project or certify a runtime feature.

Review an actual small model change: the original School model gains one
optional `school.website` field. Business reviewers need to understand the
change; developers need its exact inputs, evaluation and handoff responsibilities.
A chat transcript or successful model evaluation alone is not a deployable
business application.

## Run the review worksheet

Use Python 3.10 or newer from the Case Studies repository root. The worksheet
reads the two committed KSML models and the linked
[model-only evaluation](model-review-evaluation-2026-12-10.json). It starts no
TeaQL runtime, UI, database or network service. Choose a fresh report directory:

```bash
set -euo pipefail
CASE_ROOT="$(pwd)/002-school-developer-journey"
CASE_RUN="${CASE_RUN:-$(pwd)/.case-runs/002-model-review-design/run-001}"
mkdir -p "$CASE_RUN"
python3 "$CASE_ROOT/model_review_design.py" --report "$CASE_RUN/normal.json"
python3 -O "$CASE_ROOT/model_review_design.py" --report "$CASE_RUN/optimized.json"
```

Inspect the actual model diff and review result:

```bash
python3 - "$CASE_RUN/normal.json" "$CASE_RUN/optimized.json" <<'PY'
import json, sys
normal, optimized = [json.load(open(path)) for path in sys.argv[1:]]
if normal != optimized:
    raise RuntimeError('Normal and optimized review worksheets differ')
for key in ('status', 'qualification', 'teaql_runtime_feature_verified',
            'engineering_project_name', 'added_fields', 'result'):
    print(f'{key}={normal[key]}')
print('required_artifact_roles=' + str(len(normal['required_artifact_roles'])))
print('checks=' + str(len(normal['checks'])))
print('rejected_inputs=' + str(len(normal['rejected_inputs'])))
PY
```

Both modes execute 16 checks, including ten rejected review packets. Explicit
checks remain active under `-O`. The result is `READY_FOR_HUMAN_REVIEW_ONLY`,
with `DESIGN_ONLY` and `teaql_runtime_feature_verified=False`.

## Bind the review to the actual model

[model_review_design.py](model_review_design.py) compares [model.xml](model.xml)
with [model-growth.xml](model-growth.xml). They retain the original model UUID,
three objects, three relations and constant object IDs. The one added field is
`school.website`, whose actual representative literal is
`https://school.example.org?`; the trailing question mark declares it optional.
No generated domain-library source is opened to discover APIs.

The recorded model-only evaluation was actually run through the public
service after fresh caller capture/stamping. It has zero errors, warnings and
suggestions, and binds both the exact source candidate hash and submitted
model hash. Running this worksheet checks that retained evidence; it does not
silently submit a new model evaluation on each reader run. If candidate bytes
change, run a new evaluation with [evaluate_model_review.py](evaluate_model_review.py)
and the current Agent Kit before accepting a new packet. Keep prior receipts.

Two original failures remain linked: the
[old growth receipt lacked a direct candidate-input hash](development-model-review-receipt-binding-001.json),
and an [incorrect assumed KSML spelling](development-model-review-literal-002.json)
failed the exact additive-field check. Their original source snapshots remain.
The repair supplies fresh source-bound evaluation and checks the saved literal;
it does not alter the models, historical growth receipt or acceptance conditions.

## Assign the six handoff responsibilities

The worksheet lists six responsibilities from the pinned Harness material:

| Artifact responsibility | Review question |
| --- | --- |
| Model evaluation | Which exact model passed which diagnostics? |
| Model Review Workbench | Can business and engineering reviewers inspect objects, relations and rules? |
| Database design | What data structures and future changes require review? |
| Architecture | Which decisions and workspace responsibilities need handoff? |
| Model library | Which generated model version and APIs will the application consume? |
| Initial workspace | Which selected stack can developers build and continue? |

These are required artifact roles, not a claim that this worksheet generated six
usable products. The worksheet produces a model diff and review packet only.
The optional website still needs human business/privacy/lifecycle decisions;
existing growth examples used fresh databases and did not qualify migration of
an existing production database.

## Keep review and production approval separate

The packet binds the approved engineering name, original model UUID, exact
candidate bytes, actual evaluation, all six distinct responsibilities, a
synthetic reviewer and a nonempty reason. Its explicit decision is
`needs-human-review`; `production_ready` stays false. The reviewer label is
worksheet data, not an authenticated approval identity or signature.

Actual rejected packets cover a project rename, another model, changed candidate
hash, evaluation errors, a missing or duplicated artifact role, production
approval, a missing reviewer, blank reason and runtime/production promotion.
Each rejection preserves the original valid packet.

The [authority lock](model-review-authority.json) pins the six-artifact
[Harness explanation](https://github.com/teaql/teaql-conformance/blob/352c9b4e916492457a2e5c2c3d21fcb9fafce359/history/2026-10/20261002-exhibition-qa-training.md)
and the approved [project identity](https://github.com/teaql/teaql-conformance/blob/352c9b4e916492457a2e5c2c3d21fcb9fafce359/model-aware-services/teaql-harness-workbench/contracts/project-identity.md)
(repository access required). A review UI, trusted reviewer identity, persisted
collaboration, usable generated artifacts and business/integration/production
qualification remain separate work. The
[worksheet receipt](design-2026-12-10.model-review.json) and
[literal reader](reader-model-review-design-2026-12-10.json) qualify this rehearsal
only. No Java, Rust, TypeScript, Go, Python, .NET, Swift or C++ Workbench runtime
feature is verified by it.
