# 004 — Order change delivery

**Status: verified Java/SQLite source preview; published Java 6.4.0 capture remains blocked.**
The complete Order model, synthetic fixtures, actual Java publishers and
authenticated receiver are present. The published Java 6.4.0 capture failure is
retained. A separate committed source candidate passes the local delivery,
rollback, process-crash/retry and snapshot/tail scenario; it is not a published
package compatibility pass. See the [source-only development receipt](development-java-delivery.json).
The first public native save failed; the [development findings](development-java-capture.md)
and [original failure record](development-java-capture.json) explain the release
and source-candidate boundaries. The [Java source-preview tutorial](java-source-preview.md)
now includes case-owned tool preparation, model discovery and the complete local run.
See the [series delivery register](../video-series-deliverables.json).

## Problem and source

After an Order commits, a consumer needs its facts despite publisher restarts,
retries and initial synchronization. This is a synthetic delivery scenario.

## Design

TF-089–091 examine the difference between an in-memory callback and durable
capture, ordered dispatch/Inbox handling and snapshot plus tail recovery. The
case must identify the actual transaction boundary, durable state and receiver
application semantics before claiming reliability.

This case owns the tutorial text alongside the actual producer/consumer
implementation and receipts. TF-093 adds a design-only governed projection
discussion without promising a runnable implementation.

## Run

Follow the [source-preview tutorial](java-source-preview.md) from its first Bash
block. It downloads checksum-locked Maven, fetches clean public source pins,
builds candidates in private stores, evaluates and generates a fresh model, obtains
progressive Assist, then executes the real publishers/receivers and SQL controls.
Do not substitute the published Java package: its retained capture attempt fails
before durable capture. Rust is a planning source, not an executed runtime here.
The [dated source-preview receipt](verification-2026-12-10.java-source-preview.json)
and [literal-reader binding](reader-java-source-preview-2026-12-10.json) record the
actual executed tutorial and its exact scope.

## Verification results

The [development receipt](development-java-delivery.json) identifies actual source
commits, 20 parent commands, separate receiver JVMs, original expected failure
codes and 2000 passing framework tests. Independent ordinary/optimized Python
SQL checks pass; 19 corruption scenarios retain 25 damaged databases and produce
38 expected rejections, including coherent corruption of all three databases
and payload tampering after repairing the outer digest. These are source-only
results. Earlier development failures are retained separately.

The case-owned portable entry points and final literal-reader replay pass the
same complete scenario. Both verification builds remain offline. This
case reports ordering/deduplication within the demonstrated scope, not universal
exactly-once external processing.
The first cold replay [failed at an unavailable offline build plugin](development-java-portable-cold-cache.json).
The tutorial now separates online dependency preparation from the unchanged
offline native gate; the failure is retained, not counted as business execution.

## Scope and limitations

The verified development profile is Linux Java/SQLite with signed local spool
IPC between separate JVMs. No published-release pass, other provider/runtime,
HTTP/TFP endpoint, broker or cloud transport is established here.
Protected field reveal, governed export, incremental aggregation and Workbench
review videos remain design discussions; they are not executable deliverables
of this source-preview case. The engineering name stays `teaql-harness-workbench`.


## Design worksheet: governed raw/masked projections

[Review a change-stream projection](change-projection-design.md) using 13
synthetic fixture object rows, explicit field handling, target-local toy mapping,
snapshot watermark1 and tail2. Nineteen actual checks include ten rejected
inputs; source facts remain unchanged, duplicate content is idempotent, failed
projection leaves its whole in-memory target unchanged and a second target can
progress independently. The [worksheet receipt](design-2026-12-10.change-projection.json)
and [literal reader](reader-change-projection-design-2026-12-10.json) are
DESIGN_ONLY. Predictable toy tokens are not cryptographic pseudonyms or
anonymization. No durable stream/Inbox/worker, export authorization, production
mapping, broker, artifact exporter or cloud support is implemented. The Java
native source-preview receipt keeps its separate scope and release boundary.
