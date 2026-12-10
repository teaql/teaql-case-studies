# Design an incremental Order summary

**Design discussion and executable arithmetic worksheet. This does not implement
or qualify a TeaQL incremental aggregation runtime.** The existing Order task
has a separately verified application that recomputes an edited Order's total.
Here, use its synthetic fixture to reason about a future materialized summary
without treating a design proposal as a released feature.

Suppose a report shows totals by OrderStatus. Three fixture Orders each contain
two lines worth 3,850 USD cents. The Draft summary starts at 11,550. Changing the
first Notebook quantity from two to three makes that Order worth 5,100. An
incremental contribution would add 1,250 to its existing cell, producing 12,800.
A replay must not add that contribution twice.

## Run the design worksheet

Use Python 3.10 or newer and start at the Case Studies repository root. This
worksheet uses only the standard library and original committed model/fixture.
It starts no TeaQL runtime, provider, worker, database or network service.
Choose a new report directory to preserve previous observations:

```bash
set -euo pipefail
CASE_ROOT="$(pwd)/003-order-processing"
CASE_RUN="${CASE_RUN:-$(pwd)/.case-runs/003-incremental-design/run-001}"
mkdir -p "$CASE_RUN"
python3 "$CASE_ROOT/incremental_aggregate_design.py" --report "$CASE_RUN/normal.json"
python3 -O "$CASE_ROOT/incremental_aggregate_design.py" --report "$CASE_RUN/optimized.json"
```

Compare both executions and inspect the actual worksheet values:

```bash
python3 - "$CASE_RUN/normal.json" "$CASE_RUN/optimized.json" <<'PY'
import json, sys
normal, optimized = [json.load(open(path)) for path in sys.argv[1:]]
if normal != optimized:
    raise RuntimeError('Normal and optimized design worksheets differ')
for key in ('status', 'qualification', 'teaql_runtime_feature_verified',
            'initial_total_minor', 'updated_order_minor', 'updated_total_minor',
            'final_cells_by_model_object_id'):
    print(f'{key}={normal[key]}')
PY
```

Both modes use explicit checks, so `python -O` does not disable the worksheet's
acceptance conditions. The output explicitly says `PASS_WORKSHEET_ONLY`,
`DESIGN_ONLY` and `teaql_runtime_feature_verified=False`.

## Follow a contribution through a correction

[incremental_aggregate_design.py](incremental_aggregate_design.py) first checks
all six original line values and derives the original 11,550 total. It changes
a copy of the first Notebook quantity, recomputes that copied Order's line total
and produces a 5,100 replacement contribution. The fixture file stays unchanged.

The worksheet keys a materialization by definition version, stable source object
key and target object cell. Its `fixture-order-*` source keys are explicitly
synthetic worksheet identities, not claimed native TeaQL database IDs or Order
display numbers. Status object IDs come from the actual model: Draft is 1001,
Confirmed is 1002. Changing a display label must not change the cell identity.

For the corrected Order, subtract the old 3,850 contribution and add 5,100.
The resulting Draft cell is 12,800. Replaying the same change, including through
two named transport routes, leaves it unchanged. Those routes invoke an
in-memory function; they are not an implemented broadcast or delivery protocol.

Next move that contribution from Draft to Confirmed. Draft becomes 7,700 and
Confirmed becomes 5,100. Renaming the copied Confirmed label keeps object 1002
and its cell value unchanged. A new isolated definition recomputes the same
cells from the current source state.

## Decide what correctness requires

The twelve worksheet scenarios include four actual rejected inputs: a version
gap, the same change identity with different content, an incorrect before value
and floating-point money. Every rejection preserves the complete in-memory
state. Every accepted incremental result is compared with full recomputation.
This extra recomputation is an oracle, not a performance benchmark or a scalable
implementation.

A production design still needs committed change ingestion, declared relation
routing, durable Inbox and cell updates in one transaction, replay and gap
recovery, snapshot watermark plus tail, versioned definitions/calendars and
independent persistent reconciliation before promotion. A worker also needs its
own checkpoint, lag and failure handling. The worksheet implements none of these
persistent or distributed components and proves no runtime/provider parity.

The committed design questionnaire in TeaQL Conformance is the planning
[authority](https://github.com/teaql/teaql-conformance/blob/352c9b4e916492457a2e5c2c3d21fcb9fafce359/inference/aggregation/contracts/incremental-semantic-aggregation.md)
(repository access required). This public case note supplies a readable example
without requiring access to that repository. The
[worksheet receipt](design-2026-12-10.incremental-aggregate.json) and
[literal reader](reader-incremental-design-2026-12-10.json) record only the
standard-library rehearsal above. The existing
[Order workflow](workflow.md) and its native receipt retain their separate scope.
