# 003 — Order processing

## Problem and source

An application reads a complete Order and its lines, changes a quantity and total,
rejects a stale edit and preserves the independently committed winner. This is a
synthetic business scenario. Start with the [complete task tutorial](workflow.md).
Model, application, fixture, oracle, runner and receipt belong to this numbered
case; video production stays in Conformance.

The [source provenance](source-provenance.json) identifies the historical synthetic
inputs used as a template. This case has its own stable model UUID and a fresh
public-package run. Historical School/Order receipts were not moved or relabeled.

## Design

[model.xml](model.xml) defines Commerce Platform, complete Order Status constants,
Customer Order and Order Item. [fixture.json](fixture.json) contains three Orders
with two lines each and distinct note value/NULL/empty states. The owned
[application](order_app.py) uses current Assist-derived graph creation/queries and
one audited root save for a composed edit. Money is integer USD cents, with
application-owned validation and arithmetic.

The [read-only independent oracle](check_database.py) checks every fixture value,
relations, counts, versions, totals and timestamp carriers, including winners and
rollback. Rejected operations compare complete stored snapshots. Safe conflict
SQL evidence retains parameterized statements and affected counts, without raw
parameters. Generated domain-library files remain unchanged.

## Run

Prerequisites: Python with venv/pip, cargo-teaql 2.0.14, network for the public
generator/package index and the current Agent Kit for an agent-driven run.

```sh
python3 003-order-processing/verify.py --report /path/to/new-order-run.json
```

See the tutorial for one-time setup, an editable workspace, actual commands and
expected results. Every run uses a fresh temporary consumer/venv and retains its
DBs, model and complete diagnostics beside the report. Temporary build/dependency
outputs are removed on success/failure; earlier receipts cannot be overwritten.

## Verification results

The [2026-12-09 execution](verification-2026-12-09.json) uses **published TeaQL
Python 0.7.0 / Python 3.10.12 / Linux / file SQLite**. Model evaluation is 0/0/0;
all 24 original generated files remain byte-identical. Twelve real native
processes cover two setup operations, eight first-flow operations and two
additional conflict controls:

- Complete three-Order/six-item graph and loaded note value/NULL/empty/NotLoaded.
- Audited notebook edit, complete total recomputation and optimized new-process read.
- Five invalid quantities rejected through the actual business entry point.
- Stale Order's real zero-row version-guarded UPDATE, preserving the winner.
- Successful root UPDATE followed by zero-row stale child UPDATE, full rollback
  and zero committed audits from that failed graph.

Independent SQL validates all paths; three oracle runs also pass under `python -O`. A
deliberately corrupted item quantity is independently rejected under optimization;
the damaged copy and diagnostic are retained.
[Earlier timestamp-oracle](development-oracle-2026-12-09.json) and
[model-evaluation](development-model-2026-12-09.md) failures are retained.
A [fresh editable-workspace reader run](reader-walkthrough-2026-12-09.json) also
executes 20 tutorial commands, retains all 24 generated file hashes, reads total
5100 in a new process and passes independent optimized SQL. Temporary consumer cleanup is confirmed. Generated-default mutation policy
warnings remain; this is not production authorization approval.

## Scope and limitations

This first task does not qualify deletion/recovery, aggregates, Facets, retained-ID paging, deeper
relations, cross-save transactions, tenant policy, another runtime/provider or
network endpoints. Those episode assignments require their own affected runs.
TF-094 is a design-only incremental-aggregation discussion. A successful composed
graph save here does not prove every transaction or delivery mode. See the
[series delivery register](../video-series-deliverables.json).

## Audited soft deletion

[Delete a loaded Order by saving intent](deletion.md). The [separate native receipt](verification-2026-12-09.deletion.json) verifies live/tombstone visibility, mark-only and blank-audit controls, a stale live-copy zero-row UPDATE, new-process readback, all physical rows retained and 24 original generated files unchanged. Public Python 0.7.0 / Linux / SQLite only; recovery remains unverified because current public Assist lacks its recipe.

## List removal versus child deletion intent

[Compare the three operations](child-deletion.md): remove a child from memory and save, mark it without saving, then mark it and save the composed root. The [separate child receipt](verification-2026-12-09.child-deletion.json) runs six native processes, independent complete four-table comparisons after every business phase, fresh-process live/deleted reads, and 24 unchanged generated files. This is the full TF-036 list question; the root-deletion continuation above retains its separate narrower scope.

The [literal child tutorial rerun](reader-child-deletion-2026-12-09.json) separately repeats the comparison in another fresh published-package consumer.


## Recover a retained Order record with public Rust packages

[Run the record-recovery tutorial](record-recovery.md). The independent
[record-only model](model-record-recovery.xml) uses current public generation and
six pinned Rust 8.3.0 packages on Linux/SQLite. The [final native/reader receipt](verification-2026-12-09.record-recovery.json)
runs five real processes, same-ID recovery with a note correction, a real stale
tombstone zero-row version guard, exact two-table comparisons, and 23 unchanged
generated files. The [literal walkthrough](reader-record-recovery-2026-12-09.json)
identifies that same final execution; earlier locked/native runs remain separate.

