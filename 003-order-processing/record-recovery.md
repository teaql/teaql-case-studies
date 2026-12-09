# Recover the original Order record

An Order was soft-deleted, but the business needs it back with a recovery note.
Load the retained record and save recovery intent. Do not create a replacement
Order with a new identity. This tutorial is the working companion for TF-037.

It uses the independent [minimal record model](model-record-recovery.xml),
public Rust **8.3.0** packages, Rust **1.97.1**, Linux and SQLite. That model
contains CommercePlatform and CustomerOrder; it does not model status constants
or an item graph. The original [complete Order model](model.xml) remains
unchanged and has its own separate Python/source-generator qualifications.
See [the version and failure evidence](rust-recovery-status.md) for that boundary.

## Run the complete example

You need Git, Python 3.10+ and Rust/Cargo with access to the public generation
service and crates.io. The recorded client is cargo-teaql 2.0.14; install it if
missing with `cargo install cargo-teaql --version 2.0.14 --locked`. To reproduce
the compiler version, install `rustup toolchain install 1.97.1 --profile minimal`.

```sh
git clone https://github.com/teaql/teaql-case-studies.git
cd teaql-case-studies/003-order-processing
python3 verify_record_recovery.py --report .case-runs/record-recovery-first.json
```

Use `RUSTUP_TOOLCHAIN=1.97.1` as a command environment prefix if your default
compiler differs. Choose a fresh report name for every run. Agents set
`TEAQL_SKILL_DIR` to the current Agent Kit `skills/build-teaql-app` directory;
the runner stamps a working model immediately before evaluation, generation
and each progressive Assist request. Without that helper, unavailable caller
identity is declared `unknown`. The independent model UUID stays the same.

The runner evaluates the model, generates the library and console workspace,
reads their instructions, installs the committed Cargo lock, checks all six
runtime packages resolve to public 8.3.0 registry artifacts, then builds and
executes five native processes. It does not require the private generator
checkout or any local runtime override. All generated SDK bytes stay unchanged.

Temporary model/library/workspace files are exit-cleaned; the sibling evidence
directory keeps SQLite and complete command captures. The default compatible
build directory is `.case-runs/rust-target-8.3.0-debug0`; pass `--target-dir` for
another **owned** directory. The runner overrides an inherited Cargo target,
refuses an unmarked nonempty directory, uses two build workers, disables debug
information/incremental output, and removes its own application/SDK binaries
after consuming them. The marked runtime dependency cache remains for reuse.
It never cleans the shared host target or registry cache.

## Separate setup from the recovery operation

[record_recovery.rs](record_recovery.rs) starts with trusted application setup:
`service_runtime(ServiceRuntimeConfig { database_url })` installs the generated
module and SQLite provider. An application-owned safe-event observer is attached,
then `context.ensure_schema().await?` explicitly initializes readiness.

The observer distinguishes Created, Updated, Deleted and Recovered mutation
events from schema-verification events. A repeated readiness check may emit
`SchemaVerified`; it must not execute mutation SQL or emit another committed
mutation audit. This distinction matters when interpreting startup diagnostics.

Business code receives this context. Queries supply nonempty comment/purpose;
writes supply an audit reason. The synthetic fixture creates one zero-total
Order, reserves its identity before saving, and records number
`ORD-RECOVERY-1001` with note `Retain this original Order`.

## Load the tombstone and record recovery intent

The delete phase loads the complete live Order, calls `mark_for_deletion()` and
performs an audited save. Normal queries hide it; a deleted-population query
finds the same ID with version -2. No replacement row is created.

The recovery helper uses the public Write Assist recipe, with the original
loaded identity and negative version:

```rust
let Some(mut entity) = Q::customer_orders()
    .with_id_is(id).deleted_rows_only().limit(1)
    .comment("Load the complete tombstone for recovery")
    .purpose("Use its loaded negative version and the audited mutation ledger")
    .execute_for_one(context).await?
else { return Ok(None); };

entity.mark_to_recover();
entity.update_order_note(Some(RECOVERED.to_owned()));
```

`RECOVERED` is `Recovered original Order` in this example. Keep the target
complete; do not use a reduced projection for mutation, synthesize its version
from client input, or set a dummy field merely to trigger a write.

Marking alone records intent. The separate mark-only process performs no save,
mutation SQL or committed audit, and independent SQLite remains identical to
the deleted snapshot.

## Save recovery and the correction together

The helper saves that marked entity once with a meaningful business reason:

```rust
Ok(Some(entity
    .audit_as("Recover the original synthetic Order and annotate the recovery")
    .save(context).await?))
```

The captured parameterized SQL is:

```sql
UPDATE customer_order_data SET version = ?, order_note = ?, update_time = ?
WHERE id = ? AND version = ?
```

It affects one row and emits one Recovered mutation audit. ID 1 remains ID 1;
the stored version advances from -2 to 3 once, and the note changes in the same
operation. Those are observed values for this fixture, not values to assign
manually. The business number, buyer reference, currency, total and creation
time remain unchanged. Normal queries now find the live record; the deleted
population no longer contains it.

## Reject stale recovery and read from a new process

The example retains an independently loaded old tombstone. After the first
recovery, saving recovery from that stale copy produces an optimistic conflict
and a real version-guarded UPDATE affecting **0 rows**. There is no committed
mutation audit from that failed attempt. An unrelated exception cannot satisfy
this test. A live row and a missing identity return no recovery target.

The final new process reads the same ID, business number, corrected note and
version 3. The [native receipt](verification-2026-12-09.record-recovery.json)
retains the actual captures; its sequence is:

| Native phase | Stored version | Identity/result |
| --- | --- | --- |
| Create fixture | 1 | Original Order |
| Audited soft deletion | -2 | Same retained Order |
| Mark recovery, do not save | -2 | Storage unchanged |
| Recover with correction | 3 | Same ID and number, corrected note |
| Restart readback | 3 | Same committed result |

Independent SQLite comparison checks every column in both tables after each
phase, exact row counts and identity, the unchanged trusted root, preserved
creation time and all unmodified business values. It also rejects accidental
status/item tables in this minimal profile. This verifies one record's recovery;
it does not qualify recovery of a composed item graph, inheritance, other
providers, another runtime, or the full Order model's public Rust generation.
Generated-default mutation-policy warnings remain in the evidence; production
authorization and business eligibility for recovery need their own policy.
