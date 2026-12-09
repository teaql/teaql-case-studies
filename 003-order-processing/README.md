# 003 — Order processing

**Status: planned.** This directory reserves the source home for the video
companion project; it contains no application implementation or passing run.
See the [series delivery register](../video-series-deliverables.json).

## Problem and source

An application must show an Order and its lines, change a quantity or total,
reject stale edits and preserve atomicity. This is a synthetic business scenario.

## Design

Keep the full Order model, application-owned actions, fixtures and independent
expected state together. Reuse one implementation for graph/aggregate and
transaction lessons rather than making a disconnected project per short video.
TF-025–040 are the initial episode assignments.

This README owns the corresponding tutorial text alongside the future model,
application, fixtures, runner and receipts. TF-094 is an additional design-only
incremental-aggregation discussion; it does not promise an implemented feature.

## Run

**Not runnable yet.** Select the concrete published runtime/provider and retain
its generator, manifest and toolchain identities when implementing. Add model,
editable application source, fixture inputs, pinned dependencies and a standalone
runner here. Discover exact generated APIs with Assist rather than translations
from another runtime. The website repository must not be a build dependency.

## Verification results

**Planned; no execution receipt.** Require complete graph reads, selected fields,
bounded pages, useful summaries, audited edits and readback, stale-edit conflict
and rollback/atomicity checks. Include independent stored-state checks and keep
failures. Existing historical School/Order reports are dated inputs, not this
case's new qualification.

## Scope and limitations

No runtime/provider is currently qualified for this new case. Transaction owners,
load-state rules and aggregate lineage must follow the actual selected runtime.
A case directory or available package is not an executed business demonstration.
