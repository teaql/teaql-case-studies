# Build and run the School task in Java

Save a complete School, load its stored values, correct its address with an
audit reason, and read it back in a new JVM. This example uses the original
School model with Platform, constant SchoolType, all business fields and managed
timestamps. It uses published Java 6.4.0 packages, not the unreleased committed-
change candidates from Case004.

The fixture includes a second School under another Platform so you can inspect
the effect of an explicit Platform predicate. **That predicate does not
authenticate a caller or establish a role/tenant authorization system.** This
is a local native application; TFP client/endpoint and HTTP authentication need
their own verified assembly.

## Prepare one owned environment

The tested host is Linux x86-64 with Python 3.10.12, JDK 25.0.2, Maven 3.9.11,
`cargo-teaql` 2.0.14, SQLite JDBC 3.53.2.1 and HikariCP 6.3.0. The emitted Maven
projects target Java 21; this receipt verifies the exact JDK 25 consumer above,
not every JDK or host. See [java-release-lock.json](java-release-lock.json) for
the public release tag and artifact hashes.

Start in this repository's root, with the TeaQL client installed through the
[Agent Kit](https://github.com/teaql/teaql-agent-kit). Use the same shell for all
Bash blocks. The model is already saved before the first TeaQL operation.

```bash
set -euo pipefail
CASE_ROOT="$(pwd)/002-school-developer-journey"
CASE_AREA="${CASE_AREA:-$(pwd)/.case-runs/002-java-school}"
CASE_RUN="${CASE_RUN:-$CASE_AREA/run-001}"
CASE_JAVA_HOME="${CASE_JAVA_HOME:-$(dirname "$(dirname "$(readlink -f "$(command -v java)")")")}"
CASE_MAVEN="$CASE_AREA/tools/apache-maven-3.9.11/bin/mvn"
CASE_M2="$CASE_AREA/maven-public"
CASE_SKILL="$CASE_AREA/agent-kit/skills/build-teaql-app"
test -f "$CASE_ROOT/model.xml"
mkdir -p "$CASE_AREA"
df -h "$CASE_AREA" /tmp
"$CASE_JAVA_HOME/bin/java" --version
cargo-teaql --version
```

Allow at least 2 GiB free space plus dependency downloads. Choose a new owned
`CASE_AREA` for the first run. Keep source, fixtures, databases and receipts;
the runner reaps its child processes and removes only its registered disposable
build/consumer directory. Stable tools, the public Maven store and Kit checkout
remain available for another business replay.

Fetch the committed Kit used by this receipt and bootstrap checksum-locked
Maven from the official Apache archive:

```bash
git clone --no-checkout https://github.com/teaql/teaql-agent-kit.git "$CASE_AREA/agent-kit"
git -C "$CASE_AREA/agent-kit" checkout --detach 77093b5fb9113ef869a129ffc6e67c4765000864
python3 "$CASE_ROOT/bootstrap_java_maven.py" \
  --cache "$CASE_AREA/tools" --report "$CASE_AREA/maven.json"
```

Generation uses the public cross-language CLI; Maven builds the emitted
workspace. The preparation script selects explicit public repositories and
owned Maven settings/store, so a source checkout or ambient Maven configuration
cannot silently become a released-runtime override.

## Evaluate, generate and discover

```bash
python3 "$CASE_ROOT/discover_java_school.py" --skill-dir "$CASE_SKILL" \
  --output "$CASE_RUN/discovery"
```

This evaluates the complete model before public `java-app-console` generation,
records the actual service versions, reads the application instructions and
requests current entity/action Assist followed by the used fields. The retained
run has zero errors, warnings and suggestions. Each operation freshly captures
and stamps the actual caller while preserving the model UUID. No generated
library implementation is searched for API discovery or edited.

Read `discovery/generated-instructions.json`, `evaluate.stdout`, the Write and
Expression Assist, and the field-specific responses under `CASE_RUN`. Keep
discovery and verification in the same actual caller/session/turn. If that
identity changes, use a fresh discovery directory rather than copying an older
actor declaration.

## Run the complete application

```bash
python3 "$CASE_ROOT/verify_java_school.py" \
  --discovery "$CASE_RUN/discovery" --skill-dir "$CASE_SKILL" \
  --maven "$CASE_MAVEN" --cache "$CASE_M2" --java-home "$CASE_JAVA_HOME" \
  --report "$CASE_RUN/verification.json"
```

The runner first builds the generated core and application unchanged. It then
compiles [SchoolNativeApp.java](SchoolNativeApp.java), resolves application
dependencies online and matches all nine selected TeaQL JARs to the public
release bytes. It adds the published endpoint dependency only to the editable
application POM; installing that dependency grants no TFP qualification. Both
final core and application builds run **offline**. The generated library's
27 original files must stay unchanged through every build and native process.

One-time setup in `Owner` constructs the JDBC pool, SQLite provider, metadata,
persistent ID allocator and generated module. It installs an application audit
observer and a trusted local operator tag in the context. Schema readiness
creates a bootstrap Platform and the two SchoolType constants; the application
then creates two explicit Platforms and their Schools. Thus the retained SQL
contains three Platform rows, two constant rows and two School rows.

Business creation uses the exact Write Assist methods: `Q.schools()` creates an
entity through the trusted context, updaters populate every required field,
`updateSchoolTypeToPrimary()` selects the generated constant, and a non-empty
audit reason records why the entity is saved. A current row is loaded completely
before modification:

```java
var rows = Q.schools().withIdIs(id).filterByPlatform(platform)
    .selectPlatform().selectSchoolType().limit(2)
    .comment("Load the complete School within its trusted platform")
    .purpose("Preserve all business fields and optimistic version")
    .executeForList(owner.context);
```

The address correction uses the loaded entity's original version:

```java
entity.updateAddress(fixture.path("schools").get(0).path("updated_address").asText());
entity.auditAs("Correct the authorized School address after review").save(owner.context);
```

The first School moves from `12 River Road, Springfield` at version 1 to
`18 River Road, Springfield` at version 2. The second remains at
`34 Harbor Road, Springfield`, version 1, under its original Platform. Typed
`E.school(entity)` expressions read the actual loaded values; a missing field
is not silently replaced with a default. Each native process closes its runtime
then its owned pool, including ordinary readback processes.

Inspect the compact result:

```bash
python3 - "$CASE_RUN/verification.json" <<'PY'
import json, sys
r = json.load(open(sys.argv[1]))
for key in ('status', 'profile', 'published_runtime_version', 'generated_sdk_files',
            'native_business_processes', 'independent_positive_sql_processes',
            'damaged_databases_retained', 'independent_rejections', 'final_versions'):
    print(f'{key}={r[key]}')
PY
```

Captured output from the verified task:

```text
status=PASS
profile=java-school
published_runtime_version=6.4.0
generated_sdk_files=27
native_business_processes=4
independent_positive_sql_processes=10
damaged_databases_retained=9
independent_rejections=18
final_versions=[2, 1]
```

## Read the evidence and limits

`verification.evidence/native.evidence` retains native stdout/stderr, the
database, identities and independent SQL results after each phase. Ordinary
reads must preserve the complete stored state and database bytes. The update
may change only the first School's address, version and update time. Bootstrap
audit events retain their system actor/category; business events retain the
trusted local operator tag. Diagnostic intent text does not authenticate that
operator.

The independent SQL oracle checks all four tables, complete row values,
relations, physical types, constant Decimal text, managed timestamps and ID
allocator state. It runs normally and with `python -O`; nine retained damaged
copies exercise capacity, Platform, address, version, constant, allocator,
Schema, timestamp spelling and precision failures. The original POM namespace
and Python 3.10 timestamp-parser failures remain in
[development001](development-java-school-001.json) and
[development002](development-java-school-002.json), with exact small source
snapshots. Their correction does not change the runtime packages, model or
generated library.

The [dated native receipt](verification-2026-12-10.java-school.json) and
[literal-reader binding](reader-java-school-2026-12-10.json) identify the exact
versions and commands. This case does not establish HTTP/TFP endpoints,
authentication, role-based row authorization, browser support, another provider
or runtime, or durable change delivery. Those require their own examples and
receipts.
