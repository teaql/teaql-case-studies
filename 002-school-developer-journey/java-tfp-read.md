# Read an authorized School through a real TFP endpoint

A local Python client requests a School from a Java HTTP application backed by
SQLite. Two synthetic readers share the `reader` role but belong to different
Platforms. Requesting the same School ID with the other reader's credential
returns no rows. A role check alone would not establish that row boundary.

This is an application-owned **read-only loopback assembly**, using published
Python 0.7.0 and Java 6.4.0. The Java endpoint handler translates canonical TFP
queries and appends the trusted Platform predicate. The application owns HTTP,
credential lookup, role checks, approved purpose, field and page limits, safe
serialization and errors. The Python package supplies the client; installing it
does not start a server. Native local queries do not start one either.

## Prepare the exact environment

Start in the Case Studies repository root with Python 3.10.12, JDK 25.0.2 and
`cargo-teaql` 2.0.14 installed through the
[Agent Kit](https://github.com/teaql/teaql-agent-kit). Generation targets Java 21;
this example tests the exact JDK 25 consumer, Linux x86-64, SQLite JDBC 3.53.2.1
and HikariCP 6.3.0. It does not qualify every Java host. Maven 3.9.11 is downloaded
with the committed official checksum. Keep at least 2 GiB free plus downloads.

Use one shell for all blocks and a fresh owned area on the first run:

```bash
set -euo pipefail
CASE_ROOT="$(pwd)/002-school-developer-journey"
CASE_AREA="${CASE_AREA:-$(pwd)/.case-runs/002-java-tfp-read}"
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

Fetch the exact Kit and checksum-locked Maven:

```bash
git clone --no-checkout https://github.com/teaql/teaql-agent-kit.git "$CASE_AREA/agent-kit"
git -C "$CASE_AREA/agent-kit" checkout --detach 77093b5fb9113ef869a129ffc6e67c4765000864
python3 "$CASE_ROOT/bootstrap_java_maven.py" \
  --cache "$CASE_AREA/tools" --report "$CASE_AREA/maven.json"
```

The [Java lock](java-release-lock.json) identifies all nine public TeaQL JARs.
The [Python lock](tfp-python-release-lock.json) identifies the public PyPI wheel,
its complete 96-file namespace manifest and the Java provider bytes. The runner
compares every installed TeaQL namespace file with the locked public wheel;
a source checkout cannot substitute for the public package.

## Evaluate and discover before assembly

```bash
python3 "$CASE_ROOT/discover_java_school.py" --skill-dir "$CASE_SKILL" \
  --output "$CASE_RUN/discovery"
```

This preserves the original complete School model and UUID, evaluates it,
generates the advertised public console workspace and requests entity/action,
then used-field Assist. Read `generated-instructions.json` and the retained
Assist responses before changing application business code. All 27 generated
library files remain unchanged. Keep discovery and execution in the same actual
caller/session/turn; a new caller needs fresh discovery rather than an old actor
stamp. The application-owned endpoint uses the public framework interfaces,
not methods guessed by searching the generated library.

## Run the complete client, endpoint and database task

```bash
python3 "$CASE_ROOT/verify_java_school_tfp.py" \
  --discovery "$CASE_RUN/discovery" --skill-dir "$CASE_SKILL" \
  --maven "$CASE_MAVEN" --cache "$CASE_M2" --java-home "$CASE_JAVA_HOME" \
  --report "$CASE_RUN/verification.json"
```

The runner first builds the generated workspace unchanged, resolves application
dependencies online and checks exact runtime/provider bytes. Both final core
and application builds run offline. It installs the pinned public Python client
in an owned disposable environment, seeds the full native School fixture, starts
a separate Java JVM on an ephemeral `127.0.0.1` port and makes real HTTP requests.
There is no mock transport or fake query provider.

The fixture has two explicit Platforms and their Schools, plus the schema
bootstrap root and two SchoolType constants. Credentials are random synthetic
test values written only to the private local evidence directory. The server
maps each credential to an actor, role and Platform. Neither the client body nor
its diagnostic comment can assign trusted identity or Platform scope.

For your own application, keep this one-time transport/principal assembly
separate from feature code. [SchoolTfpReadEndpointApp.java](SchoolTfpReadEndpointApp.java)
creates a new trusted context for each request and calls the public
`TfpEndpointHandler` with `TrustedFederalContext`. Its policy permits School
reads, `id/version/name/address`, a maximum of two rows and one approved purpose.
It serializes only the approved selected scalar fields. It exposes no mutation
route. Production identity, token expiry and TLS require their own assembly and
verification; these static loopback test principals are not a production IdP.

The business request in [school_tfp_client.py](school_tfp_client.py) uses the
public client API:

Inside the fixture's query helper, `base`, `tokens`, `actor` and `school` come
from the running server and private test principals:

```python
FIELDS = ['id', 'version', 'name', 'address']
PURPOSE = 'View the authorized School profile'
client = TeaQLFederalClient(base, header_provider=lambda: {'Authorization': 'Bearer ' + tokens[actor]})
try:
    rows = await client.execute_query(FederalQuery(entity='School',
        filter_condition=None if school is None else {'id': {'$eq': school}}, limit=2,
        select_items=FIELDS, comment='Load the School through the verified read boundary', purpose=PURPOSE))
finally:
    await client.aclose()
```

The `$eq` spelling is canonical wire syntax; it is not a generated local method.
The executed helper additionally checks IDs, selected values and database bytes
rather than treating a successful HTTP status as a correct business result.

## Inspect results and denied operations

```bash
python3 - "$CASE_RUN/verification.json" <<'PY'
import json, sys
r = json.load(open(sys.argv[1]))
for key in ('status', 'profile', 'published_java_version', 'published_python_version',
            'generated_sdk_files', 'actual_http_scenarios', 'positive_client_queries',
            'denied_http_requests', 'independent_sql_processes', 'native_scratch_removed'):
    print(f'{key}={r[key]}')
PY
```

The task requires seven actual successful client queries: each reader's own ID,
the other reader's ID, an unfiltered but scoped request, and a legitimate read
after denials. Both cross-Platform ID requests return an empty result. Returned
names, addresses, IDs, versions and selected-field shape match the seeded data.

Seventeen actual HTTP rejections cover missing/unknown credentials, a denied
role, hidden field, other entity, page size and integer overflow, blank comment,
unapproved purpose, forged trusted Platform/actor, unknown protocol property,
duplicate JSON fields, oversized body, query string, wrong method and a mutation
route. They must return HTTP 400/401 with only a fixed safe code/message shape.
A rejected mutation route does not qualify the public handler's mutation path.

Four independent SQL processes check all stored rows/types normally and under
`python -O`, before and after the requests. Every read/rejection also checks the
original database hash. No mutation audit is emitted. Trusted actor observations
come from the server's private principal map; captured stdout/stderr and error
responses must contain none of the synthetic bearer credentials.

The runner stops and reaps the server, waits for its owned HTTP workers, closes
the runtime/pool and removes only its registered build/venv/download scratch.
It retains the original database, private credentials, model/SDK identities and
complete diagnostics locally. Treat the evidence directory as private; do not
commit its credential file or raw request payloads.

## Qualification and retained failures

The [dated execution](verification-2026-12-10.java-tfp-read.json) and
[literal-reader record](reader-java-tfp-read-2026-12-10.json) bind the exact task.
[Development001](development-java-school-tfp-001.json) retains the original
application error-classification failure and its small source archive.
[Development002](development-java-school-tfp-002.json) retains the release-checker's
incorrect file-count assumption; the corrected check uses exact public wheel
identity and keeps every per-file comparison.

This qualifies only the described read-only Python-client/Java-endpoint/SQLite
assembly on Linux. It does not qualify TFP mutations, arbitrary HTTP deployment,
browser clients, another runtime/provider, production authentication, transport
security, durable messaging, masking or encryption. Historical runtime receipts
and the separate Java native task retain their own scopes.
