# Derive a School reviewer from trusted context

Correct a School through an application boundary that accepts business fields
and derives `reviewed_by_reference` from trusted context. Reject a client-supplied
reviewer, actor or context before provider access. Keep the audit reason as
business intent, separate from who performed the change.

The actual task uses published TeaQL Python **0.7.0**, Python **3.10.12**, Linux
x86-64 and fresh file SQLite. It reuses the complete
[admissions application](school_admissions.py),
[application rules](admissions_rules.py) and additive
[model](model-admissions.xml), version 1.0.3 with the original model UUID.
Attribution is implemented by this application Fix and save boundary. It does
not authenticate an external user or provide generic row/tenant authorization.

## Run the complete native task

Install Python 3.10.12 with venv/pip, Git and `cargo-teaql` 2.0.14 as in the
[quick start](quick-start.md). Start in the Case Studies repository root and use
one shell for all three Bash blocks. Choose a fresh owned area with at least
2 GiB free and access to the public generator, GitHub and PyPI:

```bash
set -euo pipefail
CASE_ROOT="$(pwd)/002-school-developer-journey"
CASE_AREA="${CASE_AREA:-$(pwd)/.case-runs/002-actor-attribution}"
CASE_RUN="${CASE_RUN:-$CASE_AREA/run-001}"
CASE_SKILL="$CASE_AREA/agent-kit/skills/build-teaql-app"
export PIP_CACHE_DIR="$CASE_AREA/pip-cache"
mkdir -p "$CASE_RUN"
test -f "$CASE_ROOT/model-admissions.xml"
df -h "$CASE_AREA" /tmp
python3 --version
cargo-teaql --version
git clone --no-checkout https://github.com/teaql/teaql-agent-kit.git "$CASE_AREA/agent-kit"
git -C "$CASE_AREA/agent-kit" checkout --detach 77093b5fb9113ef869a129ffc6e67c4765000864
```

Run in the actual agent caller. The runner evaluates the complete saved model
before public generation, stamps current actor metadata before model operations,
reads the generated instructions and requests entity/action/used-field Assist.
The [bundled delta recipe](delta-assist-school.md) remains an
[undeployed source candidate](delta-assist-source.json); it is not relabeled as
current public Assist. The executed runtime itself is the exact public package.

```bash
python3 "$CASE_ROOT/verify_privacy_attribution.py" --profile actor \
  --skill-dir "$CASE_SKILL" --report "$CASE_RUN/verification.json"
```

The wrapper preserves every original [admissions verifier](verify_admissions.py)
assertion. All 92 installed framework modules must match the immutable public
wheel. All 22 original SDK/workspace artifacts are sealed, and installed generated
Python library modules must match their source bytes. The actual native business
files and emitted SDK remain unchanged. Temporary consumers/venvs are removed
after child processes exit; databases, damaged copies, source/SDK archives,
commands and full diagnostics remain. Shared caches and other tasks are untouched.

## Supply identity during one-time composition

The local CLI fixture chooses `registry-admin-7` or `registry-admin-9` in trusted
application code. In a real application, that value must come from authenticated
server/session identity and authorization owned by the host. Do not deserialize
it from a business dictionary, comment, purpose or audit reason.

The actual composition in [admissions_rules.py](admissions_rules.py) installs
both the application resource and runtime user identifier:

```python
context.insert_resource(ACTOR_KEY, actor).with_user_identifier(actor)
```

This application's canonical resource key is `trusted_actor_reference`.
Its application Fix, before retained generated validation, executes:

```python
derive_context_text(
    context, record, 'reviewed_by_reference', ACTOR_KEY)
```

[delta_setup.py](delta_setup.py) requires nonblank trusted text and derives a
modeled `Value`. The literal field/key belong to application code. The request
cannot replace either. Setting a runtime user identifier alone is not the proof
of this business field; the actual Fix and independent stored-value checks are.

Startup installs the generated module/checker and provider, then explicitly
awaits schema readiness. Each command awaits work and closes owned resources in
`finally`. The fixture does not install an external IdP or production request host.

