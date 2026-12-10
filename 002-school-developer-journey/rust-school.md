# Build and run the complete School task in Rust

Create two complete Schools, read their loaded values, correct the first address
with an audit reason and read the result in a new process. The caller keeps the
runtime context alive through every awaited query/save; after that scope ends,
the test observes that its actual SQLite file handles close.

This is the original School model with Platform, constant SchoolType, every
business field and managed timestamps. The exact profile is published Rust
8.3.1, rustc/Cargo 1.97.1, Linux x86-64 and the file SQLite provider. The separate
Rust 8.3.0 Order-record recovery case retains its own model and dated receipt.
This example's explicit Platform predicate and local operator resource do not
establish authentication or a production tenant policy.

## Prepare one owned environment

Install rustc/Cargo 1.97.1 and `cargo-teaql` 2.0.14 following the
[Agent Kit](https://github.com/teaql/teaql-agent-kit). Start in the Case Studies
repository root. Use the same shell for all Bash blocks and a new owned area for
the first run. Allow at least 5 GiB free plus registry downloads:

```bash
set -euo pipefail
CASE_ROOT="$(pwd)/002-school-developer-journey"
CASE_AREA="${CASE_AREA:-$(pwd)/.case-runs/002-rust-school}"
CASE_RUN="${CASE_RUN:-$CASE_AREA/run-001}"
CASE_TARGET="$CASE_AREA/target-rust8.3.1-debug0"
CASE_SKILL="$CASE_AREA/agent-kit/skills/build-teaql-app"
export CARGO_HOME="$CASE_AREA/cargo-public"
mkdir -p "$CASE_AREA" "$CARGO_HOME"
test -f "$CASE_ROOT/model.xml"
df -h "$CASE_AREA" /tmp
rustc --version
cargo --version
cargo-teaql --version
```

Keep the public registry store and compatible target stable between replays;
the runner rejects a nonempty target without its exact ownership/profile marker.
It sets two compiler jobs, no incremental compilation and no dev debug info.
It cleans only this consumer and generated domain package from its owned target,
then removes the disposable workspace after its children have exited. It leaves
runtime dependency outputs, original/damaged databases, source identities,
fixtures and diagnostics available. It never cleans a shared target or cache.

Fetch the exact committed Kit used by this receipt:

```bash
git clone --no-checkout https://github.com/teaql/teaql-agent-kit.git "$CASE_AREA/agent-kit"
git -C "$CASE_AREA/agent-kit" checkout --detach 77093b5fb9113ef869a129ffc6e67c4765000864
```

[rust-release-lock.json](rust-release-lock.json) records the real release tag,
source and six public crate checksums. Both the original console and the business
consumer have committed Cargo locks. This matters because the public generator's
`8.3.0` semver requirement can resolve a newer patch: the first strict 8.3.0
selection rejected its actual 8.3.1 resolution. This task deliberately selects
and verifies 8.3.1; it does not relabel the original failed attempt.

## Evaluate, generate and discover

```bash
python3 "$CASE_ROOT/discover_rust_school.py" --skill-dir "$CASE_SKILL" \
  --output "$CASE_RUN/discovery"
```

The discovery runner saves the complete model before its first TeaQL operation,
captures/stamps the actual caller before each operation, evaluates first and uses
advertised public `rust-lib-core` and `rust-app-console` targets. It preserves the
model UUID and reads the generated application instructions, then requests
entity/action Assist followed by the fields actually used. Keep discovery and
execution in the same actual caller/session/turn. A new caller needs fresh
discovery rather than an old actor declaration.

Read `generated-instructions.json` and the Write, Query, Expression, runtime and
field Assist responses under `CASE_RUN/discovery`. Do not inspect generated
library implementation to discover methods. The full generated library has
29 files; its hashes must remain unchanged through all builds and executions.

## Run the native task and independent checks

```bash
python3 "$CASE_ROOT/verify_rust_school.py" \
  --discovery "$CASE_RUN/discovery" --skill-dir "$CASE_SKILL" \
  --target-dir "$CASE_TARGET" --report "$CASE_RUN/verification.json"
```

Preparation resolves metadata/downloads from the public registry against the
committed original and consumer locks. Every selected TeaQL crate must be a
registry package at exactly 8.3.1 with the public checksum. Both original console
and final business builds run with `--locked --offline`. The original generated
console builds before [school_native.rs](school_native.rs) is copied into the
editable application entry; generated domain files are never patched.

One-time application setup uses the discovered `service_runtime` and
`ServiceRuntimeConfig` API, installs the application audit observer and keeps the
context in an explicit Rust scope. The seed command calls `ensure_schema()` to
create the root Platform and two SchoolType constants, then creates two explicit
Platforms and their complete Schools. Thus SQL contains three Platforms, two
constants and two Schools, plus the allocator table.

Use the exact generated entry point and updaters from Assist. Import both
`AuditedSave` and the public `Entity` trait that supplies `audit_as`:

```rust
use school_management_service_core::teaql_core::Entity;
use school_management_service_core::{AuditedSave, Q};
```

The application creates each School through `Q::schools()`, fills its Platform
ID, name, address, established date, capacity and active state, selects the
Primary constant with `update_school_type_to_primary()` and saves with a
nonempty business reason. This is separate from process-level provider setup.

Load complete current state before an edit. The executed lookup uses the full
non-minimal query and the original optimistic version:

```rust
Q::schools().with_id_is(id)
    .with_platform_matching(Q::platforms().with_id_is(platform_id))
    .limit(2).comment("Load the complete School in its explicit Platform")
    .purpose("Keep authoritative fields and original optimistic version")
    .execute_for_one(context).await?
```

`E::school(entity)` reads the actual loaded values. The generated typed JSON
codec exposes managed temporal values using the model's naming profile. Missing
loaded data is a diagnostic, not a reason to substitute a default.

The address edit changes `12 River Road, Springfield` to
`18 River Road, Springfield` and saves once with the reason
`Correct the reviewed School address`. School A advances from version 1 to 2;
School B stays at version 1 with its original address and Platform. A new process
reads the persisted correction. Ordinary reads preserve the entire database.

## Inspect the result and owned lifetime

```bash
python3 - "$CASE_RUN/verification.json" <<'PY'
import json, sys
r = json.load(open(sys.argv[1]))
for key in ('status', 'profile', 'published_runtime_version', 'generated_sdk_files',
            'native_business_processes', 'independent_positive_sql_processes',
            'damaged_databases_retained', 'independent_rejections', 'final_versions',
            'actual_sqlite_handle_counts'):
    print(f'{key}={r[key]}')
PY
```

The task requires four separate native processes and ten independent positive
SQL processes. Every native phase observes an actual open SQLite handle through
Linux `/proc/self/fd` while the context is alive, then zero handles after that
scope ends. Queries and saves finish their awaits before dropping the runtime.
This is the tested ownership path; cancellation, streams and other operating
systems need their own evidence.

[check_rust_school_database.py](check_rust_school_database.py) independently
checks all tables, primary/foreign keys, nullability, physical types, complete
row values, constant Decimal text and allocator state. It checks managed UTC
millisecond timestamps against the caller's actual command time windows and
compares native JSON time values with the stored integers. The update may change
only School A's address, version and update time; every other row/field stays
identical. Both normal Python and `python -O` run after every business phase.

Twelve retained damaged copies exercise capacity, cross-Platform relation,
address, version, constant, allocator, schema, fractional timestamp storage,
out-of-window/regressed time, invalid Boolean and allocator-key failures. All
24 ordinary/optimized rejection processes must retain exit 1 and their exact
semantic diagnostic. The original database remains unchanged.

The observed Rust allocator keys are literal `platform`, `school` and
`school _type`. They are a physical projection of this exact profile. This
example does not establish canonical wire-name spelling from that table or
qualify cross-runtime reuse of a database.

## Read the evidence and remaining scope

The [dated receipt](verification-2026-12-10.rust-school.json) and
[five-block literal reader](reader-rust-school-2026-12-10.json) bind the actual
execution. The [semver selection failure](development-rust-school-semver-001.json)
and [missing-trait compile failure](development-rust-school-compile-002.json)
retain exact small source archives and original exit codes. The latter was
repaired with one import from Assist/compiler diagnostics; no generated file or
unrelated assertion was changed.

This qualifies the described published Rust/Linux/SQLite School task. It does
not qualify authentication/roles, TFP, another provider/runtime, browser hosts,
cross-runtime database reuse or durable message delivery. Bootstrap audits,
business audit counts and the local operator resource remain distinct from a
verified external identity system. Historical seven-runtime receipts retain
their original versions, hashes and dates.
