# Create, read and correct a School in Go

Run the complete original School model with public
`github.com/teaql/teaql-golang` v0.7.0, Go 1.27.4 and the CGO SQLite provider on
Linux x86-64. Create two complete Schools, correct Riverside's address using
its loaded optimistic version and read the persisted result in a new process.
Close the actual owned database/sql pool after the work finishes.

Platform predicates and a local operator tag are trusted application setup.
They do not establish external authentication, role authorization or a universal
tenant policy. This task does not qualify another provider, TFP or telemetry
export. Historical receipts keep their own versions and scope.

## Prepare one owned environment

Install Go 1.27.4, a working C compiler for CGO and `cargo-teaql` 2.0.14 following
the [Agent Kit](https://github.com/teaql/teaql-agent-kit). Python 3.10 or newer,
Git and network access to the public generator, Go proxy and checksum service
are required. Start in the Case Studies root and use one shell for all five
Bash blocks. Use a new owned area on the first run, with at least 5 GiB free.

```bash
set -euo pipefail
CASE_ROOT="$(pwd)/002-school-developer-journey"
CASE_AREA="${CASE_AREA:-$(pwd)/.case-runs/002-go-school}"
CASE_RUN="${CASE_RUN:-$CASE_AREA/run-001}"
CASE_CACHE="$CASE_AREA/go-public-1.27.4"
CASE_GO="$(command -v go)"
CASE_SKILL="$CASE_AREA/agent-kit/skills/build-teaql-app"
mkdir -p "$CASE_AREA"
test -f "$CASE_ROOT/model.xml"
df -h "$CASE_AREA" /tmp
"$CASE_GO" version
cc --version
cargo-teaql --version
```

The runner uses an exactly marked compatible owned module/build cache, two
compiler workers, CGO and the selected local Go toolchain. It selects the
public proxy/checksum service, disables persistent Go environment/workspace
overrides and rejects runtime module replacements. It removes each registered
disposable consumer after its children exit. Keep the stable compatible
dependency store, databases, fixtures, source archives and diagnostics; never
clean a shared cache or another session's workspace.

```bash
git clone --no-checkout https://github.com/teaql/teaql-agent-kit.git "$CASE_AREA/agent-kit"
git -C "$CASE_AREA/agent-kit" checkout --detach 77093b5fb9113ef869a129ffc6e67c4765000864
```

[go-release-lock.json](go-release-lock.json) binds the actual public tag/source,
module checksum, manifest checksum and proxy ZIP bytes.
[school-go.mod](school-go.mod) and [school-go.sum](school-go.sum) pin the
effective consumer graph. The local replacement in that manifest is the
unchanged publicly generated domain library, not a runtime source override.

The first full dependency download filled checksum entries that initial tidy
had not needed. The exact lock gate rejected that run. The retained
[checksum-input failure](development-go-school-lock-005.json) records the old
and effective hashes. The complete public checksum input is now pinned;
preparation must preserve both module and sum bytes before compilation.

## Evaluate, generate and discover the APIs

```bash
python3 "$CASE_ROOT/discover_go_school.py" --skill-dir "$CASE_SKILL" \
  --output "$CASE_RUN/discovery"
```

The runner preserves the model UUID and all original entities/fields, evaluates
before generation and uses the advertised public `golang-lib-core` and
`golang-app-console` targets. Each of its 24 model operations captures and
stamps the actual caller. Read the generated application instructions and
current Write, Query, Expression, runtime and used-field Assist under the
discovery directory. Keep discovery and execution in the same actual
caller/session/turn; a new caller needs fresh discovery.

Do not search generated implementation for API names. Current Assist provides
`lib.Q.Schools()`, the exact field updaters, the Primary constant candidate and
`lib.E.School(entity)`. All 27 generated library artifacts remain unchanged.

## Build and execute the complete business task

```bash
python3 "$CASE_ROOT/verify_go_school.py" \
  --discovery "$CASE_RUN/discovery" --skill-dir "$CASE_SKILL" \
  --go-bin "$CASE_GO" --cache-dir "$CASE_CACHE" \
  --report "$CASE_RUN/verification.json"
```

Dependency preparation uses the committed module/sum inputs. The selected
runtime must be the exact public v0.7.0 module with both public checksums and
the locked ZIP/manifest bytes. Both original-console and business builds use
`-mod=readonly`; the metadata/verification steps must preserve the same inputs.
The original console builds before [school_native.go](school_native.go) replaces
only its editable entry.

Go 1.27.4's first workspace-level module verification attempted a public ziphash
for the local generated module and failed. The retained development receipt
records that exact failure. The runner now projects the same public dependency
graph into an owned verification view, asserts equality for all 52 public
dependencies and runs `go mod verify` there. The generated module remains
separately protected by its complete original fingerprints. No public-module
check or generated-library assertion is removed.

One-time setup calls the discovered `lib.ServiceRuntimeFromEnv()` constructor
with `SCHOOL_MANAGEMENT_SERVICE_CORE_DATABASE_URL` set to the explicit owned
SQLite path. That model-specific variable is a file path for this provider;
the runner does not rely on a generic `DATABASE_URL` or a default database.
The public runtime's
[readiness contract](https://github.com/teaql/teaql-golang/blob/d14904404255f676402a2ec3b92770dd4308c123/runtime/context.go)
uses the context's `db` provider resource. The application checks that the
actual resource is `*sql.DB` and owns its close. It does not inspect the
generated runtime implementation to discover that contract.

Only the seed command explicitly calls `lib.EnsureSchema(context)`. It reuses
the generated default Platform and constants, then creates two additional
Platforms and their complete Schools. Business code supplies every required
field, selects `UpdateSchoolTypeToPrimary()` and calls one audited save with a
nonempty reason. Managed values are not writable input.

Load complete current state before an edit. The actual query uses the stored
School identity, its explicit Platform predicate, a bound and executable intent:

```go
lib.Q.Schools().WithIdIs(identities.Schools[0]).
    WithPlatformMatching(lib.Q.Platforms().WithIdIs(identities.Platforms[0])).Limit(2).
    Comment("Load the complete current School before correction").
    Purpose("Preserve authoritative state and original optimistic version").ExecuteForOne(context)
```

Check errors and missing rows. Read actual loaded fields with `E`; its
`Eval()` returns a value and presence flag, and missing load state remains
diagnostic. The application changes `12 River Road, Springfield` to
`18 River Road, Springfield` and saves the original loaded entity. Riverside's
version becomes 2. Harbor remains at version 1 with every original field and
owner. A new native process reads the persisted result.

## Inspect persistence and lifetime

```bash
python3 - "$CASE_RUN/verification.json" <<'PY'
import json, sys
r = json.load(open(sys.argv[1]))
for key in ('status', 'profile', 'published_runtime_version', 'generated_sdk_files',
            'public_dependency_modules_verified', 'native_business_processes',
            'independent_positive_sql_processes', 'damaged_databases_retained',
            'independent_rejections', 'final_versions', 'actual_sqlite_handle_counts'):
    print(f'{key}={r[key]}')
PY
```

Four separate native processes perform seed/read/update/read. Ten independent
positive SQL processes inspect all five tables, primary keys, nullability,
physical types and storage classes, complete rows, Decimal text/collation/
validation constraint and allocator state. The business-ID allocator table is
present but empty in this task. Literal internal allocator keys include
`School Type`; they do not establish canonical wire names or cross-runtime
database reuse.

The provider emits no physical foreign-key declarations. The independent
oracle checks model references explicitly using joins and exact expected rows;
this does not create database-enforced constraints. Seventeen retained damaged
copies exercise orphan/owner/value/version/schema/allocator/Decimal-constraint
and timestamp failures. All 34 normal/optimized rejection processes retain
exit 1 and the precise semantic diagnostic.

Native UTC times must equal integer SQLite milliseconds and fall inside the
caller's actual command windows. Go's RFC3339Nano formatter may remove trailing
fractional zeroes, so `.76Z` still means 760 milliseconds. The first Python 3.10
ISO parser rejected that valid native spelling; its failed run/source archive
is retained. The repaired parser still requires UTC, whole milliseconds and
exact SQL equality. Ordinary reads preserve the complete original database.

The application finishes synchronous query/save work and explicitly closes its
owned pool, including the error path. Each command observes one SQLite handle
through Linux `/proc/self/fd` before close and zero afterward. Other operating
systems, cancellation and streaming need separate execution evidence.

The [dated receipt](verification-2026-12-10.go-school.json),
[five-block fresh-store reader](reader-go-school-2026-12-10.json) and
[generation/source binding](go-generation-2026-12-10.json) bind this task.
[Module-verification failure](development-go-school-module-verify-001.json) and
[clock-parser failure](development-go-school-clock-003.json) keep their original
diagnostics and small source snapshots. This qualifies the described public
Go/Linux/SQLite task only. It grants no physical-FK, external identity/roles,
TFP, telemetry exporter, other provider/runtime or cross-runtime DB qualification.
