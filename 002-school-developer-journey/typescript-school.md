# Create, read and correct a School in TypeScript

Run the complete School task with published `@teaql/teaql` 0.7.0, Node 24.19.0,
npm 11.17.0 and file SQLite on Linux x86-64. Create two complete Schools, load
their current state, correct the first address with an audit reason and read it
back in a new process. Explicitly await the owned data service's close operation.

The original model retains Platform, constant SchoolType, every business field
and managed timestamps. This Node task does not qualify browser SQLite, Expo,
TFP, external identity or another database provider. A Platform predicate is
explicit application scoping; it is not an authentication system.

## Prepare an owned environment

Install the exact Node/npm versions above and `cargo-teaql` 2.0.14 following the
[Agent Kit](https://github.com/teaql/teaql-agent-kit). Python 3.10 or newer, Git
and network access to the public generator/npm registry are required. Start in
the Case Studies repository root and use one shell for the following five Bash
blocks. Use a new owned area on the first run, with at least 4 GiB free. A Node
native SQLite dependency may need a compatible C++ compiler if its public
prebuilt binary is unavailable.

```bash
set -euo pipefail
CASE_ROOT="$(pwd)/002-school-developer-journey"
CASE_AREA="${CASE_AREA:-$(pwd)/.case-runs/002-typescript-school}"
CASE_RUN="${CASE_RUN:-$CASE_AREA/run-001}"
CASE_CACHE="$CASE_AREA/npm-public-node24.19.0"
CASE_SKILL="$CASE_AREA/agent-kit/skills/build-teaql-app"
mkdir -p "$CASE_AREA"
test -f "$CASE_ROOT/model.xml"
df -h "$CASE_AREA" /tmp
node --version
npm --version
cargo-teaql --version
```

The runner requires a new or exactly marked compatible npm store. It selects
the public registry and empty owned npm configuration files, with no `NODE_PATH`,
`NODE_OPTIONS` or ts-node compiler overrides. Preserve the store for compatible
reruns; do not reuse another task's cache. Each disposable consumer is registered
at creation and removed after its child processes exit. Databases, generated
source archives, fixtures, exact locks and diagnostics remain available.

```bash
git clone --no-checkout https://github.com/teaql/teaql-agent-kit.git "$CASE_AREA/agent-kit"
git -C "$CASE_AREA/agent-kit" checkout --detach 77093b5fb9113ef869a129ffc6e67c4765000864
```

[typescript-release-lock.json](typescript-release-lock.json) records the actual
public release tag/source, npm tarball integrity and host tools.
[school-typescript.package-lock.json](school-typescript.package-lock.json) pins
the generated console's dependencies, including its `teaql-ts` npm alias for
`@teaql/teaql`. Installation uses `npm ci`; no local runtime override is applied.

## Evaluate the complete model and discover the APIs

```bash
python3 "$CASE_ROOT/discover_typescript_school.py" --skill-dir "$CASE_SKILL" \
  --output "$CASE_RUN/discovery"
```

The runner evaluates the unchanged original model before generating the public
library and console targets. Each of its 24 model operations captures and
stamps the actual caller. The model UUID remains unchanged. Keep discovery and
execution in the same actual caller/session/turn; a new caller needs fresh
discovery rather than an old identity declaration.

Read the generated application instructions and current Write, Query,
Expression, runtime and used-field Assist responses saved under
`CASE_RUN/discovery`. Those responses supply `Q.schools()`, exact updaters,
`E.school(...)` and the constant candidate `updateSchoolTypeToPrimary()`.
Do not read/search generated domain implementation to discover methods.
Both the separate library and the embedded console SDK are fingerprinted.

## Run the native task

```bash
python3 "$CASE_ROOT/verify_typescript_school.py" \
  --discovery "$CASE_RUN/discovery" --skill-dir "$CASE_SKILL" \
  --cache-dir "$CASE_CACHE" --report "$CASE_RUN/verification.json"
```

The runner installs the committed lock, verifies all 376 installed public TeaQL
files against the SHA-512-verified registry tarball and builds the original
console. It then copies [school_native.ts](school_native.ts) into the editable
application entry and builds the business application. All 37 generated library
artifacts, including the console's embedded SDK, must remain unchanged.

One-time composition owns `SQLiteTeaQLClient`, installs the generated runtime
module and the audit observer, and inserts the data service into `UserContext`.
Installing metadata is passive. Only the seed command explicitly calls
`context.ensureSchema()`; ordinary read/update commands do not reconcile schema.
The generated default Platform and two SchoolType constants are bootstrap data.
The application queries that default root rather than recreating ID `1`, then
creates two additional Platforms and two complete Schools using generated APIs.

The School business path supplies Platform, name, address, established date,
student capacity and active state. It selects the Primary constant through
`updateSchoolTypeToPrimary()` and saves with a nonempty audit reason. Runtime
setup and business creation remain separate concerns.

Before changing an address, load complete current state and preserve its stored
optimistic version. The actual lookup is:

```typescript
Q.schools().withIdIs(identities.schools[0])
  .withPlatformMatching(Q.platforms().withIdIs(identities.platforms[0])).limit(2)
  .comment('Load complete current School state before correction')
  .purpose('Keep the stored optimistic version and every validation field')
  .executeForOne(context);
```

The application awaits that lookup, checks version 1, calls `updateAddress(...)`
and awaits one audited save. Riverside's address changes from
`12 River Road, Springfield` to `18 River Road, Springfield`; its version becomes
2. Harbor stays at version 1 with its original address and owner. A new Node
process reads the persisted result. `E` reads actual loaded values; missing
data must stay diagnostic rather than silently acquiring a default.

## Inspect persistence and close the owned service

```bash
python3 - "$CASE_RUN/verification.json" <<'PY'
import json, sys
r = json.load(open(sys.argv[1]))
for key in ('status', 'profile', 'published_runtime_version', 'generated_sdk_files',
            'native_business_processes', 'independent_positive_sql_processes',
            'damaged_databases_retained', 'independent_rejections', 'final_versions',
            'physical_foreign_keys_declared', 'actual_sqlite_handle_counts'):
    print(f'{key}={r[key]}')
PY
```

Four native processes perform seed, read, update and read. Ten independent
positive SQL processes inspect every table, primary key, nullability, storage
class and complete row, including exact Decimal text constants and allocator
state. Managed timestamps are UTC integer milliseconds; their values must fall
inside the caller's actual execution windows and match the native typed JSON.
Only the first School's address, version and update time may change. Reads
preserve the entire original database byte for byte.

This public Node SQLite projection does **not** declare physical foreign-key
constraints. The independent oracle checks every model reference using joins
and exact expected rows. That check does not add database-enforced constraints.
Fifteen retained damaged databases include orphan Platform/SchoolType links,
wrong owner/capacity/address/version/constant/allocator/schema, fractional or
out-of-window/regressed timestamps, invalid Boolean and a changed allocator key.
All 30 normal/optimized rejection processes must return exit 1 with the expected
semantic diagnostic. `python -O` does not disable the oracle's checks.

The application keeps its context and service alive through every awaited
operation and calls `await service.close()` in `finally`. Linux `/proc/self/fd`
observes one open handle for the actual database before close and zero afterward
in all four commands. Other operating systems, cancellation and streams require
separate evidence. This is an explicit close contract, not a JavaScript
garbage-collection assumption.

The seed observes three bootstrap events and four business events; the address
correction observes one business event. This does not verify actor propagation:
setting `userIdentifier` alone is not evidence that a runtime audit event carries
an actor. This example does not claim external identity or role authorization.

The [dated native receipt](verification-2026-12-10.typescript-school.json) and
[five-block reader receipt](reader-typescript-school-2026-12-10.json) bind the
executed application and literal tutorial. This task does not extend historical
seven-runtime receipts, enable telemetry exporters or establish browser/Expo,
TFP, durable delivery, another provider or cross-runtime database compatibility.