## Load before editing, then save once with intent

The actual [School edit path](school_admissions.py) accepts only allowed business
fields. It loads full current state through bounded Q with nonempty purpose and
comment, captures its object/original-version scope, applies the intended change
and makes one audited save through the application adapter. The full-state view
preserves unchanged active/capacity fields while the published callback receives
a delta; [admissions.md](admissions.md) explains that validation boundary.

The nonempty audit reason explains the operation. A client writing an actor name
inside that reason or a diagnostic comment does not choose the trusted reviewer.
Persisted reviewer and audit intent remain distinct observations.

| Actual operation | Stored reviewer observation |
| --- | --- |
| Create under trusted actor 7 | `registry-admin-7` |
| Accepted change under trusted actor 9 | `registry-admin-9` |
| Rejected capacity-only change under actor 9 | Prior actor 7 value unchanged |
| Later accepted address edit under actor 7 | `registry-admin-7` again |

The independent SQL oracle checks the complete row, constants, root, relations,
timestamps and reviewer after every phase. A damaged copy with `client-spoof`
in the reviewer field is rejected; this is observed storage, not illustrative text.

## Refuse input that tries to become context

Actual guards reject canonical/camelCase reviewer fields, actor, trusted actor,
context/provider/identity/version overrides and invalid scalar values. Those
input rejections produce zero provider SQL and zero committed audit. A missing
trusted actor fails preparation before mutation SQL. Other guards cover a
foreign object, changed original version, an unbound save, a closed scope,
retained generated required checks and native NotLoaded.

All eleven native processes run under optimized Python. Seventeen guards remain
active; two optimized independent database oracle commands and two retained
damaged-copy checks verify persistence. A separate two-context interleaving
retains the real version guard: a stale UPDATE affects zero rows, emits no
committed audit and leaves the winning change intact. Attribution does not
replace optimistic concurrency or transactions.

```bash
python3 - "$CASE_RUN/verification.json" <<'PY'
import json, sys
r = json.load(open(sys.argv[1]))
for key in ('status', 'profile', 'published_runtime_version', 'python',
            'generated_sdk_files', 'generated_sdk_unchanged',
            'native_business_processes', 'attribution_field', 'trusted_actors',
            'native_input_scope_controls', 'assist_status', 'native_scratch_removed'):
    print(f'{key}={r[key]}')
print('public_framework_modules=' + str(r['public_runtime']['framework_modules']))
PY
```

## Keep the qualified boundary exact

| Runtime/source identity | Attribution qualification added here |
| --- | --- |
| Python 0.7.0, [public wheel lock](framework-rules-source.json) | Actual application-derived reviewer, spoof/missing-actor refusals and stored SQL checks above |
| Java 6.4.0, [lock](java-release-lock.json) | No new actor-boundary execution in this task |
| Rust 8.3.1, [lock](rust-release-lock.json) | No new actor-boundary execution in this task |
| TypeScript 0.7.0, [lock](typescript-release-lock.json) | No inferred attribution from `userIdentifier` or School package availability |
| Go v0.7.0, [lock](go-release-lock.json) | No new actor-boundary execution in this task |
| .NET 0.7.0, [lock](dotnet-release-lock.json) | No new actor-boundary execution in this task |
| Swift 0.7.0, [separate local row-audit task](swift-school.md) | Its own local actor evidence remains separate from this Python application Fix |
| C++ 0.2.0, [separate native path](cpp-attachments.md) | Separate C++20/SQLite profile; no inherited Python qualification |

These are task coverage statements, not claims that untested runtimes lack an
implementation. KSML agent/model provenance describes the technical modeling
caller and is caller-declared; it is not an authenticated business principal.
This example does not qualify external authentication, roles, arbitrary graphs,
row/tenant authorization, an existing-schema migration or another provider/host.
The [dated receipt](verification-2026-12-10.actor-attribution.json) and
[literal reader](reader-actor-attribution-2026-12-10.json) bind the execution;
older admissions and seven-runtime receipts retain their original identities.
