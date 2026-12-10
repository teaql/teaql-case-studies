# Review a governed change-stream projection

**Design discussion and executable in-memory worksheet. This does not implement
TeaQL governed raw/masked streams.** Use the original Order fixture to review
which committed facts may reach a lower-trust staging target. Source facts,
export policy, stable mapping and consumer progress have separate responsibilities.

The existing [Java delivery source preview](java-source-preview.md) has its own
native evidence and unreleased-source boundary. It does not automatically add
this proposed authorization, projection, mapping or channel-isolation feature.

## Run the projection worksheet

Use Python 3.10 or newer from the Case Studies repository root. The worksheet
reads the original model and [order-fixture.json](order-fixture.json), uses only
the standard library and starts no runtime, database, broker or network service.
Choose a fresh report directory:

```bash
set -euo pipefail
CASE_ROOT="$(pwd)/004-order-change-delivery"
CASE_RUN="${CASE_RUN:-$(pwd)/.case-runs/004-change-projection-design/run-001}"
mkdir -p "$CASE_RUN"
python3 "$CASE_ROOT/change_projection_design.py" --report "$CASE_RUN/normal.json"
python3 -O "$CASE_ROOT/change_projection_design.py" --report "$CASE_RUN/optimized.json"
```

Inspect the actual projection rehearsal and compare both modes:

```bash
python3 - "$CASE_RUN/normal.json" "$CASE_RUN/optimized.json" <<'PY'
import json, sys
normal, optimized = [json.load(open(path)) for path in sys.argv[1:]]
if normal != optimized:
    raise RuntimeError('Normal and optimized projection worksheets differ')
for key in ('status', 'qualification', 'teaql_runtime_feature_verified',
            'source_object_rows', 'snapshot_watermark', 'first_tail_sequence',
            'target_checkpoints', 'repeat_buyer_tokens'):
    print(f'{key}={normal[key]}')
print('checks=' + str(len(normal['checks'])))
print('rejected_inputs=' + str(len(normal['rejected_inputs'])))
PY
```

Both modes execute 19 checks, including ten rejected inputs. Explicit checks
remain active under `-O`. Results say `PASS_WORKSHEET_ONLY`, `DESIGN_ONLY` and
`teaql_runtime_feature_verified=False`.

## Define the allowed projection before serializing

[change_projection_design.py](change_projection_design.py) builds synthetic
transaction facts from the fixture's platform, three status constants, three
Orders and six Items: 13 object rows. These worksheet identities and selected
business fields are not native TeaQL IDs, complete committed-mutation wire
records or newly captured Outbox events.

Each modeled input field has an explicit worksheet policy:

| Handling | Example |
| --- | --- |
| Allow selected fixture values | Currency, integer amount, item quantity |
| Remove | Order number and free-text note |
| Replace consistently | Repeated buyer reference |
| Map with the related object | Platform, status and Order references |

Unknown fields, credential fields and unsupported nested values fail before a
projected transaction is applied. Free-text source audit content is omitted.
Unique synthetic sensitive markers must not appear in the serialized projection;
the original facts and fixture stay unchanged.

This is a small allowlist, not a complete classification engine. It does not
resolve arbitrary derived/extension fields, provide export authorization or
prove that retained fixture values are safe for public release.

## Keep snapshot and tail in one mapping namespace

The first synthetic transaction serves as a snapshot at watermark 1. Tail
sequence 2 updates the first Order's source version and note. The note remains
removed, while the target receives the new version. Replaying the same sequence
with identical content leaves all target state unchanged. Different content
with the same sequence fails.

All three repeated buyer references become one target-local token. Every Item's
Order reference and every Order's Platform/status reference point to mapped
objects in the same target. Reconstructing the worksheet from serialized mapping
entries keeps snapshot/tail identities consistent. A second target uses another
namespace and therefore has different output identities.

The mapping tokens are deliberately predictable toy labels. They are not
cryptographic pseudonyms or anonymization. The worksheet has no durable mapping
store, key custody or secure token allocator. Production mapping material must
stay inside its trusted boundary and must not be sent to low-trust consumers.

## Fail a projection without publishing a partial transaction

Ten actual rejected inputs cover changed duplicate content, a source sequence
gap, mixed policy/model versions, an unclassified field, a credential field,
an unsupported nested value, a broken reference, an object version gap and a
transaction containing a missing object. All preserve the original target rows,
mapping, seen identities and checkpoint; no partially transformed row is applied.

After target A rejects its next input, independent target B can reach checkpoint
3 while A remains at 2. This demonstrates independent in-memory state only. It
is not a durable Inbox, exactly-once delivery, broker retry, crash recovery or
permission-revocation test.

## Keep the implementation boundary visible

The pinned [raw/masked stream contract](https://github.com/teaql/teaql-conformance/blob/352c9b4e916492457a2e5c2c3d21fcb9fafce359/runtime/116-security/data-export/contracts/model-aware-masked-data-export.md)
(repository access required) is the design input in the
[authority lock](change-projection-authority.json). That revision records the
capability as deferred. This worksheet does not update release support or prove
absence of implementation in a newer source revision.

A production path still needs trusted export permission distinct from query
permission, current tenant/purpose/destination scope, revocation, bounded
consistent snapshots, durable mapping and Inbox/checkpoints, transaction groups,
isolated raw/masked channels and safe retries/dead letters. Projection failure
must never fall back to raw data. File artifacts additionally need controlled
retrieval, expiry, encryption, cancellation, safe serialization and format checks.
Logs and plaintext-debug settings cannot authorize export.

The [worksheet receipt](design-2026-12-10.change-projection.json) and
[literal reader](reader-change-projection-design-2026-12-10.json) qualify this
rehearsal only. No Java, Rust, TypeScript, Go, Python, .NET, Swift or C++ governed
stream runtime feature, production pseudonymization, CSV/Excel exporter, cloud
service or complete backup is established by it.
