# 002 — School developer journey

## Problem and source

A developer needs a first application they can continue modifying: create one
School, query it back and retain its values across a new process. This synthetic
learning scenario underpins TF-000 and later feature lessons; it is not a report
of a customer's deployment.

Start with the **[complete quick-start tutorial](quick-start.md)**. Its model,
application and checks are maintained here, not in a website/video source copy.
Then follow [the real local OpenTelemetry path](opentelemetry.md) to receive the
same School operation's traces, logs and metrics with the optional module.
[Correct its address and regenerate](growth.md), then explore the
[focused first-task lessons](fundamentals.md).
[Choose the root, module responsibilities and constants](modeling.md) using the
same rerun application and independently inspected SQLite state.
[Normalize and validate a School](rules.md), then use structured field errors
in English and Chinese.
[Load relationships and preserve nullable/exact values](value-states.md) with
the additive model on its own fresh database.
[Compose filters with explicit parentheses](boolean-groups.md),
[build a typed bounded directory](directory.md), then inspect filters, projection,
filtered totals and live offset-page changes.
[Own the awaited Python task](async-ownership.md) through normal work and an
explicit application-error cleanup path.

For the native JVM path, [build and run the complete Java School task](java-school.md).
Its published Java 6.4.0/SQLite profile has its own model discovery, 27 unchanged
generated files, native processes, independent SQL controls and literal-reader
receipt. Explicit Platform predicates in this local example do not establish
authentication, role-based row authorization or a TFP endpoint.

## Design

[model.xml](model.xml) defines Platform, School Type constants and School.
[school_app.py](school_app.py) separates trusted provider/module assembly from
Assist-discovered create/read business functions. It loads the seeded Platform,
creates Riverside School with an audit reason and performs a bounded projection.
The provider closes after each task. Generated library files remain unchanged.

[school-fixture.json](school-fixture.json) holds the synthetic inputs.
[test_school.py](test_school.py) exercises real generated APIs in fresh processes,
independent stored-state checks and rejected operations. The malformed constant
[model fixture](model-invalid-constant.xml) is an expected evaluator rejection;
[its report](evaluation-invalid-2026-12-09.md) identifies KSML-CONSTANT-008.

The case's later lessons are assigned in the [delivery register](../video-series-deliverables.json).
The first Python/SQLite task and the separately recorded Python standard-telemetry
path are executed. Other native, authorization and design topics
do not inherit these passes.

## Run

The recorded profile is Python **3.10.12**, TeaQL Python **0.7.0**, Linux x86_64,
file SQLite and cargo-teaql **2.0.14**. See the tutorial for one-time setup and an
editable workspace. Runtime and test dependencies are pinned in
[dependencies.txt](dependencies.txt) and [test-dependencies.txt](test-dependencies.txt).

```sh
python3 002-school-developer-journey/verify.py --report /path/to/new-school-run.json
```

Run from any directory; the verifier resolves its own model/application files.
It evaluates before generating `python-app-console`, reads its instructions,
requests progressive Assist, installs the published runtime, compiles, runs the
console and executes seven business tests. Set `TEAQL_SKILL_DIR` to the current
Agent Kit `skills/build-teaql-app` directory when an agent runs the task.

The temporary generated consumer/venv are removed on success and failure. The
report's sibling evidence directory retains commands, captures and the original
and deliberately corrupted SQLite files. Earlier report/evidence paths are never
overwritten. This runner does not depend on the website/conformance checkout.

## Verification results

The [2026-12-09 standalone run](verification-2026-12-09.json) passes **7/7**:

- Audited creation and a new process reading the identical School.
- Blank purpose, blank comment and blank audit reason rejected with RequestIntentError.
- Repeated readiness without duplicate seed writes or constants.
- Independent SQLite verification of relation IDs and every persisted business value.
- Corrupted capacity rejected by the application under `python -O`.

Evaluation is 0 errors, 0 warnings and 0 suggestions. All 22 original generated
files retain their bytes; no local runtime override is used. Temporary consumer
cleanup is confirmed. [The earlier development check](development-check-2026-12-09.json)
and [failed test-diagnostic assumption](development-negative-control-2026-12-09.log)
are preserved separately; the repair asserts the actual typed rejection.

