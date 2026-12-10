# 004 — Order change delivery

**Status: source-only end-to-end development passed; case packaging in progress.**
The complete Order model, synthetic fixtures, actual Java publishers and
authenticated receiver are present. The published Java 6.4.0 capture failure is
retained. A separate committed source candidate passes the local delivery,
rollback, process-crash/retry and snapshot/tail scenario; it is not a published
package compatibility pass. See the [source-only development receipt](development-java-delivery.json).
The first public native save failed; the [development findings](development-java-capture.md)
and [original failure record](development-java-capture.json) explain the release
and source-candidate boundaries without presenting a working tutorial.
See the [series delivery register](../video-series-deliverables.json).

## Problem and source

After an Order commits, a consumer needs its facts despite publisher restarts,
retries and initial synchronization. This is a synthetic delivery scenario.

## Design

TF-089–091 examine the difference between an in-memory callback and durable
capture, ordered dispatch/Inbox handling and snapshot plus tail recovery. The
case must identify the actual transaction boundary, durable state and receiver
application semantics before claiming reliability.

This README owns the tutorial text alongside the future producer/consumer
implementation and receipts. TF-093 adds a design-only governed projection
discussion without promising a runnable implementation.

## Run

**Portable preparation and a literal fresh-reader tutorial are still pending.**
The case is not complete and has not acquired final video-script qualification.
The retained public Java 6.4.0 attempt fails before durable capture. The successful
development consumer instead requires both exact source candidates identified
in its receipt. The current probe consumes a fresh generated-source archive,
passing source-build receipt, explicit workspace config and isolated dependency
store. It checks the actual current caller, clean source commits, artifact hashes
and generated-library immutability. Portable preparation for these inputs is
being packaged here before the final tutorial and reader replay. Rust is a
planning source, not an executed runtime in this receipt.

## Verification results

The [development receipt](development-java-delivery.json) identifies actual source
commits, 20 parent commands, separate receiver JVMs, original expected failure
codes and 2000 passing framework tests. Independent ordinary/optimized Python
SQL checks pass; 19 corruption scenarios retain 25 damaged databases and produce
38 expected rejections, including coherent corruption of all three databases
and payload tampering after repairing the outer digest. These are source-only
results. Earlier development failures are retained separately.

Final tutorial acceptance still requires reproducible preparation and reader
replay. Required evidence includes committed capture,
restart/retry, duplicate delivery, receiver state and recovery from a snapshot
boundary. Exercise a failed delivery and document its relation to the committed
business result. Report ordering/deduplication within the demonstrated scope;
do not claim universal exactly-once processing.

## Scope and limitations

The verified development profile is Linux Java/SQLite with signed local spool
IPC between separate JVMs. No published-release pass, other provider/runtime,
HTTP/TFP endpoint, broker or cloud transport is established here.
Protected field reveal, governed export, incremental aggregation and Workbench
review videos remain design discussions; they are not executable deliverables
of this planned case. The engineering name stays `teaql-harness-workbench`.
