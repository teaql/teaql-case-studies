# Java committed Order capture: development findings

This is a development failure report, **not a working delivery tutorial or a
published-package compatibility receipt**. Case004 remains in progress.
The [compact record](development-java-capture.json) retains the original native
exit codes, executed application hashes, source/release distinction and receipt
identities. Private full diagnostics and SQLite databases remain with the local
production evidence.

The complete four-entity Order model was evaluated before generation. Its
independent UUID is `2692e970-3f8e-43de-be82-a86cc9d50d4a`; its parent is the
Case003 model. The original timestamp fields, status constants, three synthetic
Orders and six lines were retained. Current cargo-teaql2.0.14 generated the Java
console and supplied entity/action, selected-field and runtime/schema Assist.
The unmodified generated library and editable application compiled on Linux
with Java25.0.2 and Maven3.9.11 against public Java6.4.0 and SQLite3.53.2.1.

Public JAR bytes were compared with anonymous Nexus downloads. Runtime and
SQLite source JARs matched the committed
[Java v6.4.0 source](https://github.com/teaql/teaql-java/tree/d0c3e2fe055d1ea1f019f34485ea0154a07d6891).
That availability and successful compilation do not prove durable delivery.

The first audited Order graph save failed with exit1:

```text
Zone-free LocalDateTime has no committed instant mapping
```

Read-only inspection after failure found no Order, line or Outbox rows. Startup
root/status rows and ID-space state existed; this observation does not establish
that all database state, including ID allocation, was unchanged. Repeating the
run retained the same failure and proved all32 generated library files unchanged.
Explicitly supplying trusted `teaql.business.zone=ZoneOffset.UTC` also failed on
the public release. The timestamp fields were not removed to bypass the failure.

A separately built, unpublished runtime candidate uses that explicit UTC binding
for exact millisecond conversion in capture, target apply and snapshot handling.
Missing or unsupported bindings and sub-millisecond values still fail closed.
Its first full reactor run passed1992 tests with one existing fixture-dependent
skip. This is source development evidence, not a public6.4.0 pass.

The source run then persisted three Order graphs and three Outbox sets, but the
unchanged application gate rejected their entity names. Field names were the
KSML names; entity and reference types were Java names such as `CustomerOrder`
and `OrderItem`. The committed-mutation contract requires original KSML entity
and property names, so this run remains a failure. A new source generator
candidate supplies the exact parsed entity identity; runtime capture, receiver
and snapshot mapping must use that identity together. Neither candidate has
been published, and their native integration remains under verification.

Do not treat an in-memory callback, a populated Outbox, a source unit test or a
successful compile as completed delivery. The remaining case must run the actual
publisher and model-checked receiver, exercise failed/lost acknowledgements and
process restarts, inspect durable receiver state and prove snapshot plus tail
recovery before TF-089–091 acquire final working tutorials or video scripts.
