# Create, read and correct a School in Swift

Run the complete original School task with published TeaQL Swift **0.7.0**,
Swift **6.3.3**, Linux x86-64 and the linked SQLite **3.37.2**. Create two complete
Schools, load current state and its stored version, correct Riverside's address
and read the persisted result in a new process. Swift entities have value
semantics: keep the entity returned by an audited save.

This is a Linux command-line task. It does not qualify iOS/macOS UI integration,
TFP, cancellation, external authentication or another provider. The complete
model, editable application, fixture, public dependency lock and independent
checks remain together in this case.

## Prepare an owned environment

Install the Swift 6.3.3 Linux toolchain using the
[Swift installation instructions](https://www.swift.org/install/), and install
Python 3.10 or newer, Git and the SQLite development headers. This run uses
`libsqlite3-dev` on Ubuntu 22.04. Install `cargo-teaql` 2.0.14 following the
[Agent Kit](https://github.com/teaql/teaql-agent-kit).

Start in the Case Studies repository root and use one shell for all five Bash
blocks. Choose a fresh owned area with at least 5 GiB free and network access to
the public generator and GitHub. Check the actual compiler and Linux target:

```bash
set -euo pipefail
CASE_ROOT="$(pwd)/002-school-developer-journey"
CASE_AREA="${CASE_AREA:-$(pwd)/.case-runs/002-swift-school}"
CASE_RUN="${CASE_RUN:-$CASE_AREA/run-001}"
CASE_CACHE="$CASE_AREA/swiftpm-public-swift6.3.3"
CASE_SWIFT="$(python3 -c 'import os,shutil; print(os.path.abspath(shutil.which("swift")))')"
CASE_SKILL="$CASE_AREA/agent-kit/skills/build-teaql-app"
mkdir -p "$CASE_AREA"
test -f "$CASE_ROOT/model.xml"
df -h "$CASE_AREA" /tmp
"$CASE_SWIFT" --version
"$CASE_SWIFT" -print-target-info
cargo-teaql --version
```

Keep the executable's `swift` basename. Resolving a tool-manager symlink to
`swiftly` changes its dispatch and runs the manager instead of the compiler.
The [original rejected attempt](development-swift-school-tool-dispatch-001.json)
and its source snapshot remain retained; no application compiled in that attempt.
The corrected runner keeps the exact compiler/version gate.

The runner uses owned SwiftPM cache, configuration, security, scratch and module
cache paths. It refuses an unmarked nonempty compatible store and clears source
override variables. It never changes a shared toolchain or cache. Disposable
builds/checkouts are removed only after their commands exit; databases, original
SDK archives, fixtures, source snapshots and complete diagnostics stay retained.

```bash
git clone --no-checkout https://github.com/teaql/teaql-agent-kit.git "$CASE_AREA/agent-kit"
git -C "$CASE_AREA/agent-kit" checkout --detach 77093b5fb9113ef869a129ffc6e67c4765000864
```

## Evaluate, generate and discover the APIs

```bash
python3 "$CASE_ROOT/discover_swift_school.py" --skill-dir "$CASE_SKILL" \
  --output "$CASE_RUN/discovery"
```

The runner evaluates the unchanged complete model before using the advertised
`swift-lib-core` and `swift-app-console` targets. Each of the 24 model operations
captures and stamps the actual caller while preserving the original model UUID.
Read the generated application instructions and current Write, Query,
Expression, runtime and used-field Assist saved under discovery. Keep discovery
and execution in the same actual caller/session/turn. A new caller needs fresh
discovery, rather than a copied identity record.

Use the exact `Q.schools()`, constant updater and `E.school(...)` names from
Assist. Keep the separate library and the console's embedded SDK unchanged;
all 33 original SDK artifacts are fingerprinted. Do not inspect generated
implementation to discover methods.

## Build and execute the complete native task

```bash
python3 "$CASE_ROOT/verify_swift_school.py" \
  --discovery "$CASE_RUN/discovery" --skill-dir "$CASE_SKILL" \
  --swift-bin "$CASE_SWIFT" --cache-dir "$CASE_CACHE" \
  --report "$CASE_RUN/verification.json"
```

[school-swift.Package.resolved](school-swift.Package.resolved) pins 25 public
source-control packages. Resolve and both builds use
`--force-resolved-versions`. The actual TeaQL checkout must be clean at the
0.7.0 release commit in [swift-release-lock.json](swift-release-lock.json).
Every package's actual checkout revision and clean state must match its lock;
the selected runtime source bytes are fingerprinted too. Resolving optional
telemetry dependencies does not qualify exporters; this application imports
only its required core and SQLite products.

The original console builds before [school_native.swift](school_native.swift)
replaces only its editable `Sources/TeaQLConsole/main.swift`. One-time
composition installs the generated module passively, creates the owned
`SQLiteDataService` and injects executors, request policy, the local actor,
active root and audit observer through trusted `UserContext`. An explicit
Platform predicate is not external authentication or a general tenant policy.

Only seed calls `context.ensureSchema(GeneratedRuntimeModule.module)`. Reuse
the default Platform and two SchoolType constants. Create two additional
Platforms and fill every required scalar for two Schools, selecting Primary
with `updateSchoolTypeToPrimary()`.

Keep the native save result:

```swift
let saved = try await entity.auditAs("Create the synthetic complete School fixture").save(ctx)
```

Reading `saved` preserves its actual persisted ID and version. Do not assume the
original struct copy was mutated by persistence. Load complete current state
and its stored version before correcting an existing row; add the Platform
predicate, limit two and nonempty comment and purpose before execution. Check
the missing-row case and read loaded values through E rather than supplying
silent defaults.

Riverside changes from `12 River Road, Springfield` to
`18 River Road, Springfield`, with version 1 becoming 2. Harbor keeps version 1,
its original address, owner and every other field. A separate blank-reason
attempt is rejected by the actual runtime as `TeaQLCore.RequestIntentError`
and does not persist its staged address. A new Swift process reads the real
correction.

## Check stored state and owned lifetime

```bash
python3 - "$CASE_RUN/verification.json" <<'PY'
import json, sys
r = json.load(open(sys.argv[1]))
for key in ('status', 'profile', 'published_runtime_version', 'swift',
            'generated_sdk_files', 'native_business_processes',
            'independent_positive_sql_processes', 'damaged_databases_retained',
            'independent_rejections', 'row_audit_events', 'final_versions',
            'actual_sqlite_handle_counts'):
    print(f'{key}={r[key]}')
PY
```

Four native processes perform seed/read/update/read on the same retained
SQLite database. Ten independent positive SQL processes check all six physical
tables: three domain tables, the allocator, row-audit storage and SQLite's
internal sequence. There is no business-ID allocator table in this projection.
The oracle checks every column, storage class, value, reference and allocator
level, plus the exact Decimal collation and CHECK. No physical foreign keys are
emitted; explicit reference checks do not create database-enforced constraints.

Native `Date` values are absolute instants. Before UTC formatting, the runner
requires exact whole milliseconds and compares the native value, formatted
value, SQLite integer and actual caller execution window. The row audit's
stored second-resolution timestamps have their own explicit window check.
Previously persisted rows/audit events remain unchanged; the correction adds
one row-audit event, leaving eight in total. Bootstrap actor/category and the
five business events' configured local actor are independently checked. This
proves local attribution, not that an external identity was authenticated.

Twenty-two retained damaged copies cover references, fields, versions,
schema/types, Decimal validation, timestamps, allocator state, unexpected tables
and row-audit actor/reason/time/count/sequence. All 44 normal/optimized rejection
processes must return exit 1 with the precise semantic diagnostic; `python -O`
does not disable the checks.

The awaited task function owns the provider and every context. It returns
serialized result data; no provider/context escapes. After that scope ends,
Linux `/proc/self/fd` observes the database handle count going from one to zero
in all four completed processes. This tests scope release in this exact build,
not an invented `close()` API or a cancellation/stream/failed-host guarantee.

The [dated receipt](verification-2026-12-10.swift-school.json),
[five-block fresh-store reader](reader-swift-school-2026-12-10.json) and
[generation/source binding](swift-generation-2026-12-10.json) retain the exact
observations. Other hosts, providers, TFP, external identity and telemetry export
require separate evidence. Historical receipts keep their original identities.
