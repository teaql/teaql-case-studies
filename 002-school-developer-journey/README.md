# 002 — School developer journey

**Status: implementation in progress.** The first application-owned School
flow has passed local create/readback and negative-intent checks; the standalone
runner, final tutorial and public-main verification are still being completed.
See the [series delivery register](../video-series-deliverables.json).

## Problem and source

A developer needs a first small application they can continue modifying: create
one School, query it back and retain the data across a fresh process. This is a
synthetic learning scenario, not a report of a customer's deployment.

## Design

Start with a complete Platform/School Type/School model and generated domain
library, then keep business operations in editable application code. The same
case can support later modeling, querying, validation, regeneration, resource
ownership, diagnostic, observability and trust-boundary lessons.

TF-000 is the full quick start. TF-001–024, TF-041–088 and TF-096 are planned
feature views of this case. Native variants keep separate package/provider/host
identities; C++ retains its separate experimental SQLite qualification.

The [quick-start tutorial and follow-along outline](quick-start.md) are maintained
here, with the future application. This README owns the other case tutorial
sections until the implementation needs separate documents. TF-092 and TF-095
are design-only tutorial notes assigned here, with no runnable feature promised.

## Run

The first implementation uses Python + SQLite on Linux.
Implementation must include the complete model, editable application, synthetic
fixtures, pinned public dependencies and a standalone runner here. The viewer
must not need the website or conformance checkout. Run model evaluation before
generation, discover APIs with current Assist and preserve generated libraries.

## Verification results

The [development run](development-check-2026-12-09.json) retains the first actual
checks and the repaired test-diagnostic mismatch. It is not final standalone
case acceptance or a completed public-main delivery. Required first acceptance: generate/build,
startup/schema, audited School save, bounded query with comment/purpose,
new-process readback and independent SQLite state confirmation. Preserve exact
commands, source hashes, versions and failures. Each later feature needs its own
affected checks before a video claims that it works.

## Scope and limitations

The eight-minute TF-000 target is edited video duration, not cold install time.
No runtime, provider, host or telemetry exporter is newly verified by this brief.
Later language variants must retain their own evidence. The existing RSVP case
001 remains independently qualified; its receipt does not qualify this case.