The [separate standard-telemetry receipt](verification-2026-12-09.telemetry.json)
passes eight configuration/business cases against a real owned Collector. Its
[received data](telemetry-capture-2026-12-09/) contains 38 spans, 55 logs, 17 SQL
logs and five metric names, with matching span partners for the actual School
query. Default/empty/invalid activation remains passive; exporter failure leaves
the independently checked business values unchanged. This is a fresh run,
separate from the migrated helper source and any older seven-runtime receipts.

The [separate growth receipt](verification-2026-12-09.growth.json) runs audited
address edits and additive optional-field regeneration with two fresh consumers.
Ten real process tasks and independent SQL pass; both model evaluations have
zero diagnostics and both libraries retain 22 unchanged original files. The
same application hashes work before and after generation. This does not test
an existing database migration. Required-field and generic-model failures remain
in their separate development report.

The [registered-rule receipt](verification-2026-12-09.rules.json) verifies a
real application Fix before a read-only custom Checker, preserved generated
required-name validation, rejected capacity edits before SQL/audit, and stable
field/rule identities across English and Chinese presentation. Independent SQL
retains the normalized School at capacity 800/version 1; all 22 generated files
are unchanged. The public Assist registration gap and Chinese field-label
fallback remain explicit in [the tutorial](rules.md). Cross-field rules are not
qualified by this run. The [literal tutorial rerun](reader-rules-2026-12-09.json)
separately verifies its command against another fresh consumer and full SQL state.

The [separate value-state receipt](verification-2026-12-09.value-states.json)
and [literal tutorial run](reader-value-states-2026-12-09.json) describe the same
final execution: seven native processes on a fresh additive School model. They
verify unloaded versus selected empty/populated relationships with no implicit
expression SQL, optional NULL versus empty string, required-name rejection
before writes, exact Decimal/calendar-date/UTC-instant storage, and separate
allocated identity/business label. Full three-table snapshots, a damaged-value
negative oracle and all 22 unchanged generated files pass; the owned 80.8 MB
logical consumer files are removed. This does not migrate existing databases,
enforce business-label uniqueness or qualify another runtime/provider.

The [directory receipt](verification-2026-12-09.directory.json) and
[literal tutorial execution](reader-directory-2026-12-09.json) describe the same
four-process run on a fresh additive model. Typed capacity filtering, explicit
input validation, omitted-field NotLoaded, stable capacity/ID ordering, active
page length 2 versus filtered total 3 and an actual between-page insert pass.
Offset browsing repeats ID 4 after the insertion; no snapshot is promised.
Every persisted row/column is checked independently, the corrupt-capacity copy
rejects, all 22 generated files retain their bytes and the owned 80.8 MB logical
consumer is removed. It uses the base generated Checker registry; the custom
1000-capacity rule is a separate registration profile. Grouped AND/OR Assist
remains an [explicit gap](missing-assist-directory-2026-12-09.json), without
blocking the six independently verified query lessons.

The [async-ownership receipt](verification-2026-12-09.async-owned.json) and
[literal tutorial record](reader-async-owned-2026-12-09.json) identify the same
three-process final execution on the original model. Real School creation,
new-process read and an explicit post-read application-error control each await
one actual provider close and telemetry shutdown in order. No resource operation
is mocked; unexpected cleanup/runtime errors propagate. All three stored tables
stay equal after read/failure, a corrupted copy rejects, 22 generated files are
unchanged and the temporary consumer is removed. This is no task-cancellation,
web-host, exporter or other-runtime qualification.

## Scope and limitations

These are a first create/read task and one explicitly enabled local OTLP/HTTP
profile, not full runtime conformance. They provide no application HTTP endpoint
or production authorization policy.
`MUTATION-POLICY-001` generated-default policy warnings remain in the evidence.
Other languages/providers/hosts require independent execution; historical
seven-runtime reports do not extend to C++.

TF-092 and TF-095 remain design-only tutorial notes, with no implemented feature
promised. Future model, fixture, code, tutorial and receipt changes stay together
under this stable case number. The video target is about eight edited minutes,
not cold installation time. Video production lives in the Conformance campaign.

