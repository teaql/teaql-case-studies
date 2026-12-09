# Persist two School attachments with an explicit local file provider

This complete School derivative uses the public C++ 0.2.0 Linux/SQLite package
and public generator 20261203.115143. It retains the original Platform,
SchoolTypes, relationships and School scalars. Two additional nullable string
fields carry application-owned logical object keys. Their audit presentation is
masked by `_audit_mask_fields="contract_key,cover_key"`.

This is an application adapter for the public `ObjectStorageProvider` SPI. It
does not install an optional generated BlobReferenceModule, parse uploaded file
formats, issue HTTP URLs, encrypt stored files or connect to cloud storage.
The hardcoded principal/root checks are synthetic application policy fixtures,
not an authentication service. Assign real principals from trusted application
authentication before using any analogous production policy.

## Evaluate and generate before building

Use the pinned Agent Kit provenance helper and the compatible compiler/Conan
profile in the C++ Quick Start. `TEAQL_SKILL_DIR` must identify that Kit's
`skills/build-teaql-app` directory. Keep the compatible Conan cache in
`CONAN_HOME`. Start in a new consumer directory with this source in `source/`:

```bash
mkdir models
cp source/model.xml models/main.xml
model_call() {
  python3 "$TEAQL_SKILL_DIR/scripts/model_provenance.py" stamp --input "$PWD/models"
  cargo teaql --input "$PWD/models" --endpoint-prefix https://api.teaql.io/latest/ "$@"
}
model_call evaluate > evaluation.md
cat evaluation.md
```

The qualified report has zero errors, two reviewed KSML-BUSINESS-002 warnings
for intentionally generic nullable string keys, and zero suggestions. Stop and
review changed diagnostics. These fields deliberately carry opaque provider
keys, so a typical display value is not substituted into their type declaration.

```bash
model_call cpp-app-console --output "$PWD/workspace"
(cd workspace && cat AGENTS.md cpp_app_console/AGENTS.md cpp_lib_core/AGENTS.md && python3 tools/context_markers.py --check)
for action in query write expression; do
  model_call "cpp-assist-$action/school" > "assist-$action.md"
done
for field in id version platform school_type name address established_date student_capacity active contract_key cover_key; do
  model_call "cpp-assist-query/school.$field" > "field-$field.md"
done
```

Read these instructions and the returned Assist before copying handwritten
application code. Do not inspect or edit emitted domain implementation. Required
file-sample fields such as `contract="contract.pdf"` belong to a separate
qualified model; do not substitute this model and claim their nullability.

## Build the application and independent controls

```bash
cp source/main.cpp source/file_store.hpp source/provider-controls.cpp source/lifetime-controls.cpp workspace/cpp_app_console/src/
cat source/app-targets.cmake >> workspace/cpp_app_console/CMakeLists.txt
cd workspace
conan install . -r teaql --build=never -pr:h profiles/linux-x86_64-clang23-debug -pr:b profiles/linux-x86_64-clang23-debug -of build/conan --format=json > conan-graph.json
cmake -S . -B build -G Ninja -DCMAKE_TOOLCHAIN_FILE=conan/conan_toolchain.cmake -DCMAKE_BUILD_TYPE=Debug -DTEAQL_RUNTIME_MODE=release -DTEAQL_RUNTIME_SOURCE=
cmake --build build --parallel 2
ctest --test-dir build --output-on-failure --no-tests=error
cd ..
python3 source/verify.py workspace/build/cpp_app_console/teaql_console workspace/build/cpp_app_console/teaql_storage_controls workspace/build/cpp_app_console/teaql_copy_controls verification
```

The verifier refuses to overwrite previous output. Preserve failure output,
models, all databases and input files before any repair. Check the actual Conan
recipe/package revisions and all thirteen emitted SDK files against the cohort
identity receipt; package availability alone is not behavioral verification.
The application CMake extension adds two handwritten control executables and
does not change the domain library. Append it only once in a fresh workspace.

## Follow the real business sequence

1. `seed` uploads the actual synthetic one-page PDF and PNG, then audited-saves
   their stable logical keys with the original complete School state, version 1.
2. `replace` uploads PDF 2 and saves its key, version 2. An independently loaded
   stale request uses another UserContext; its save returns
   `OptimisticLockConflict`. Only its confirmed-unused upload is compensated.
3. `clear` writes the cover field to SQL NULL, version 3, then explicitly deletes
   that unreferenced object's bytes. Unchanged contract bytes remain readable.
4. `audit-failure` uploads PDF 3, then deliberately fails the safe audit sink.
   `AuditAfterCommit` means the School update committed at version 4. The
   application reloads and retains the referenced PDF instead of blindly
   deleting it or retrying the save.
5. `cleanup-old` confirms the current key and explicitly removes the two older
   PDF objects. This does not save School or increment version 4 again.

Every stage has an independent configure-only native read process. The verifier
retains stage-specific business/catalog SQLite backups and physical object
copies before legitimate later deletion. Read-only Python checks every column,
exact schema, nullability, SQLite storage class, constants, ID floors, metadata,
private object modes, object inventory and actual bytes against the input
fixtures. Ordinary and optimized Python must agree. Forty-six retained damaged
copies exercise ninety-two rejections, including same-size byte corruption.

`provider-controls.cpp` tests pending streams, exact declared length, upstream
errors, the adapter's 1 MiB limit, CreateOnly/Replace, bounded reads, current
actor/root/key checks before catalog access, revocation on resume, cancellation
and Context shutdown. Its tracked adapter descriptors must balance. The core
PutOptions maximum is a different 5 GiB value; the fixture's smaller limit is
application policy. The local read URL implementation explicitly returns
`Unsupported`. Metadata/MIME strings are declarations, not content validation.

`lifetime-controls.cpp` stages changes without saving. Same-Context model
copies share pending intent; their nullable per-instance E values can differ.
Use `changedContractKey()` to inspect staged intent. Copying with an explicit
destination Context makes the ledger independent. A fresh request and unchanged
SQLite bytes independently establish that staging alone did not persist edits.

## Boundaries of this filesystem fixture

The provider owns a private local directory, opaque `mkstemp` filenames and a
SQLite catalog. Keys are never used as physical paths. It closes/quiesces native
resources on terminal paths. A known conflict can compensate a known-unused
upload. Ambiguous commits require reconciliation; this fixture conservatively
keeps data if catalog commit outcome is uncertain. Catalog commit and filesystem
unlink are separate operations. Power-loss durability, crash recovery,
concurrent multi-process policy changes, cleanup retry queues, hostile directory
replacement, format inspection, encryption and remote authorization are not
qualified by this run.

The synthetic input fixtures contain no user documents. Offline `pdfinfo` and
`file` observations establish their fixture identity only. Never print real
documents, object keys or URL credentials in production diagnostics. The
retained default storage observer observations cover operation/comment/trace/
outcome/elapsed fields; they do not prove every application sink is safe.
