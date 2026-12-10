# Review a protected-field reveal design

**Design discussion and executable decision worksheet. This is not a TeaQL
encryption implementation, grant service or working reveal endpoint.** Use the
School model's existing address field to review when a future protected value
could be disclosed. The model is unchanged; this note introduces no supported
KSML encryption annotation or generated reveal method.

An ordinary School read must not silently disclose a locked value. Review the
metadata, explicit request, trusted authorization and expiry as separate steps.
A mask in logs does not encrypt stored data or authorize a reveal.

## Run the worksheet

Use Python 3.10 or newer and start at the Case Studies repository root. The
worksheet uses only the standard library, the committed original model and the
[design authority lock](protected-reveal-authority.json). It opens no database,
starts no TeaQL runtime or network service and processes no plaintext value.
Choose a fresh report directory:

```bash
set -euo pipefail
CASE_ROOT="$(pwd)/002-school-developer-journey"
CASE_RUN="${CASE_RUN:-$(pwd)/.case-runs/002-protected-reveal-design/run-001}"
mkdir -p "$CASE_RUN"
python3 "$CASE_ROOT/protected_reveal_design.py" --report "$CASE_RUN/normal.json"
python3 -O "$CASE_ROOT/protected_reveal_design.py" --report "$CASE_RUN/optimized.json"
```

Inspect the actual decisions and compare both executions:

```bash
python3 - "$CASE_RUN/normal.json" "$CASE_RUN/optimized.json" <<'PY'
import json, sys
normal, optimized = [json.load(open(path)) for path in sys.argv[1:]]
if normal != optimized:
    raise RuntimeError('Normal and optimized worksheets differ')
for key in ('status', 'qualification', 'teaql_runtime_feature_verified',
            'absolute_grant_seconds', 'distinct_presentations'):
    print(f'{key}={normal[key]}')
print('scenarios=' + str(len(normal['checks'])))
print('rejected_inputs=' + str(len(normal['rejected_inputs'])))
PY
```

Both modes execute 18 checks, including ten rejected requests. The result says
`PASS_WORKSHEET_ONLY`, `DESIGN_ONLY` and
`teaql_runtime_feature_verified=False`. Explicit checks still run under `-O`.

## Distinguish field state from authorization

[protected_reveal_design.py](protected_reveal_design.py) merges a synthetic
instance's state, mode and expiry into general field metadata. The instance
retains the general profile and supported reveal modes. This limited worksheet
merge is not the proposed portable schema for arrays, action identities or
explicit clearing; those rules still need a contract and implementation.

| Observed input | Worksheet presentation |
| --- | --- |
| Field was not loaded | `NOT_LOADED` |
| Field is loaded and null | `NULL` |
| No current authorized reveal | `LOCKED_OMIT_ORDINARY_VALUE` |
| Explicit authorization and live revealed metadata | `REVEALED_METADATA_ONLY` |

The final state is a metadata decision only. No encryption provider is invoked,
no ciphertext is decoded and no plaintext response is emitted. A simple client
can omit a locked field without confusing it with a loaded null.

## Review a bounded explicit disclosure

The synthetic request uses `POST`, a nonempty purpose, one exact modeled field
and a declared mode. The trusted worksheet context separately supplies actor,
session, current permission and audit readiness. Ordinary request data cannot
replace that context or the grant.

The grant is bound to the synthetic session and lasts from second 100 through
second 129. A new context in the same trusted session can use that same absolute
window. At second 130, a request fails and presentation returns to locked. A
request cannot extend expiry to second 131. This demonstrates the proposal's
30-second non-sliding default as arithmetic, not a released runtime setting or
an environment variable.

Actual rejected inputs cover ordinary GET, blank purpose, a context override,
another session, revoked permission, unavailable audit, a revoked grant, another
field, expiry and attempted sliding extension. Rejections preserve all original
worksheet inputs. A production service would still need to resolve current
trusted identity and permission on the server, record safe reveal evidence and
validate provider/key/integrity failures.

## Keep the client boundary explicit

Expiry limits future authorized server disclosure. It cannot recall plaintext
already received, copied, photographed or retained by a compromised client.
Client state clearing and restricted persistence are handling responsibilities;
they are not a remotely verifiable erasure guarantee.

The pinned [protected-field design](https://github.com/teaql/teaql-io-site/blob/68d3c6d73107933ee74008982c0414f3d45b73f4/docs/core/core-concepts/protected-field-encryption-design.md)
is the design authority; source access may be required. It keeps provider-backed
encryption, key custody, metadata serialization, authorization and independent
execution evidence as separate work. The [worksheet receipt](design-2026-12-10.protected-reveal.json)
and [literal reader](reader-protected-reveal-design-2026-12-10.json) qualify only
this rehearsal. They add no Java, Rust, TypeScript, Go, Python, .NET, Swift or C++
TeaQL feature qualification. Existing native receipts retain their original
versions and scope.