The [Boolean-group receipt](verification-2026-12-10.boolean-groups.json) and
[literal tutorial record](reader-boolean-groups-2026-12-10.json) identify the same
four-process execution on the additive model. Real SQL returns ID 3 for
`(A OR B) AND C` and IDs 2, 3 for `A OR (B AND C)`; filtered counts, copied
branches, invalid operator and controlled tombstone exclusion pass. Independent
three-table snapshots and corrupted-value rejection pass, 22 generated files
remain unchanged and the owned consumer is removed. The application uses the
unchanged public SDK and published Python 0.7.0 runtime, with a retained
[source-rendered Assist recipe](boolean-assist-school.md). The producer fix is
an undeployed source candidate (PR359); the public Assist omission recorded
above remains explicit. This is no permission, migration, TFP or other-runtime
qualification.

## Cross-field admissions and trusted reviewer derivation — TF-042/043

[Validate an admissions edit](admissions.md) with an application-bound complete
view over real delta-only Checker callbacks. Active School requires positive
capacity, while inactive zero capacity is allowed. A trusted context reviewer is
derived before generated validation; client overrides are rejected. Original
object/version binding, permanent unbound-save guard, registry cleanup, generated
required checks and NotLoaded semantics are preserved. A real independent winner
forces stale UPDATE0 even when the old logical view passes the invariant.

The [separate public Python0.7.0/SQLite receipt](verification-2026-12-10.admissions.json)
passes eleven processes, seventeen controls, full three-table checks/two
corruption controls and 22 unchanged generated files. The
[literal reader record](reader-admissions-2026-12-10.json) pins the final run.
Model1.0.3 is an additive fresh-database profile with the original UUID, not a
migration. Detailed Assist is an undeployed bundled source candidate. This is
single-School validation and attribution, not row authorization, generic graph
validation or another runtime/provider's qualification.


## Explicit readiness and unchanged-model bootstrap — TF-046/047

[Own startup readiness](readiness.md) with the original model and published
Python0.7.0/SQLite. Nine real processes distinguish native cold-read failure
from healthy emptiness, explicit/repeated bootstrap, stored constants/audits,
ordinary read intervals, business ID allocator guards and actual startup failure.
A deliberately wrong health check executes real DDL and is rejected by the same
read-only gate. [The receipt](verification-2026-12-10.readiness.json) retains full
schema/allocator/three-domain-table snapshots, two corruption controls, 22
unchanged generated files and real awaited cleanup. No HTTP host, changed-model
migration or other provider/runtime qualification follows.


## Regeneration review and current caller provenance — TF-048/065

[Review the regenerated library](regeneration-review.md) with two evaluated
committed models, public Python0.7.0/SQLite, generated file fingerprints and
unchanged original School application sources. Twelve actual business processes
also execute the new website NULL/read/update/restart path. Full independent
schema/allocator/domain snapshots and optimized corruption controls complement
25 fresh current-host provenance capture/stamp pairs. The
[receipt](verification-2026-12-10.regeneration.json) preserves exact sources and
both22-file SDK identities. These are fresh databases; no migration or
provider-attested caller identity is inferred.

## Native diagnostics and runtime logging

[Follow the selected School graph](diagnostics.md) with an explicitly private
address profile: ordered business ancestry and separate SQLite paths, bounded
SQL evidence, safe audit fields, and native failure versus empty success. The
[primary diagnostic receipt](verification-2026-12-10.diagnostics.json) and
[literal reader](reader-diagnostics-2026-12-10.json) describe the same final
five-process run, plus three optimized oracle processes/two damaged copies and
one explicitly synthetic opaque-governance control. Earlier failed serializers
remain in the linked development record. Masking does not encrypt stored data.

[Choose JSON or human runtime logs](logging.md) for the same committed School:
nine actual query processes, 14 invalid-startup rejections, observed file/stream
sinks and real size/day archive retention. The [logging receipt](verification-2026-12-10.logging.json)
and [reader](reader-logging-2026-12-10.json) describe one final execution, not two.
Both profiles use the immutable public Python 0.7.0 wheel and Linux/SQLite; each
retains all 22 generated files unchanged and removes its disposable consumer.
Other runtimes/providers/hosts, existing schema migration, private-profile OTel
export, plaintext debugging and durable message delivery remain unqualified here.

## Trusted execution and an independent provider task

