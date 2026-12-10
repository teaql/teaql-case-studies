# Check what masking changes before assuming encryption

Create a School with a declared audit-masked address, query it, inspect safe
execution/audit output and compare that output with the stored SQLite value.
This actual task uses published TeaQL Python **0.7.0**, Python **3.10.12**, Linux
x86-64 and file SQLite. The observed address stays intact in storage; the masked
representations are separate outputs.

Use public synthetic canaries from [diagnostics-fixture.json](diagnostics-fixture.json),
never customer data or credentials. This guide reruns the verified diagnostic
application and all its original assertions. It adds source/package identity
sealing, not a new encryption feature.

## Prepare the exact local example

Install Python 3.10.12 with venv/pip, Git and `cargo-teaql` 2.0.14 as in the
[quick start](quick-start.md). Start in the Case Studies repository root, use one
shell for all three Bash blocks and choose a fresh owned area with at least
2 GiB free and access to the public generator, GitHub and PyPI:

```bash
set -euo pipefail
CASE_ROOT="$(pwd)/002-school-developer-journey"
CASE_AREA="${CASE_AREA:-$(pwd)/.case-runs/002-privacy-boundary}"
CASE_RUN="${CASE_RUN:-$CASE_AREA/run-001}"
CASE_SKILL="$CASE_AREA/agent-kit/skills/build-teaql-app"
export PIP_CACHE_DIR="$CASE_AREA/pip-cache"
mkdir -p "$CASE_RUN"
test -f "$CASE_ROOT/model-diagnostics.xml"
df -h "$CASE_AREA" /tmp
python3 --version
cargo-teaql --version
git clone --no-checkout https://github.com/teaql/teaql-agent-kit.git "$CASE_AREA/agent-kit"
git -C "$CASE_AREA/agent-kit" checkout --detach 77093b5fb9113ef869a129ffc6e67c4765000864
```

Run from the actual agent caller so current provenance can be discovered.
The runner copies the complete saved model, stamps it before evaluation,
generation and progressive Assist, reads application instructions and uses the
public console target. No generated implementation is inspected for API names.
The original model UUID remains; the additive diagnostic model is version 1.0.4
with `_audit_mask_fields="address"`. It uses a fresh database and makes no
existing-database migration claim.

```bash
python3 "$CASE_ROOT/verify_privacy_attribution.py" --profile privacy \
  --skill-dir "$CASE_SKILL" --report "$CASE_RUN/verification.json"
```

The runner installs the exact public wheel and compares all 92 installed
framework modules with its immutable bytes. It fingerprints all 22 original
workspace/SDK artifacts, seals their archive and compares the installed generated
Python library modules with those same source bytes. It runs the unchanged
[diagnostic verifier](verify_diagnostics.py) and
[application](school_diagnostics.py). Temporary consumers, virtual environments
and build outputs are removed after children exit; original/negative databases,
SDK archives, fixtures, commands and failures stay retained. Shared caches and
other workspaces are not cleaned.

## Compose once, then make a bounded request

Application startup installs the generated module, opens the owned SQLite
service, installs the safe-audit observer and explicitly awaits schema readiness.
One Platform and two constants are bootstrapped; repeated readiness adds no
audit. One audited School create adds one School event. This setup is separate
from each feature request.

For the private lookup, [private_lookup](school_diagnostics.py) uses the actual
address predicate, a nonempty comment/purpose and limit two. Its selected values
and execution counts come from the real provider. For a shareable SQL summary,
the application uses the actual executed sequence:

```python
context.enable_select_sql_log()
rows = await private_lookup(context, address)
evidence = public_sql(context.sql_logs())
```

The [safe projection](sql_evidence.py) keeps parameterized SQL, parameter count,
cardinality, timing and typed execution ancestry. It excludes raw bindings and
interpolated debug SQL. The runtime's separate expanded masked SQL is explicitly
`TeaQL MASKED; NOT REPLAYABLE`; do not treat it as an executable database command.

## Compare the three actual observations

| Path in this example | Observed result |
| --- | --- |
| Safe School audit address | `masked=true`, `TE` + masking stars + `9C` |
| Expanded masked SQL address binding | Same mask; complete canary absent |
| Native bounded lookup with the original input | One matching row; the selected view does not return the address |
| Independent read-only SQLite inspection | Original synthetic address value stored unchanged |

The direct database oracle verifies every business value, root/constants,
relations and allocator state. Read-only requests preserve all those values.
Masking changes these diagnostic/audit representations; it does not encrypt
this field in SQLite or alter the binding used by the driver. A masked field
also does not install an authentication, row-access or purpose-authorization
policy. Grant those boundaries separately in trusted application setup.

Five native processes cover a cold read that fails without bootstrapping,
explicit create, a selected graph, the private lookup and a healthy empty
lookup. Three independent oracle processes include two actual damaged-copy
rejections under optimized Python. The safe-audit protocol has a separate
synthetic control; it is not another native business operation. Owned providers
and telemetry close after awaited work.

```bash
python3 - "$CASE_RUN/verification.json" <<'PY'
import json, sys
r = json.load(open(sys.argv[1]))
for key in ('status', 'profile', 'published_runtime_version', 'python',
            'generated_sdk_files', 'generated_sdk_unchanged',
            'native_business_processes', 'retained_damaged_databases',
            'masking_is_database_encryption', 'native_scratch_removed'):
    print(f'{key}={r[key]}')
print('public_framework_modules=' + str(r['public_runtime']['framework_modules']))
PY
```

## Keep runtime and capability evidence separate

This table reports coverage of **this task**, not a universal feature inventory:

| Runtime/source identity | Qualification added here |
| --- | --- |
| Python 0.7.0, [public wheel lock](framework-rules-source.json) | Verified diagnostic/audit masking and unchanged native/SQLite value above |
| Java 6.4.0, [lock](java-release-lock.json) | No new masking/encryption execution in this task |
| Rust 8.3.1, [lock](rust-release-lock.json) | No new masking/encryption execution in this task |
| TypeScript 0.7.0, [lock](typescript-release-lock.json) | No new masking/encryption execution in this task |
| Go v0.7.0, [lock](go-release-lock.json) | No new masking/encryption execution in this task |
| .NET 0.7.0, [lock](dotnet-release-lock.json) | No new masking/encryption execution in this task |
| Swift 0.7.0, [lock](swift-release-lock.json) | No new masking/encryption execution in this task |
| C++ 0.2.0, [separate native path](cpp-attachments.md) | Separate C++20/SQLite profile; no inherited Python qualification |

Encryption needs its own provider/key lifecycle, integrity, persistence and
failure evidence. The [controlled-reveal worksheet](protected-reveal-design.md)
is DESIGN_ONLY. It does not supply that implementation. This run does not
qualify general Entity JSON serialization, plaintext-debug opt-in, another
provider/host, permission enforcement or telemetry export of this profile.
The [dated receipt](verification-2026-12-10.privacy-boundary.json) and
[literal reader](reader-privacy-boundary-2026-12-10.json) retain this execution;
earlier diagnostic and seven-runtime evidence keep their original identities.
