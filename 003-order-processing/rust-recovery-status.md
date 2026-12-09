# Rust recovery profiles and retained failures

The [public tutorial](record-recovery.md) verifies recovery of one Order record,
using a separate two-entity model. It does not grant Rust qualification to the
original Python Order/item workflow or silently replace its model.

| Profile | Source and version | Observed outcome |
| --- | --- | --- |
| Original full Order model, public Rust generation | Generator `20261203.115143` / `f8e3f230`, six registry packages at 8.3.0 | Evaluation 0/0/0, then SDK compile FAIL: repeated progress=0 emits duplicate predicate methods |
| Original full model, source-generated SDK | Generator fix `23c667c29e0fda8c0c81a61b90408ea9af448889`, public runtime packages 8.3.0 | Root-record recovery PASS in five native processes; all 34 emitted SDK files unchanged; no runtime source override |
| Independent minimal record model, public generation | Same public service and public 8.3.0 packages | Evaluation 0/0/0; five native processes and independent two-table checks PASS; all 23 emitted SDK files unchanged |

The minimal model has its own UUID and records the full model as its parent in
[the provenance](record-recovery-model-source.json). It contains no status
constant or item graph, so it neither demonstrates their behavior nor discards
their assertions. The complete original model, its Draft/Cancelled progress=0
values and all three status records remain unchanged and separately tested.

The [original public-generator failure](development-rust-public-generator-2026-12-09.json)
and [source-candidate run](development-rust-source-2026-12-09.json) keep their
own source revisions and dates. The producer fix has a
[draft PR](https://github.com/teaql/teaql-code-gen/pull/358) in the source
repository; it has not been deployed. That private producer checkout is not a
prerequisite for the public minimal tutorial.

## Local evidence

The [current public record receipt](verification-2026-12-09.record-recovery.json)
uses the committed Cargo lock, exact public registry resolution, current
progressive Assist and a fresh generated consumer. Native phases create,
soft-delete, mark without saving, recover with a correction plus stale-copy
rejection, and read back in another process. Independent SQLite checks every
column in both tables, exact row counts/identity, version 1/-2/-2/3/3, preserved
business fields, and monotonic update time. Actual successful recovery SQL
affects one row; the stale tombstone's version guard affects zero.

Source repair validation retains the original RED regression (one expected
method, two emitted), then the same GREEN regression and scalar metadata test
(2/2, zero skips), the model suite (98/98), and the five-process full-model
root-record consumer. These are bounded source checks, not full cross-provider
or multi-language conformance.

Initial source consumers counted every `SafeAuditEvent` as a committed
modification. The public framework also emits `SchemaCreated`, `SchemaVerified`,
`FieldAdded` and `DataSeeded`. The retained failures show zero second-readiness
mutation SQL and four verification events, not duplicate data writes. The final
observer classifies Created/Updated/Deleted/Recovered as mutations, preserves
all event kinds, and requires no repeated mutation audit, no write SQL, and
only verification events from repeated readiness. No runtime defect was claimed
for that instrumentation mistake.

A first draft that omitted only the UI progress field retained one optional
UI suggestion; it was not generated or qualified. The final independent
record-only task model passes the original strict zero-diagnostic gate. All
failed drafts/captures remain in the production task evidence.

## Runtime scope

| Runtime | This recovery example |
| --- | --- |
| Java | Not executed here |
| Rust | Public 8.3.0 / Linux / SQLite, minimal record model verified; original full model public generator FAIL, source candidate verified separately |
| TypeScript | Not executed here |
| Go | Not executed here |
| Python | Original Order create/edit/deletion profiles are separate; recovery remains unqualified because the current public Assist recipe is missing |
| .NET | Not executed here |
| Swift | Not executed here |
| C++ | Separate release/profile path; no recovery qualification from this case |

Historical seven-runtime receipts keep their hashes/dates. None is extended by
this new Rust example. No website, generator service, runtime package or
external video platform was deployed or published by these runs.