[Compose trusted context and HTTP tools](tool-boundary.md) while accepting only
a public School label as business JSON. The [native receipt](verification-2026-12-10.tool-boundary.json)
and [literal reader](reader-tool-boundary-2026-12-10.json) describe five business
processes plus one real driver negative control: successful GET/POST, trusted
query-policy rejection, eleven input/tool guards, and actual awaited resource
cleanup on normal and planned-error paths. Delegated SQLite instrumentation
proves zero connections/statements for rejected queries and JSON inputs. An
actual repeated readiness call triggers five DDL statements and is rejected by
the same strict gate. Two corrupted database copies retain oracle exit1.
The [development record](development-tool-boundary-2026-12-10.json) keeps earlier
core-only runs separate from the final driver-level qualification. This is
application input separation, not authentication or tenant/role/row isolation.

[Qualify PostgreSQL](provider-switch.md) with model1.0.6, preserving every domain
field and the exact existing School business functions. The [native receipt](verification-2026-12-10.provider-postgres.json),
[literal reader](reader-provider-postgres-2026-12-10.json) and [peer comparison](provider-peer-2026-12-10.json)
cover actual passive/startup/create/fresh-read behavior on public Python0.7.0 /
Linux / PostgreSQL16.15. Independent native schema and complete stored state
remain unchanged by reads; three real corrupted databases retain oracle exit1.
Provider-specific TIMESTAMPTZ precision is checked without coercing it to SQLite
storage. The [development record](development-provider-postgres-2026-12-10.json)
retains the fixture race and two oracle representation failures. Credential-free
loopback trust/TLS-disabled fixture settings are not production configuration.
Neither profile qualifies another runtime/host, migrations, general provider
parity, TFP endpoints, exporters or durable delivery.

## Trusted-scope cache and local lock boundaries

[Cache a School view and verify local lock boundaries](cache-lock.md) uses the
unchanged model and public Python 0.7.0/SQLite. The task binds cache keys to trusted
application context scope, distinguishes a raw cross-scope cache read from a
scoped-adapter miss, and rejects five client/setup overrides. A real audited
capacity 800-to-900 update leaves the view stale until explicit invalidation and
readback; TTL, copied views, type mismatches and actual process isolation are
checked with delegated real SQLite counters. These application scope controls
are not authentication or row authorization.

