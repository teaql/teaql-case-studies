# Deliver committed Order changes with a Java/SQLite source preview

An Order can commit while its consumer is unavailable. This example saves the
business graph and durable change facts together, then delivers those facts to
a separate JVM. You will interrupt the publisher after the receiver commits,
restart it, and initialize another receiver from a snapshot followed by new changes.

**Source preview, not a published-package tutorial.** The public Java 6.4.0
attempt fails to capture this complete model's `LocalDateTime` fields. Keep those
fields: this example uses the separately pinned runtime and generator source
candidates in [java-source-lock.json](java-source-lock.json). Neither candidate
is released or deployed by this case. The [original failure](development-java-capture.json)
and [development findings](development-java-capture.md) remain available.

## Prepare the tools once

Use Linux x86-64, Python 3.10 or later, Git, `cargo-teaql` 2.0.14, a JDK 17 source
builder and JDK 25.0.2 consumer. These versions describe the tested host, not
broader compatibility. The commands below use the installed Linux JDK 17 path
and resolve the consumer JDK from `java` on PATH. Set the two `CASE_*_JAVA_HOME`
variables before starting if your installation differs. Obtain the TeaQL client
through the [Agent Kit](https://github.com/teaql/teaql-agent-kit); the runner
rejects a different client version. No obsolete TeaQL Maven generation plugin
is used.

Start in this repository's root. Run every Bash block in the same shell under
your actual agent session; the provenance helper discovers that session, rather
than inventing an actor. Other hosts with unavailable identity record `unknown`;
they do not inherit the execution identity in this receipt.
Keep discovery and verification in the same actual caller turn. If the session,
turn or actor changes, repeat discovery into a new directory and use that path
for verification; the native runner rejects stale identity.

```bash
set -euo pipefail
CASE_ROOT="$(pwd)/004-order-change-delivery"
CASE_AREA="${CASE_AREA:-$(pwd)/.case-runs/004-java-source-preview}"
CASE_RUN="${CASE_RUN:-$CASE_AREA/task-001}"
CASE_BUILD_JAVA_HOME="${CASE_BUILD_JAVA_HOME:-/usr/lib/jvm/java-17-openjdk-amd64}"
CASE_JAVA_HOME="${CASE_JAVA_HOME:-$(dirname "$(dirname "$(readlink -f "$(command -v java)")")")}"
test -f "$CASE_ROOT/model.xml"
mkdir -p "$CASE_AREA"
df -h "$CASE_AREA" /tmp
"$CASE_BUILD_JAVA_HOME/bin/java" --version
"$CASE_JAVA_HOME/bin/java" --version
cargo-teaql --version
```

Choose a new owned `CASE_AREA` for each complete replay. Allow at least 8 GiB
free space for builds plus dependency downloads. Stable tools, dependency stores
and source clones live under this directory. Temporary build and consumer roots
are registered and removed after their processes finish. Receipts, databases,
damaged copies, model/SDK archives and private transport diagnostics are retained;
do not upload the private evidence directory.

Bootstrap Maven 3.9.11 from the official Apache archive with the committed SHA-512
lock. This avoids inheriting a different ambient Maven installation.

```bash
python3 "$CASE_ROOT/bootstrap_java_maven.py" \
  --cache "$CASE_AREA/tools" --report "$CASE_AREA/maven.json"
CASE_MAVEN="$CASE_AREA/tools/apache-maven-3.9.11/bin/mvn"
```

Prepare clean source checkouts and isolated Maven stores. The preparation builds
the runtime and generator and runs their locked regression gates. The synthetic
interoperability fixture is case-owned; a private conformance repository is not
required. The current Kit resolver requires seven runtime entries, so preparation
fetches their pinned metadata. Only **Java** is built and executed here; those six
extra clones are not six-language verification.

```bash
python3 "$CASE_ROOT/prepare_java_source.py" \
  --workspaces "$CASE_AREA/workspaces" --cache "$CASE_AREA/cache" \
  --output "$CASE_AREA/preparation" --maven "$CASE_MAVEN" \
  --build-java-home "$CASE_BUILD_JAVA_HOME" --java-home "$CASE_JAVA_HOME"
```

Do not replace a dirty or mismatched checkout, alter the generated dependency
declarations, or install candidate JARs into a shared release cache. Preparation
refuses drift. For additional business replays you can retain this passing
preparation and its stores, using fresh discovery/report paths below.

## Evaluate the model and discover its APIs

The complete [model](model.xml) contains the platform, constant Order statuses,
Orders and lines. The fixture has three Orders and six lines, including NULL,
empty and nonempty notes. Its identity and timestamp fields remain intact.

```bash
python3 "$CASE_ROOT/discover_java_source.py" \
  --preparation "$CASE_AREA/preparation/result.json" \
  --output "$CASE_RUN/discovery"
```

Discovery captures and stamps the actual caller immediately before every model
operation, evaluates before generation, reads the emitted application instructions,
then requests entity/action Assist followed by the fields this application uses.
Inspect `$CASE_RUN/discovery/evaluate.stdout`, `generated-instructions.json` and the
`assist-*.stdout`/`field-*.stdout` files. The retained run reports zero errors,
warnings and suggestions. Generated library sources are fingerprinted and archived,
never searched for API discovery or edited. Generation uses the pinned source
candidate; evaluation and Assist use the public service, whose version is captured.

Resolve the generated workspace's build plugins and application dependencies
once, online, into the same isolated source store. Framework builds alone do
not populate every generated-application Maven plugin. This setup compiles the
unchanged generated library and editable application, without opening a business
database or running the delivery scenario. It is not native business acceptance.
The [retained cold-cache failure](development-java-portable-cold-cache.json)
identifies the missing plugin that exposed this preparation requirement.

```bash
python3 "$CASE_ROOT/prepare_java_dependencies.py" \
  --preparation "$CASE_AREA/preparation/result.json" \
  --discovery "$CASE_RUN/discovery" --report "$CASE_RUN/dependencies.json"
```

The full verification below then builds both the generated core and application
**offline**. A missing dependency still fails that gate. Preserve failures and
use a new `CASE_RUN` for another discovery, dependency preparation and verification;
the passing one-time source preparation and its stores can be reused.

## Save first, deliver separately

One-time application setup in [CommittedOrderApp.java](CommittedOrderApp.java)
assembles the generated runtime module, JDBC pool and SQLite codec composition.
[CommittedDeliveryApp.java](CommittedDeliveryApp.java) supplies a trusted context
with the audit actor and explicit UTC business zone, and attaches the committed
mutation recorder to source writes. Schema/bootstrap constants are initialized
before capture. Deployment-owned configuration supplies source/model/target IDs
and a private 32-byte signing key; request data cannot choose this policy.

The business update loads one Order with a bounded query and saves it with an
audit reason. The actual application uses these Assist-confirmed calls:

```java
var orders = Q.customerOrders().withOrderNumberIs(number).limit(2)
    .comment("Load the complete synthetic Order before the governed delivery update")
    .purpose("Keep the original optimistic version and validate all scalar fields")
    .executeForList(context);
require(orders.size() == 1, "Exactly one synthetic Order required for note change");
orders.get(0).updateOrderNote(note);
orders.get(0).auditAs("Change the synthetic Order note to verify committed delivery and recovery").save(context);
```

The recorder writes immutable Outbox facts within the business transaction. A
separate publisher reads committed records and passes signed deliveries to a
receiver JVM through bounded private spool files. The receiver authenticates the
delivery, checks model identity and applies domain state with its Inbox/checkpoint
transaction. The source advances its ACK only after receiving the real outcome.
Transport does not hold the source business transaction open.

Run the complete application and independent SQL verification:

```bash
python3 "$CASE_ROOT/verify_java_source.py" \
  --preparation "$CASE_AREA/preparation/result.json" \
  --discovery "$CASE_RUN/discovery" --dependencies "$CASE_RUN/dependencies.json" \
  --report "$CASE_RUN/verification.json"
python3 - "$CASE_RUN/verification.json" <<'PY'
import json, sys
r = json.load(open(sys.argv[1]))
for key in ('status', 'profile', 'published_package_pass', 'native_parent_commands',
            'native_receiver_processes', 'source_sets', 'source_facts',
            'target_checkpoints', 'independent_rejections'):
    print(f'{key}={r[key]}')
PY
```

The captured successful summary is:

```text
status=PASS
profile=java-source-preview
published_package_pass=False
native_parent_commands=20
native_receiver_processes=11
source_sets=4
source_facts=10
target_checkpoints=[4, 4]
independent_rejections=38
```

## Read the recovery results

The runner first initializes a target at snapshot sequence zero. It commits the
three Orders, deliberately fails transport, and verifies the business state and
Outbox survive. It next halts the actual publisher process with exit 73 after the
receiver commits but before source ACK. Restart sends the same record again; the
actual receiver returns a duplicate outcome and delivery continues in order.
Publishing again has no new records.

A second target receives a snapshot at sequence three. An audited source note
update creates sequence four; both targets apply that tail and converge. An
outer transaction deliberately rolls back another update, leaving domain rows,
Outbox and sequence unchanged. Replaying the original snapshot after tail apply
does not rewind the target. A bad signature is rejected by an actual receiver,
and an ordinary typed query plus audited save is rejected on the read-only target.

`verification.evidence/native.evidence` contains each native command's stdout,
stderr and original exit code, actual child-process records, private spool and
the source/target/recovery databases. Expected fault exits are checked, not
silently ignored. `verification.evidence/controls.json` records independent
ordinary and optimized-Python SQL checks, including semantic tampering with a
repaired outer digest. Its retained damaged database copies prove rejection
rather than providing a second successful business execution.

The [dated verification receipt](verification-2026-12-10.java-source-preview.json)
contains exact source/tool identities, test totals and file hashes. Historical
development receipts keep their original scope and failures.

## Limits

This demonstrates Java/SQLite on the tested Linux host, ordered capture and
deduplication for the demonstrated source/target identities. It does not promise
universal exactly-once external side effects. The authenticated transport is local
spool IPC between separate JVMs: HTTP, TFP endpoints, brokers, cloud transports,
other providers, other runtimes and cross-host key distribution are unverified.
There is no automatic environment-variable activation of this business pipeline;
its trusted application setup is explicit. Protected reveal, governed projection,
incremental aggregation and Workbench review remain separate design discussions.
The engineering project name remains `teaql-harness-workbench`.
