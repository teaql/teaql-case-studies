# Create, read and correct a School in .NET

Run the complete original School task with five published TeaQL 0.7.0 NuGet
packages, .NET SDK 8.0.428/runtime 8.0.34 and SQLite 3.49.1 on Linux x86-64.
Create two complete Schools, correct Riverside's address using the current
stored version and read the persisted result in a new process. Keep the owned
connection alive through awaited work, then dispose it.

This CLI deliberately sets `Pooling=false` so disposal releases its actual
SQLite handle. It does not qualify pooled web hosts, another provider, external
identity/roles, TFP or telemetry export. The model, application, fixture, exact
package lock and checks remain together in this case.

## Prepare an owned environment

Install .NET SDK **8.0.428** using the
[official Linux x64 archive](https://builds.dotnet.microsoft.com/dotnet/Sdk/8.0.428/dotnet-sdk-8.0.428-linux-x64.tar.gz)
and the SHA-512 in [dotnet-release-lock.json](dotnet-release-lock.json). Put that
installation on PATH. Also install Python 3.10 or newer, Git and `cargo-teaql`
2.0.14 following the [Agent Kit](https://github.com/teaql/teaql-agent-kit).
Start in the Case Studies repository root and use one shell for all five Bash
blocks. Choose a new owned area for the first run, with at least 5 GiB free and
network access to the public generator, GitHub and NuGet.

```bash
set -euo pipefail
CASE_ROOT="$(pwd)/002-school-developer-journey"
CASE_AREA="${CASE_AREA:-$(pwd)/.case-runs/002-dotnet-school}"
CASE_RUN="${CASE_RUN:-$CASE_AREA/run-001}"
CASE_CACHE="$CASE_AREA/nuget-public-sdk8.0.428"
CASE_DOTNET="$(python3 -c 'import os,shutil; print(os.path.realpath(shutil.which("dotnet")))')"
CASE_SKILL="$CASE_AREA/agent-kit/skills/build-teaql-app"
export DOTNET_ROOT="$(dirname "$CASE_DOTNET")"
export DOTNET_CLI_TELEMETRY_OPTOUT=1
export DOTNET_MULTILEVEL_LOOKUP=0
mkdir -p "$CASE_AREA"
test -f "$CASE_ROOT/model.xml"
df -h "$CASE_AREA" /tmp
"$CASE_DOTNET" --version
"$CASE_DOTNET" --list-runtimes
cargo-teaql --version
```

The runner requires an empty or exactly marked compatible NuGet store. It uses
an owned CLI home, package/HTTP/plugin caches and an explicit configuration
containing only nuget.org. It clears runtime source overrides, disables shared
compiler/build servers and removes disposable consumers only after their
commands exit. It retains databases, original SDK archives, fixtures, source
snapshots, expected results and diagnostics. It never clears shared NuGet
caches, shuts down another task's build server or changes a system SDK.

```bash
git clone --no-checkout https://github.com/teaql/teaql-agent-kit.git "$CASE_AREA/agent-kit"
git -C "$CASE_AREA/agent-kit" checkout --detach 77093b5fb9113ef869a129ffc6e67c4765000864
```

## Evaluate, generate and discover the APIs

```bash
python3 "$CASE_ROOT/discover_dotnet_school.py" --skill-dir "$CASE_SKILL" \
  --output "$CASE_RUN/discovery"
```

The runner evaluates the unchanged full model before generating the public
library and console. Every one of its 24 operations captures and stamps the
actual caller; the original model UUID is preserved. Read the generated
application instructions and current Write, Query, Expression, runtime and
used-field Assist responses saved under the discovery directory. Keep discovery
and execution in the same actual caller/session/turn. A different caller needs
fresh discovery rather than a copied identity declaration.

Use the exact `Q.Schools()`, updater and `E.School(...)` names from Assist.
Do not inspect generated implementation to discover methods. The separate
library and console's embedded SDK are both fingerprinted: all 30 original
artifacts must remain unchanged.

## Build and run the native task

```bash
python3 "$CASE_ROOT/verify_dotnet_school.py" \
  --discovery "$CASE_RUN/discovery" --skill-dir "$CASE_SKILL" \
  --dotnet-bin "$CASE_DOTNET" --cache-dir "$CASE_CACHE" \
  --report "$CASE_RUN/verification.json"
```

[school-dotnet.packages.lock.json](school-dotnet.packages.lock.json) is restored
in locked mode. The five TeaQL packages must resolve exactly to 0.7.0 from the
public feed. Each raw signed archive must match its SHA-256/SHA-512; all installed
runtime library files must match the archive. Every package's nuspec points to
the locked public source commit.

NuGet's signed-package `contentHash` differs from the raw download digest.
[NuGetContentHash.cs](NuGetContentHash.cs), built against the selected SDK's
NuGet implementation, independently reads each archive's content hash and
checks it against the lock. Both hash checks remain required. The
[original failed assumption](development-dotnet-school-nuget-hash-001.json)
and its exact source snapshot are retained; package bytes were not changed.
See the [NuGet explanation](https://github.com/NuGet/Home/issues/10787).

Both original-console and business builds use `--no-restore`, an explicit empty
`TeaQLRuntimeSourceRoot` and disabled build servers. No local runtime override
is selected. The original generated console builds before
[school_native.cs](school_native.cs) replaces only its editable `Program.cs`.

One-time composition takes `GeneratedRuntimeModule.Module.IntoContext()`, opens
the application-owned `SqliteConnection`, creates the dialect/transport/data
service and installs the audit observer. This setup is separate from School
business code. Only the seed command explicitly calls
`context.EnsureSchemaAsync()`. It reuses the generated default Platform and two
SchoolType constants, then creates two additional Platforms and complete
Schools through the generated APIs.

Populate every required business field, select the Primary constant through
`UpdateSchoolTypeToPrimary()` and save once with a nonempty `AuditAs` reason.
The native seed also attempts an address edit with a blank reason; the runtime
rejects it with `RequestIntentException` and the stored address remains original.

Before the real correction, load complete current state and its stored version:

```csharp
var current = await Q.Schools().WithIdIs(schoolIds[0])
    .WithPlatformMatching(Q.Platforms().WithIdIs(platformIds[0])).Limit(2)
    .Comment("Load complete current School state before an attempted correction")
    .Purpose("Preserve authoritative fields and original optimistic version")
    .ExecuteForOneAsync(context);
```

Check the missing-row case. Use `E` to read actual loaded values; do not turn a
missing load into a null/default. The application changes
`12 River Road, Springfield` to `18 River Road, Springfield` and awaits one
audited save. Riverside advances from version 1 to 2. Harbor keeps version 1,
its original address, owner and every other field. A new .NET process reads the
persisted correction.

## Inspect persistence and owned lifetime

```bash
python3 - "$CASE_RUN/verification.json" <<'PY'
import json, sys
r = json.load(open(sys.argv[1]))
for key in ('status', 'profile', 'published_runtime_version', 'generated_sdk_files',
            'native_business_processes', 'independent_positive_sql_processes',
            'damaged_databases_retained', 'independent_rejections', 'blank_audit_rejections',
            'final_versions', 'connection_pooling', 'actual_sqlite_handle_counts'):
    print(f'{key}={r[key]}')
PY
```

Four native processes perform seed/read/update/read on the same database,
without deleting it between commands. Ten independent positive SQL processes
check all five tables, primary keys, nullability, physical/storage types, exact
rows, Decimal collation/validation and allocator state. The business-ID allocator
is present but empty in this task. The provider emits no physical foreign keys;
the independent oracle checks references explicitly and does not claim
database-enforced constraints.

Managed native values are `DateTime` values with `Kind=Utc`. Their round-trip
strings have seven fractional digits, but every value must be an exact whole
millisecond matching SQLite's integer and the caller's actual execution window.
No truncation or rounding is accepted. Ordinary reads preserve the entire
original database; the address correction may change only Riverside's address,
version and update time.

Seventeen retained damaged copies cover orphan references, wrong owner/values/
versions/schema/allocators/Decimal constraint and time storage/windows. All
34 normal/optimized rejection processes must return exit 1 with the precise
semantic diagnostic. Checks still execute under `python -O`.

The connection remains alive through all awaited operations. `await using` and
explicit disposal cover the success/error paths; Linux `/proc/self/fd` observes
one actual database handle before disposal and zero after it. `Pooling=false`
is essential to this tested CLI ownership path. Pooled servers, cancellation,
streams and other operating systems require their own evidence.

The [dated receipt](verification-2026-12-10.dotnet-school.json),
[five-block fresh-store reader](reader-dotnet-school-2026-12-10.json) and
[generation/source binding](dotnet-generation-2026-12-10.json) bind this task.
It does not establish external identity/roles, TFP, telemetry exporters, another
provider/runtime or cross-runtime database compatibility. Historical receipts
retain their original source, date, version and qualification.
