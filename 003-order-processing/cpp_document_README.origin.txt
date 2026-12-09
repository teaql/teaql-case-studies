# Private local Order document commands

This Linux example opens an authorized Order projection, edits a quantity, saves
through generated audited mutations, removes a child explicitly, and reconciles
an exact command after retry. It implements the public C++ document/reference
SPI in application code. It does not demonstrate an optional secure-document
module, an HTTP endpoint, browser authentication or encryption of business fields.

Verified on 2026-12-04 with public `teaql-cpp/0.2.0`, generator
`20261203.115143`, CLI 2.0.14, Clang 23.1.3, Conan 2.35 and SQLite 3.53.2.
The independent checker used Python 3.13.18 / SQLite 3.54.1. The exact public
Conan revisions, CMake selection, commands and failures are in the accompanying
`2026-12-04-secure-document` evidence cohort. This does not qualify other hosts
or providers and does not replace the historical seven-runtime receipts.

## Build the complete original Order model

Activate the pinned Linux toolchain and cache from the website C++ Quick Start.
Use a new workspace and record disposable `workspace/build` and
`workspace/domain.zip` paths before generation. Keep models, diagnostics, SDK,
private databases and failure fixtures. Check available space before building.
Set `TEAQL_SKILL_DIR` to the pinned Agent Kit's `skills/build-teaql-app` directory.
From a parent directory containing this example as `secure-document`:

```bash
mkdir -p models
cp secure-document/model.xml models/main.xml
python3 "$TEAQL_SKILL_DIR/scripts/model_provenance.py" stamp --input models
cargo teaql --input models --endpoint-prefix https://api.teaql.io/latest/ evaluate
# Review the complete Markdown diagnostic before generation.
python3 "$TEAQL_SKILL_DIR/scripts/model_provenance.py" stamp --input models
cargo teaql --input models --endpoint-prefix https://api.teaql.io/latest/ cpp-app-console --output workspace
```

Read all generated application instructions, check markers, and request
entity/action Assist followed by the fields actually used. Keep emitted library
files unchanged. The accepted original model has zero errors, one reviewed
nullable-note warning and two UI suggestions; its terminal consumer has no UI.
`model-review.md` retains the decision and original diagnostics.

The following application files are handwritten; copy only these files:

```bash
cp secure-document/main.cpp secure-document/document_support.hpp \
  secure-document/document_service.hpp secure-document/strict_json.hpp \
  workspace/cpp_app_console/src/
cd workspace
python3 tools/context_markers.py --check
conan install . -r teaql --build=never \
  -pr:h profiles/linux-x86_64-clang23-debug \
  -pr:b profiles/linux-x86_64-clang23-debug -of build/conan
cmake -S . -B build -G Ninja \
  -DCMAKE_TOOLCHAIN_FILE=conan/conan_toolchain.cmake \
  -DCMAKE_BUILD_TYPE=Debug -DTEAQL_RUNTIME_MODE=release -DTEAQL_RUNTIME_SOURCE=
cmake --build build --parallel 2
ctest --test-dir build --output-on-failure
cd ..
```

## Run without exposing credentials

Use a new private root for each run. The harness creates it with mode 0700,
creates keys and document files with mode 0600, and refuses an existing scenario
directory. It prints outcome codes only. Never publish the private root, token
files, raw command journal, databases or corruption copies. The harness's
`private-root` is an explicit destination; it is not an HTTP authentication flow.

```bash
python3 secure-document/verify.py \
  --binary workspace/build/cpp_app_console/teaql_console \
  --private-root private-run --output evidence-run --scenario business
python3 secure-document/verify.py \
  --binary workspace/build/cpp_app_console/teaql_console \
  --private-root private-run --output evidence-run --scenario boundaries
python3 secure-document/verify.py \
  --binary workspace/build/cpp_app_console/teaql_console \
  --private-root private-run --output evidence-run --scenario recovery
python3 secure-document/verify_database_controls.py \
  --private-root private-run --output evidence-run
```

The verified harness records 15 business, 37 boundary and 10 recovery/concurrency
native commands. One concurrent command commits once and its peer replays the
same response. The independent verifier checks seven tables and all 46 columns
in nine retained database states, then rejects 47 corruption copies in ordinary
and optimized Python. It never prints private payloads. Repeat runs are evidence
of reproducibility, not additional distinct cases.

## Application boundary and limits

The host supplies a synthetic trusted actor and active domain root. The local
permission table restricts that actor to a buyer. Real authentication, protected
transport, private directory provisioning and external key management remain the
embedding application's responsibility. AES-GCM protects snapshot metadata;
the selected business body remains plaintext in the private document file and
SQLite command journal. Tokens must remain private even when error codes are safe.

`open` reads a bounded complete projection of at most ten live lines. `accept`
validates the current actor/root/permission, token, model fingerprint, protected
versions, complete row membership and writable fields. Quantities, prices, totals
and revisions use canonical signed 64-bit decimal strings on this wire. Only
quantity, nullable note and explicit child removal are writable; no child create,
reorder, payment/status transition or arbitrary CRUD is provided. The returned
`changed_entities` is an aggregate summary, not a per-row change log.

The per-Context service retains its original mutable execution Context and checks
callback identity; it does not cast away `const`. Within a framework transaction,
reads use `scope.entity_data_service(...).fetch_entities<T>(...)`. Ordinary
request execution would try to lease the already held connection: the original
120-second failure is retained. Results are consumed before Context destruction.

The command journal and audited save use the same native SQLite connection and
transaction. An exact command replay still rechecks current authorization. A
no-op records its command without advancing the business version. Committed audit
failure and a synthetic lost response require retrying the original command;
using a new command or blindly repeating a mutation is not equivalent.

The strict application JSON boundary rejects duplicate decoded keys, invalid
UTF-8 and malformed syntax, and limits input to 256,000 bytes, depth 32 and 4,096
nodes. This is an application policy; ordinary `Json::parse` folds duplicate keys.
The old failing duplicate-key request and its database are retained privately.
Private file I/O failures use a generic configuration error. This CLI is not a
production server, power-loss test, cross-provider transaction proof or global
nonce-collision qualification.