This model has its own UUID and no status/item graph. It does not inherit or
extend the original full-model Python results. The full model's public Rust
predicate-generation failure and verified source-candidate repair remain
explicit in the [profile status](rust-recovery-status.md); no service or package
was deployed. This replaces TF-037's earlier planned status with this exact
public example, never with the rejected rollback video.


## Read graphs and analytic populations

[Read the graph and analytics tutorial](graph-queries.md) using the original
model and a fresh five-Order/seven-item fixture. Six tasks cover Platform →
Orders → items, explicit per-parent TopN, a measured application N+1 comparison,
related COUNT/SUM without child loading, canonical grouped raw rows and four
Facet controls. Nine native processes include new-process repeat and four
query-entry rejections under optimized Python.

The [primary receipt](verification-2026-12-10.graph-queries.json) and
[literal tutorial record](reader-graph-queries-2026-12-10.json) identify the same
final execution. All four domain tables remain unchanged after reads/rejections,
a deliberately corrupted quantity fails the independent oracle, 24 generated
files remain unchanged and the disposable consumer is removed. The related
empty SUM is `None`, a genuine zero remains zero, and an unselected alias is
not assumed to be a selected null.

The runtime and generated SDK are published artifacts (Python 0.7.0/Linux/
SQLite). Aggregate projection preparation uses a retained
[source-rendered Assist candidate](aggregate-assist-customer-order.md), locked
by [source identity](aggregate-assist-source.json); draft producer PR360 is
undeployed. The current public Assist gap stays explicit. The
[development failures](development-graph-queries-2026-12-10.json) retain the
original default-probe assumption and native-shape failures with their source
commits/SQL; no assertion was dropped. These tasks grant no retained-ID paging,
TFP, production authorization, other-provider or other-runtime qualification.

## Retained-ID page browsing — TF-032

[Jump between Order pages](retained-pages.md) using a bounded in-memory ID store,
trusted actor and explicit namespace/TTL/capacity. The original model, fresh graph
fixture and real mutations prove page jumps, expiry, separate actor/predicate
keys, empty results, changing row values, insertion, invalidation and restart.
The strict [public Python 0.7.0 receipt](verification-2026-12-10.retained-public.json)
**fails** its capacity-observation assertion even though returned rows/total are
correct. The separately pinned **unpublished runtime source candidate**
[passes all phases](verification-2026-12-10.retained-source.json), independent
four-table checks and a corruption control with 24 unchanged SDK files. The
[reader record](reader-retained-2026-12-10.json) reproduces the exact remote source
build and both dependency modes. Assist is an undeployed source-rendered recipe.
This does not qualify a row snapshot, distributed cache or authorization policy.

## Confirmed rollback, unknown outcome and failed completion — TF-039/040

[Identify the transaction outcome](transaction-outcomes.md) before deciding what
can be retried. A real explicit-transaction UPDATE rolls back after a deliberate
callback failure; the same object's note intent survives with its original
version and saves once on retry. Controlled before/after commit acknowledgement
loss yields native unknown outcomes with different independent storage, and
fences the original object even in a new context. A real failing App Audit
callback reports GraphCommittedError after data commits; retrying only the local
delivery emits no additional UPDATE. Volatile pending capture is not a durable
Outbox or a natural SQLite network-failure test.

The [published-package receipt](verification-2026-12-10.outcomes.json) passes nine
Linux/Python0.7.0/SQLite processes, four complete-domain oracles under optimization,
two corruption controls and 24 unchanged SDK files. The
[literal reader record](reader-outcomes-2026-12-10.json) and
[Assist source candidate](transaction-assist-source.json) keep native execution
separate from the undeployed guidance improvement. Existing rollback and
historical receipts retain their own narrower identities.

## Separate C++ protected-document profile

[Edit an Order through a protected document](cpp-documents.md): open a bounded
projection, edit quantity, remove a line explicitly and reconcile the exact
command after retry. TF-063/TF-077 belong to this Order case rather than School.
[The receipt](verification-2026-12-10.cpp-documents.json) and
[literal reader](reader-cpp-documents-2026-12-10.json) cover public C++0.2.0,
Linux/SQLite and the application-owned document SPI adapter, including actual
replay, current permission, expiry/rotation, strict JSON, transaction rollback
and two-process concurrency. They do not qualify optional document modules,
HTTP/browser authentication, cloud/KMS, encrypted business bodies or other
runtimes/providers. Private credentials and payloads remain outside the repository.


## Incremental aggregation design worksheet — TF-094

[Explore an incremental Order summary](incremental-aggregate-design.md) using
the original fixture and actual model status IDs. The standalone standard-library
worksheet checks replacement contributions, duplicate routes, version gaps,
group moves and isolated recomputation in normal and optimized Python. Its
receipt explicitly says DESIGN_ONLY and verifies no TeaQL runtime aggregation,
durable worker or performance feature. The working Order application above
keeps its separate recomputation behavior and native qualification.