The actual local lock exercises same-context ownership, wrong-owner release,
timeout/expiry and an actual child acquiring the same key while the parent still
holds it. The missing remote-provider guard rejects the unconfigured native True
fallback; no distributed exclusion/fencing or remote provider is qualified. The
[primary receipt](verification-2026-12-10.cache-lock.json) and [reader](reader-cache-lock-2026-12-10.json)
describe one final five-process execution with four optimized oracle processes,
including three real corrupted database copies. Full updated state stays fixed
through local locks and final reads; all owned providers/children close. The
[development record](development-cache-lock-2026-12-10.json) keeps earlier scopes
separate. Public Assist still lacks these recipes; [source-rendered candidate PR 365](https://github.com/teaql/teaql-code-gen/pull/365)
and its [regression record](cache-lock-assist-verification.json) remain explicitly
undeployed, while the native runtime is the immutable published 0.7.0 wheel.

## Separate C++ attachment profile

[Upload, replace and clear School attachments](cpp-attachments.md) with actual
PDF/PNG fixtures, a private local ObjectStorage provider and audited nullable
keys. This is the Case 002 companion for TF-062 and the native C++ profile lesson
TF-088. [Its receipt](verification-2026-12-10.cpp-attachments.json) and
[literal reader](reader-cpp-attachments-2026-12-10.json) qualify only public
C++0.2.0/C++20/Linux/SQLite3.53.2 and this application adapter. They do not
extend the Python or historical seven-runtime receipts to C++, cloud storage,
optional Blob modules, HTTP read URLs, encryption or every native capability.


## Read-only Python client to Java TFP endpoint

[Read an authorized School](java-tfp-read.md) through an application-owned
loopback HTTP boundary, published Python 0.7.0 client, published Java 6.4.0
endpoint and real School SQLite database. The [native/HTTP receipt](verification-2026-12-10.java-tfp-read.json)
and [five-block literal reader](reader-java-tfp-read-2026-12-10.json) verify seven
positive client queries, seventeen HTTP denials, four independent SQL checks and
unchanged complete database bytes. Both readers share a role but receive only
their own Platform's School; a role does not replace trusted resource scope.

The application owns principal lookup, role/purpose/page/field/transport policy
and safe selected-field serialization. This read-only profile qualifies no TFP
mutation, production IdP/TLS/browser, other runtime/provider, masking, encryption
or durable change delivery. The separate native Java task above keeps its own
local-operator scope. Original error-classification and release-checker failures
remain in the linked development receipts and small exact source snapshots.


## Complete native Rust School and owned runtime lifetime

[Run the original School task in Rust](rust-school.md) using published 8.3.1
packages, rustc/Cargo 1.97.1 and file SQLite on Linux. The
[dated native receipt](verification-2026-12-10.rust-school.json) and
[five-block cold reader](reader-rust-school-2026-12-10.json) bind four real
processes, ten independent SQL positives, twelve retained damaged databases and
24 expected rejections. All 29 generated library files remain unchanged; both
builds are locked/offline, and each process observes an open SQLite handle
while its runtime is alive and zero after the scope ends.

The complete model, exact package checksums and two Cargo locks stay in this
case. Current physical schema, UTC millisecond carriers and allocator keys are
explicit profile projections. The original semver selection and missing-trait
compile failures remain linked in the guide. This does not qualify identity,
roles, TFP, another host/provider/runtime, cross-runtime database reuse or
durable delivery; earlier Rust 8.3.0 and historical receipts keep their identity.

The Rust [generation/source binding](rust-generation-2026-12-10.json) publishes
the actual server build/source, submitted-model hash and all 29 generated-library
fingerprints from that same cold reader. It explicitly preserves the service's
advertised 8.3.0 and the separately verified consumer's 8.3.1 identities. The
original dated native/reader receipts are unchanged.


## Complete native TypeScript School and explicit close

[Run the Node School task](typescript-school.md) with published `@teaql/teaql`
0.7.0, Node24.19.0/npm11.17.0 and file SQLite on Linux. The
[dated native receipt](verification-2026-12-10.typescript-school.json),
[five-block fresh-store reader](reader-typescript-school-2026-12-10.json) and
[generation/source binding](typescript-generation-2026-12-10.json) retain the
whole original model,24 fresh model operations,37 unchanged SDK artifacts and
376 byte-identical public runtime files. Four native processes and ten positive
independent SQL checks verify complete creation, current-state correction and
new-process readback. Fifteen retained damaged databases cause30 actual semantic
rejections in normal/optimized Python. Each actual SQLite handle count goes
from1 to0 after the awaited owned service close.

The provider does not emit physical foreign keys; the independent oracle checks
reference integrity explicitly. Setting userIdentifier alone does not verify
audit actor propagation. This Node task grants no browser/Expo,identity/roles,
TFP,telemetry exporter,other provider/runtime or cross-runtime database scope.


## Complete native Go School and owned database pool

[Run the original School task in Go](go-school.md) using published v0.7.0,
Go 1.27.4 and the CGO file SQLite provider on Linux. The
[dated receipt](verification-2026-12-10.go-school.json),
[five-block fresh-store reader](reader-go-school-2026-12-10.json) and
[generation binding](go-generation-2026-12-10.json) retain 24 fresh operations,
27 unchanged SDK files, exact public checksums/ZIP bytes, 52 identical verified
public dependencies and two readonly builds. Four native processes and ten
independent SQL positives cover complete creation,current-state correction and
new-process readback; 17 retained damaged copies cause 34 actual rejections. Every
owned pool closes with actual SQLite handles going from 1 to 0.

The five-table projection includes an empty business-ID allocator and literal
internal keys,not a cross-runtime DB format. Independent reference checks do
not create physical foreign keys. The module-verify,clock-parser and incomplete
checksum-input failures retain their exact source recipes and original failures;
all final assertions remain required. No external identity/roles,TFP,exporter,
other provider/runtime or cross-runtime DB qualification follows.


## Complete native .NET School and unpooled owned connection

[Run the original School task in .NET](dotnet-school.md) with five public TeaQL
0.7.0 NuGet packages, SDK 8.0.428/runtime 8.0.34 and SQLite 3.49.1 on Linux. The
[dated receipt](verification-2026-12-10.dotnet-school.json),
[five-block fresh-store reader](reader-dotnet-school-2026-12-10.json) and
[generation binding](dotnet-generation-2026-12-10.json) retain 24 fresh operations,
30 unchanged SDK artifacts, locked restore, two no-restore builds, four native
processes and ten independent positive SQL checks. Seventeen retained damaged
copies cause 34 actual semantic rejections, including under optimized Python.
A blank audit reason is rejected by the actual runtime and never persists.

The application owns its `SqliteConnection`, sets `Pooling=false`, awaits all
work and disposes the connection. All four actual handle counts go from 1 to 0.
Both raw signed NuGet archive hashes and independently computed SDK NuGet
content hashes are checked. The original incorrect hash assumption and its
source snapshot remain intact. The five-table projection declares no physical
foreign keys; explicit independent checks verify references. This CLI does not
qualify pooled servers, external identity/roles, TFP, another provider/runtime,
telemetry export or cross-runtime database compatibility.


## Complete native Swift School and saved value semantics

[Run the original School task in Swift](swift-school.md) with published TeaQL
0.7.0, Swift 6.3.3 and SQLite 3.37.2 on Linux. The
[dated receipt](verification-2026-12-10.swift-school.json),
[five-block fresh-store reader](reader-swift-school-2026-12-10.json) and
[generation binding](swift-generation-2026-12-10.json) retain 24 fresh operations,
33 unchanged SDK artifacts, 25 exact clean public package checkouts, committed
resolved input and two locked builds. Four native processes, ten independent
SQL positives and 22 retained damaged copies/44 rejections check complete
creation, current-state correction, all six physical tables and row-audit state.

Keep the value returned by `save(context)`; Swift does not update the original
struct copy in place. The runtime rejects a blank audit reason. Native absolute
Date values, UTC formatting, actual caller windows and SQLite whole milliseconds
agree. Eight persisted row audits preserve bootstrap/business actor distinctions;
the local actor string proves attribution, not external authentication. After
awaited owned scope ends, actual SQLite handles go from 1 to 0 in all four
completed processes. No invented close API, physical FK enforcement, iOS/macOS,
cancellation/streams, TFP, other provider/exporter or cross-runtime DB claim is
made. The tool-manager dispatch failure and its exact source snapshot remain.


## Design worksheets: controlled reveal and model review

[Review a protected-field reveal design](protected-reveal-design.md) with 18
actual standard-library checks and ten rejected requests, covering sparse
metadata, distinct field states, trusted binding and absolute expiry. The
[worksheet receipt](design-2026-12-10.protected-reveal.json) and
[literal reader](reader-protected-reveal-design-2026-12-10.json) establish only
the rehearsal. No actual plaintext, cryptography, grant store or reveal endpoint
is used; expiry cannot recall plaintext already received by a client.

[Prepare a model-review handoff](model-review-design.md) with 16 checks and ten
rejected packets. It compares the actual optional website change, binds a fresh
model-only evaluation to exact source bytes and retains six handoff artifact
responsibilities. The [worksheet receipt](design-2026-12-10.model-review.json)
and [literal reader](reader-model-review-design-2026-12-10.json) grant only
`READY_FOR_HUMAN_REVIEW_ONLY`. Original receipt-binding and literal-assumption
failures stay retained. No Workbench UI, authenticated approval, migration or
production application is implemented. The engineering name remains
`teaql-harness-workbench`; no rejected replacement is adopted.

## Observe masking and trusted business attribution

[Compare diagnostic masking with actual storage](privacy-boundary.md) using the
published Python 0.7.0 School application: five native processes, a masked safe
audit/expanded SQL, one native match without an address projection and the
original synthetic value observed independently in SQLite. The
[receipt](verification-2026-12-10.privacy-boundary.json),
[three-block reader](reader-privacy-boundary-2026-12-10.json) and
[source binding](privacy-boundary-generation-2026-12-10.json) retain all original
diagnostic assertions; masking is not database encryption or authorization.

[Derive the reviewer from trusted context](actor-attribution.md) in the unchanged
admissions application: eleven native processes, seventeen input/scope controls,
stored actor changes and a real stale-write rejection. The
[receipt](verification-2026-12-10.actor-attribution.json),
[three-block reader](reader-actor-attribution-2026-12-10.json) and
[source binding](actor-attribution-generation-2026-12-10.json) seal all 22 original
SDK artifacts and all 92 installed public framework modules. Its bundled delta
Assist recipe remains an undeployed source candidate. Neither a context identifier
nor KSML caller metadata authenticates a business principal; external identity
and row/tenant access policy remain separate application responsibilities.

Both final dated receipts are the actual literal-reader executions. These tasks
add no other runtime/provider, encryption endpoint or migration qualification.
