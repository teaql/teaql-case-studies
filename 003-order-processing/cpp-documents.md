# Edit an Order through a protected C++ document

Open a bounded Order projection, change a line's quantity, save it once, then
retry the exact command safely after a lost response. Case 003 owns this C++
application and the TF-063/TF-077 tutorials. It runs the complete original Order
model with public C++ 0.2.0/SQLite; it does not replace the separate Python Order
receipts or use an entity-ID token as a substitute for a business document.

## Prepare the pinned native consumer once

Use Linux x86_64 with Python 3.10+, Cargo, Git and system development headers.
The measured host is Ubuntu 22.04.5/glibc 2.35. Follow the official
[C++ toolchain setup](https://teaql.io/docs/languages/cpp/quick-start) for the
source-locked release installer: Clang 23.1.3, GCC/libstdc++ 16.2.0, CMake 4.4.4
and Ninja 1.13.2. Keep its `.tools/toolchains` directory for subsequent tasks;
this is compiler provisioning, not permission to substitute a source runtime.
Installation needs at least 16 GiB free; the runner requires 8 GiB free before
its disposable consumer. Install cargo-teaql 2.0.14 and Conan 2.35.0 in a dedicated
Python environment. Use the current
[TeaQL Agent Kit](https://github.com/teaql/teaql-agent-kit); the recorded helper
revision is `77093b5fb9113ef869a129ffc6e67c4765000864`.

Set these absolute paths in your shell, replacing each placeholder with the
already provisioned location. These are application-runner inputs, not TeaQL
runtime configuration variables:

| Input | Required value and behavior |
| --- | --- |
| `TEAQL_SKILL_DIR` | Agent Kit `skills/build-teaql-app`; `--skill-dir` overrides it; missing helper rejects |
| `CASE_CONAN` | Dedicated environment's `bin/conan`, exactly 2.35.0; required explicit `--conan` |
| `CASE_CONAN_HOME` | Compatible task-owned Conan cache with `version.txt` equal to 2.35.0 and `teaql` remote; required `--conan-home` |
| `CASE_TOOLCHAIN_ROOT` | Release checkout's `.tools/toolchains`, containing the four exact tool versions; required `--toolchain-root` |

Empty/nonexistent paths fail preflight rather than selecting a default cache or
source runtime. For a newly provisioned owned cache, configure the `teaql` remote
as `https://nexus.teaql.io/repository/conan-hosted/conan` using that compatible
executable and an owned working directory whose nearest `.conanrc` contains
`conan_home=/absolute/path/to/your/owned/cache`. Both that file and `CONAN_HOME`
must select the owned cache: `.conanrc` takes precedence over the environment.
Even `conan --version` may run cache migrations. The runner probes the executable
in its own empty home and own nearest `.conanrc` before accessing package data,
then creates a second owned workspace configuration for the explicit compatible
cache. Do not probe an ambient old Conan against a shared/default home.

The exact installed package is `teaql-cpp/0.2.0`, recipe revision
`3ce55b9c977b276de153c2bff21a06fa`, package ID
`16047f709f7eae972ee947284295db7356e030a9`, package revision
`70f89c0e6314d9891ff322131cf0e38a`. SQLite is 3.53.2, with complete revisions in
the case package-identity file. Conan may reuse those exact compatible binaries;
`--build=never` rejects a missing published binary. CMake `TEAQL_RUNTIME_MODE=release`
means installed-package lookup while `CMAKE_BUILD_TYPE=Debug` selects the native
profile. It does not mean a Release optimization build. All 338 installed
runtime files must match the recorded public package, and CMake must select that
same package directory. A local source candidate cannot pass these checks.

## Run the complete Order workflow

From this case directory, after setting the four setup paths above, execute:

```sh
python3 verify_cpp_documents.py --report .case-runs/cpp-documents-final.json --conan "$CASE_CONAN" --conan-home "$CASE_CONAN_HOME" --toolchain-root "$CASE_TOOLCHAIN_ROOT"
```

The runner protects existing report/evidence paths, restores flat owned files
through [the source map](cpp_document_source.json), captures/stamps actual host
provenance and evaluates [the complete model](cpp_document_model.xml) before
generation. The accepted diagnostic is **0 errors, 1 warning, 2 suggestions**:
nullable `customer_order.order_note` intentionally remains generic and optional
status UI decoration is irrelevant to this CLI. [The review](cpp_document_model_review.md)
retains the original decision. Changed diagnostics require review.

Generation uses public `cpp-app-console`/producer `20261203.115143`. The runner
reads the emitted application instructions, checks markers, requests query/write/
expression Assist for Customer Order and Order Item, then the seventeen used
fields. All thirteen generated SDK files and all 338 public installed runtime
files must match the pinned identities. Only the four handwritten application
files are copied into the editable console; generated domain sources are not
searched or changed. Three native scenarios and independent SQL checks then run.

## Install trusted context and document services once

[document_support.hpp](cpp_document_document_support.hpp) owns private directory/
key-ring setup and a governed Context-bound reference runtime. The CLI fixture
supplies a synthetic trusted principal, active root, purpose and current buyer
permission. A real host must derive these from authentication and application
policy, never from submitted document JSON. The current Context, permission and
root are checked for every command, including replay.

[document_service.hpp](cpp_document_document_service.hpp) implements the public
C++ document SPI as an application adapter. It does not install an optional
`SecureDocumentReferenceModule`. The same SQLite connection/transaction contains
the journal and generated audited Order changes. Within the held transaction,
reads use `scope.entity_data_service(...).fetch_entities<T>(...)` rather than
request execution that would lease the already held connection. The original
120-second failure is retained in dated evidence; no timeout gate was removed.

## Open selected values and protected metadata — TF-077

`open` reads a complete, bounded projection of at most ten live lines. The body
contains selected business fields and random row keys rather than physical IDs:

```cpp
names.push_back("item-" + random_name());
```

Each matching `DocumentEntitySnapshot` retains its internal identity/version,
allowed fields and mutation capabilities. A complete relation snapshot binds
line membership/order. The aggregate snapshot binds the model fingerprint,
business identity, scope and revisions. The real issuance call is:

```cpp
auto token = context_.issue_document_snapshot(snapshot.value(), lifetime);
```

These excerpts require the surrounding service; they are not standalone entry
points. AES-GCM protects snapshot metadata. The selected body remains plaintext
in a private document file and command journal. An opaque token is neither an
HTTP download URL nor whole-document/body encryption. Do not expose tokens,
keys, private payloads or the journal in diagnostics. The harness prints safe
outcome codes and creates private roots/files with modes 0700/0600.

## Edit only permitted values, then accept — TF-063

The fixture changes the notebook quantity from 2 to 4. Canonical signed-64-bit
decimal strings carry quantity, price, total and revision on this wire. Keep the
original token and row keys; submit only permitted quantity/note changes and
explicit `removedRowKeys`. The service rejects child insertion/reordering,
forged totals, arbitrary CRUD and status/payment transitions. It verifies
current authority, token scope, model fingerprint, versions, complete membership
and writable fields before mutation. The native boundary consumes metadata via:

```cpp
auto verified = ctx.consume_document_snapshot(
    request.submitted.document_token, request.expected_aggregate_type, request.purpose);
```

The business sequence produces independently checked outcomes:

| Operation | Actual persisted result |
| --- | --- |
| Initial open | Quantity 2, total 3850 minor units, revision 1 |
| Accepted quantity 4 | Recomputed total 6350, revision 2 |
| Exact command replay | Identical stored response, unchanged complete DB |
| Explicit pen removal | Total 5000, revision 3, pen physical version -2 |
| No-op command | Journal recorded; business revision unchanged |
| Stale snapshot/new command | Rejected, complete persisted state unchanged |

A command ID is not enough: replay checks actor and exact canonical request and
rechecks current permission. Reusing the original command after committed audit
failure or a synthetic lost response reconciles its actual result; a new command
or blind resave is different work. Forced failure after journal staging rolls
back journal and business state atomically. Two actual concurrent processes
produce one commit and one identical replay, with both children awaited.
`changed_entities` summarizes the aggregate; it is not a per-row durable message
or Outbox change log.

## Exercise boundaries and keep private evidence

The native scenarios contain 15 business, 37 boundary and 10 recovery/concurrency
commands. They reject expiry, wrong purpose/root/actor, revoked current
permission, altered/reordered/missing rows, protected-value tampering and malformed
input. Rotation tests retain/retire real keys. The application JSON parser rejects
duplicate decoded keys and invalid UTF-8 and caps input at 256000 bytes, depth32
and 4096 nodes. These are explicit application limits; ordinary `Json::parse`
folds duplicate keys and is not equivalent. No hostile HTTP/browser host is
qualified by a private CLI parser.

The independent SQLite verifier checks seven tables/all 46 columns in nine
retained states. Ordinary/optimized execution gives 18 positives and rejects 47
actual damaged copies twice, 94 negatives. Rejected commands compare complete
database state. Originals, damaged copies, private requests/key rings and full
diagnostics remain private beside the report. No private material is committed
into this case. A successful console ends with
`{"status": "PASS", "scratch_removed": true}` after the three scenarios and SQL
controls; temporary SDK/build outputs are removed after child processes exit.

## Verification and scope

The [current receipt](verification-2026-12-10.cpp-documents.json) and
[literal reader record](reader-cpp-documents-2026-12-10.json) refer to one final
execution, not two distinct runs. The imported historical
[original receipt](cpp_document_origin_receipt.json) keeps its original date/hash.
[Package identity](cpp_document_package_identity.json) distinguishes public
Conan binaries from an unreleased source candidate.

| Runtime | Qualification of this exact protected Order task |
| --- | --- |
| C++ 0.2.0 | Executed C++20/Linux x86_64/SQLite3.53.2/private CLI/application SPI adapter |
| Java | Not run by this case; no parity claim |
| Rust | Not run by this case; no parity claim |
| TypeScript | Not run by this case; server/browser unqualified here |
| Go | Not run by this case; no parity claim |
| Python | Separate Order tasks are verified; this document adapter is not qualified |
| .NET | Not run by this case; no parity claim |
| Swift | Not run by this case; no parity claim |

Real authentication/transport, cloud/KMS, encryption of selected business fields
or journal bodies, cross-provider transactions, power-loss durability, production
server hosting, TFP endpoints and exporters remain outside this qualification.
The historical seven-runtime receipts are unchanged; published C++ failures
in other tasks remain failures.
