# Upload and replace School attachments with a local C++ provider

Attach a synthetic contract PDF and cover PNG to a School, replace the contract,
clear the cover, and keep the correct bytes when audit delivery fails after a
committed save. This is a separately verified C++20/Linux/SQLite task in Case 002.
It uses public TeaQL C++ 0.2.0 and producer `20261203.115143`, not the Python
School application's verification. TF-062 and the native C++ profile lesson
TF-088 share this application.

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

## Run the complete School task

From this case directory, after setting the four paths above, execute:

```sh
python3 verify_cpp_attachments.py --report .case-runs/cpp-attachments-final.json --conan "$CASE_CONAN" --conan-home "$CASE_CONAN_HOME" --toolchain-root "$CASE_TOOLCHAIN_ROOT"
```

Use a new report path for every run. The runner refuses an existing report or
sibling evidence directory. It restores the original application layout from
[the flat source map](cpp_attachment_source.json) into an owned temporary
consumer. The [complete model](cpp_attachment_model.xml) retains Platform,
School Type constants, School relations and scalars, with two nullable string
keys. Fresh host provenance is captured and stamped before every model-aware
operation. Evaluation must produce **0 errors, 2 warnings, 0 suggestions**:
`school.contract_key` and `school.cover_key` intentionally carry generic opaque
provider keys. Changed diagnostics stop the task for review.

The runner generates the advertised `cpp-app-console`, reads its application
instructions, checks context markers, requests School query/write/expression
Assist and then the eleven fields actually used. No generated implementation
is searched or edited. All thirteen SDK files must match the public producer's
recorded bytes before and after native execution. Only the handwritten console
and two independent control executables are added to the editable application.

At trusted startup, [file_store.hpp](cpp_attachment_file_store.hpp) supplies an
application-owned `ObjectStorageProvider` backed by a private directory and
SQLite catalog. The Context installs that provider and the generated module;
[main.cpp](cpp_attachment_main.cpp) performs business work with that Context.
Keys are logical names, never direct filesystem paths. The synthetic principal
and root checks are policy fixtures, not user authentication.

## Upload bytes, then save a reference

The `upload` helper reads bounded fixture bytes, constructs typed `PutOptions`
with their exact declared length and `WriteMode::CreateOnly`, adds the declared
MIME type and synthetic metadata, then awaits the real storage operation:

```cpp
const auto& result = storage.put_bytes(object_key, bytes, options.value()).wait();
```

This excerpt requires the surrounding `upload` function. A successful put is
not a School mutation. The application assigns the returned logical keys to the
School and performs an audited save with a non-empty reason. Bounded reads have
explicit comment/purpose. `seed` persists version 1 and independently reopens
both actual PDF/PNG objects. MIME strings are declarations; this adapter does
not validate file formats or install an optional BlobReferenceModule.

## Replace, clear and reconcile

| Actual stage | Stored School outcome | Object action |
| --- | --- | --- |
| `seed` | Version 1, first contract and cover keys | Both real fixtures uploaded/read back |
| `replace` | Version 2, second contract key | Stale Context save returns `OptimisticLockConflict`; only its known-unused upload is compensated |
| `clear` | Version 3, SQL NULL cover key | Referenced cover cleared before explicit object deletion |
| `audit-failure` | Version 4, third contract key | `AuditAfterCommit`; new read proves commit, so retain the referenced upload |
| `cleanup-old` | Still version 4 | Remove two confirmed old contracts without another School save |

The clear operation stages actual nullable intent:

```cpp
edited.updateCoverKey(std::nullopt);
```

The surrounding application then calls `AuditedSaveExt<School>::save` with its
reason, awaits completion and deletes bytes only after successful persistence.
Staging alone is not a save. Same-Context copies share pending intent while an
explicit destination Context receives an independent ledger; the separate
[lifetime control](cpp_attachment_lifetime_controls.cpp) checks this without
mutating the database.

On the deliberately failing audit sink, the save returns an error classified
as `RuntimeError::Kind::AuditAfterCommit`. It has already persisted version 4.
The application reloads instead of blindly retrying or deleting the new upload.
A known pre-commit optimistic conflict and an ambiguous/committed outcome need
different compensation. File unlink and catalog commit are separate operations;
this fixture conservatively retains data when catalog outcome is uncertain.

## Read the observed outcome

The complete native run checks 12 commands, five independent process readbacks,
20 read-only SQL/file checks and 90 provider boundaries. The tracked storage
handles open/close 16/16 with no active handles or cleanup failure. Forty-six
retained damaged database/object copies must fail in ordinary and optimized
Python, giving 92 explicit negative executions. The checker compares every
business value, exact SQLite types/NULL, constants, allocator state, object
inventory, private modes and actual bytes, including same-size corruption.
[The provider controls](cpp_attachment_provider_controls.cpp) cover pending
streams, length mismatch, upstream errors, 1 MiB application limit, actor/root
checks, resume revocation, cancellation and shutdown. The core PutOptions maximum
is a distinct 5 GiB value. The local provider's read-URL operation returns
`Unsupported`; no HTTP URL is shown as working.

Successful console output includes `PASS attachment-native-workflow` and ends
with `{"status": "PASS", "scratch_removed": true}`. Full diagnostics and original
exit codes remain beside the chosen report; the original and damaged databases,
objects, fixtures and model submissions are retained. The temporary SDK/build
consumer is removed after its children finish, on success or failure.

## Verification and capability scope

See the [current receipt](verification-2026-12-10.cpp-attachments.json) and
[literal reader record](reader-cpp-attachments-2026-12-10.json). They identify one
final execution, not two distinct native runs. The earlier original receipt in
[the import](cpp_attachment_origin_receipt.json) retains its original date/hash.
The source map pins committed companion sources; this case owns the tutorial,
application, fixtures and runner. Neither receipt qualifies existing-database
migration, power-loss durability, hostile directory replacement, remote/cloud
storage, content inspection, encryption or a cleanup retry queue.

| Runtime | Qualification of this exact attachment application |
| --- | --- |
| C++ 0.2.0 | Executed C++20/Linux x86_64/SQLite 3.53.2/local application provider |
| Java | Not run by this case; no parity claim |
| Rust | Not run by this case; no parity claim |
| TypeScript | Not run by this case; browser/server unqualified here |
| Go | Not run by this case; no parity claim |
| Python | Other School tasks have separate receipts; this provider task is not qualified |
| .NET | Not run by this case; no parity claim |
| Swift | Not run by this case; no parity claim |

The historical seven-runtime School/Order receipts and current C++ experimental
profile remain separate. A passing attachment task does not repair the published
C++ cold-page or guarded-write failures recorded in the official compatibility
page, nor qualify TFP endpoints or exporters.
