# TeaQL Case Studies

Runnable business scenarios built with TeaQL, with source code, repeatable
checks, and recorded results. Start with the case closest to your problem.

| ID | Case | Question | Verified scope |
| --- | --- | --- | --- |
| 001 | [Parent-confirmed school RSVP](001-parent-confirmed-rsvp/) | How can an agent import a school event while leaving attendance confirmation to a parent? | TeaQL Python 0.7.0 + SQLite; 10/10 scenarios on 2026-12-07; [results](001-parent-confirmed-rsvp/README.md#verification-results) |
| 002 | [School developer journey](002-school-developer-journey/) | How do I generate a School app, save a record and query it back in a new process? | TeaQL Python 0.7.0 + SQLite on Linux/Python 3.10.12; 7/7 core scenarios, 8 telemetry configuration/business cases, 10 growth process tasks, registered-rule/i18n controls and 7 additive value-state and 4 directory, 3 async-ownership and 4 Boolean-group processes (published package with retained source-rendered Assist recipe); [tutorial](002-school-developer-journey/quick-start.md) · [receipt](002-school-developer-journey/verification-2026-12-09.json) |
| 003 | [Order processing](003-order-processing/) | How can I edit a complete Order graph and reject stale work? | Public TeaQL Python 0.7.0 / Linux / SQLite; 8 first-flow tasks + 2 conflict controls, real rollback, audited soft deletion and explicit child-deletion intent; separate public Rust 8.3.0 record recovery on 2026-12-09; [tutorial](003-order-processing/workflow.md) · [receipt](003-order-processing/verification-2026-12-09.json); [graph/analytics](003-order-processing/graph-queries.md): nine public Python processes, aggregate-only source-rendered Assist candidate |
| 005 | [Inventory reservation with buyer approval](005-inventory-reservation/) | Can an Agent safely retry a reservation after its buyer lost the reply? | Two orders compete for five units through TeaQL TypeScript 0.7.0 and SQLite. Verified Vercel/MCP tools, LangGraph restart, three Langfuse dataset results and buyer-scoped pgvector citations. [Run and results](005-inventory-reservation/README.md#verification-results) |
| 006 | [Financial filing revisions and provenance](006-financial-filing-revisions/) | How can an event subscriber preserve each filing revision and its source chain? | Published TeaQL Python 0.7.0 + SQLite; 13/13 scenarios, separate-process readback, explicit snapshots and post-commit capture-gap detection. [Walkthrough](006-financial-filing-revisions/walkthrough.md) · [receipt](006-financial-filing-revisions/verification-2026-12-10.json) |
| 007 | [TraceChain and the three-row order preview](007-tracechain-order-preview/) | Can preview length replace the full order line count? | Published TeaQL TypeScript 0.7.0 + SQLite. Four cases and 31 SQL events matched to live OpenObserve traces. [Source](007-tracechain-order-preview/orders.ts) · [Receipt](007-tracechain-order-preview/verification-2026-12-14.json) |
| 008 | [Retail analytics with TeaQL Java](008-retail-statistics/) | Why did the top-selling store lose money? How can one query return four independent sales breakdowns? | TeaQL Java 6.4.1 and SQLite. [Five reports](008-retail-statistics/RetailReports.java) · [Receipt](008-retail-statistics/verification-2026-12-29.json) · [One-query dashboard with `statsFrom` and `rollUpTo`](008-retail-statistics/stats-from.md) · [Dashboard receipt](008-retail-statistics/verification-2026-12-29.stats-from.json) |

## Planned video companion projects

All runnable projects delivered with the developer video series belong in this
repository. Reuse a business case across lessons: model, editable application,
fixtures, pinned dependencies, runner and receipts stay with that case. Video
planning and visual production remain in TeaQL Conformance. **The tutorial text
itself also belongs to the case**, alongside its code; the website explains and
links that canonical tutorial. Do not keep a second authoritative tutorial or
application in a video folder.

The [delivery register](video-series-deliverables.json) assigns all 97 planned
videos. Four design-only subjects promise no runnable application. Cases 002 and
003 include their verified first Python/SQLite tutorials. Case002 also has a
separate [published Java/SQLite School tutorial](002-school-developer-journey/java-school.md).
Case004 has a verified **source-preview** profile; its published-package capture
failure remains separate:

| ID | Case | Intended task | State |
| --- | --- | --- | --- |
| 004 | [Order change delivery](004-order-change-delivery/) | Durable capture, delivery retries and snapshot/tail recovery | Verified Java/SQLite source-preview tutorial and literal-reader run; published Java6.4 capture blocked |

The [TF-000 quick-start tutorial](002-school-developer-journey/quick-start.md)
is now maintained in case 002. Later tutorial bodies will grow with their case implementations; case 002
verifies its first task, growth and rules; case 003 verifies its Order workflow.
Case 004 retains its public-release failures and separately identified source
development receipts. Its runnable source-preview tutorial, implementation and
literal-reader receipt are included in main; it is not a published-package pass.
Design-only subjects also have numbered tutorial owners in the register.

For each actual video handoff, select the exact case revision already included
in main, run the affected scenario locally and supply public source/receipt
links. A planned entry on main still does not satisfy working-case acceptance.

## Use a case

Open its README for the requirement, design, setup, run command, verification
results, and remaining boundaries. Each case runs independently of the TeaQL
website repository. A case's recorded language/database combination defines
its verified scope; other combinations need their own execution evidence.

## Add a case

Create one numbered directory directly under this repository, such as
`002-inventory-reservation`. Allocate the next unused three-digit number and
keep it stable. Organize around a business problem rather than a person,
publication date, or programming language. Add the case to the table above.

Keep the directory flat until its size requires otherwise. Its README has five
sections:

1. **Problem and source** — the concrete requirement and a public reference,
   or an explicit description of the synthetic scenario.
2. **Design** — the model and application flow, including what TeaQL handles
   and what the application handles.
3. **Run** — prerequisites, pinned dependencies, commands, and expected output.
4. **Verification results** — observed outcomes and links to the actual receipts.
5. **Scope and limitations** — verified combinations and work still required.

Keep application source, model inputs, fixtures, and the verifier with the case.
Reports record commands, versions, source hashes, and outcomes. Preserve dated
reports; reruns produce new reports. Build outputs, virtual environments,
temporary databases, and downloaded dependencies are disposable and stay out
of Git. Mark proposals and blocked runs explicitly.

## Complete and publish a case

1. Run the checks relevant to the change, retain the actual verification result,
   and update the case README and this index.
2. Commit and push the work, merge its development branch into `main`, and push
   the updated `main`. A branch or an open PR is a work in progress.
3. Verify the case directory, README, source, and linked receipts are publicly
   accessible from `main`. Report the merged commit and verification result.

A completed case must be present on `origin/main` before a website article or
other public response relies on it. Use `main` for case entry links; use a
specific commit already included in main when citing dated source or evidence.

## Related projects

- [TeaQL website](https://teaql.io/): guides and articles explaining the cases.
- [TeaQL Agent Kit](https://github.com/teaql/teaql-agent-kit): the agent workflow
  for modeling, generation, implementation, and verification.
- [TeaQL Conformance](https://github.com/teaql/teaql-conformance): capability
  contracts and runtime acceptance. These case studies complement its gates.

Public questions motivate some cases. Example data is synthetic; a link to a
discussion does not establish that its author has adopted or endorsed TeaQL.

Run repository source checks locally with `python3 check_repository.py`. It checks every current dated profile against its own model and source identities; older receipts retain their original revisions. Hosted Actions is not required.

Case 003 also contains [retained-ID paging](003-order-processing/retained-pages.md):
public Python 0.7.0 has a retained capacity-observation failure; a locked,
unpublished source runtime passes the complete Linux/SQLite lifecycle. The
source build, tutorial, application, fixtures and both receipts stay in the case.

Case 003's [transaction outcome tutorial](003-order-processing/transaction-outcomes.md)
executes confirmed rollback with retained intent, explicitly injected uncertain
commit acknowledgements and post-commit application delivery failure. Public
Python0.7.0/SQLite is verified; the detailed Assist recipe is a source candidate,
and volatile delivery is separate from Case 004's separately verified source-preview durable stream work.

Case 002's [admissions tutorial](002-school-developer-journey/admissions.md)
contains the complete cross-field/partial-update and trusted-reviewer application,
additive model, fixtures, helper recipe, runner and independent receipts. It
verifies public Python0.7.0/SQLite and a real concurrent version guard; its
application-bound validation view is not runtime-supplied update identity.


Case 002's [readiness tutorial](002-school-developer-journey/readiness.md)
executes explicit startup, unchanged-model constant bootstrap, healthy empty
reads and native failures on public Python0.7.0/SQLite. It distinguishes ordinary
read zero-DDL behavior from internal allocator guards during business creation,
and keeps the real implicit-health-DDL rejection and development failures.


Case 002's [regeneration review](002-school-developer-journey/regeneration-review.md)
compares the declared optional-field model change, generated output fingerprints,
real old/new API behavior and fresh caller provenance on published Python0.7.0/
SQLite. Both original application files stay unchanged; the new field is also
actually saved and read in a fresh process. Existing-database migration remains
outside this profile.

Case 002 now includes [native diagnostics](002-school-developer-journey/diagnostics.md)
and [runtime logging](002-school-developer-journey/logging.md), with actual
private-field School tasks, ordered request/provider evidence, distinct empty
and failure outcomes, JSON/human sinks and rotation. Public Python0.7.0/SQLite
receipts and literal-reader identities accompany both; earlier failures remain
visible. These are additional scoped profiles, not seven-runtime qualification.

Case 002 now independently qualifies the same School business functions on
[PostgreSQL](002-school-developer-journey/provider-switch.md) (public Python0.7.0,
Linux, PostgreSQL16.15) and the [trusted tool boundary](002-school-developer-journey/tool-boundary.md)
(SQLite plus owned real HTTP). Fresh-model, provider-specific schema, actual
no-SQL boundary counters, tool default-deny and awaited cleanup each have their
own native receipts. This is scoped task evidence, not general provider parity
or authentication/tenant/row authorization.

Case 002's [cache and lock tutorial](002-school-developer-journey/cache-lock.md)
now verifies trusted-context cache keys versus raw primitive behavior, actual
stale-view invalidation after a real School update, TTL/type controls and local
lock ownership/timeout/expiry/process boundaries. The native public Python 0.7.0/
SQLite task and its five-process reader are separate from undeployed source
Assist guidance. No authenticated tenant/row policy, remote cache or distributed
lock support is inferred.

The separate native C++ companions are maintained in
[Case 002: School attachments](002-school-developer-journey/cpp-attachments.md)
and [Case 003: protected Order documents](003-order-processing/cpp-documents.md).
Their public-package/native receipts are separate from the Python learning path
and historical seven-runtime evidence.


Case 002's [read-only TFP task](002-school-developer-journey/java-tfp-read.md)
connects the public Python 0.7.0 client to an application-owned Java 6.4.0 HTTP
endpoint and actual SQLite. Two same-role readers have separate Platform scope;
24 actual HTTP scenarios, independent stored-state checks and a fresh
five-block reader qualify this exact local assembly. It does not qualify TFP
mutations, production authentication or another runtime/provider.


Case 003 also contains a [design-only incremental aggregation worksheet](003-order-processing/incremental-aggregate-design.md).
It runs standard-library arithmetic and correctness scenarios with the original
Order fixture. It does not qualify a TeaQL materialization runtime, persistent
worker or performance improvement.


Case 002's [complete native Rust School task](002-school-developer-journey/rust-school.md)
uses public 8.3.1 packages and exact Cargo locks. Four processes, complete
independent SQL/corruption controls and a fresh five-block reader verify the
whole record update and actual SQLite handles closing after runtime scope.
This is a separate Linux/SQLite profile; older Rust 8.3.0 recovery and historical
receipts retain their original identities.


Case002's [complete native Node School task](002-school-developer-journey/typescript-school.md)
uses public TeaQL0.7.0 with an exact npm lock and a fresh-store literal reader.
Four processes,full independent SQL/corruption checks and explicit SQLite close
are verified. Browser/Expo,physical FK enforcement and audit actor propagation
are separate boundaries; this does not extend another runtime's receipts.


Case002's [complete native Go School task](002-school-developer-journey/go-school.md)
uses public v0.7.0 with exact module/sum/ZIP inputs and a fresh-store literal
reader. Complete independent SQL/corruption checks and actual owned database
pool close are verified; physical FK enforcement,external identity/TFP and
other providers retain separate qualification.


Case 002's [complete native .NET School task](002-school-developer-journey/dotnet-school.md)
uses five published 0.7.0 NuGet packages, SDK 8.0.428/runtime 8.0.34 and file
SQLite 3.49.1 on Linux. A fresh-store literal reader verifies complete creation,
current-state correction, independent SQL/corruption controls and disposal of an
explicitly unpooled owned connection. Raw signed archive hashes and NuGet content
hashes are separate required checks. Pooled hosts and other runtime/provider
capabilities need their own qualification.


Case 002's [complete native Swift School task](002-school-developer-journey/swift-school.md)
uses published 0.7.0, Swift 6.3.3 and SQLite 3.37.2 on Linux. A fresh-store literal
reader checks the exact public dependency graph, complete saved struct values,
current-state correction, independent SQL/corruption controls, local row-audit
attribution and actual handle release after awaited owned scope. iOS/macOS,
external authentication, TFP and other providers remain separate qualifications.


Case 002 includes executable design worksheets for
[controlled reveal](002-school-developer-journey/protected-reveal-design.md) and
[model-review handoff](002-school-developer-journey/model-review-design.md).
Case 004 includes a [governed event projection worksheet](004-order-change-delivery/change-projection-design.md).
Each has actual standard-library scenarios, source-bound receipts and a literal
reader. They remain DESIGN_ONLY: no encryption/reveal endpoint, Workbench UI,
production approval or governed streaming runtime is qualified. The engineering
project name remains `teaql-harness-workbench`.

Case 002 also contains [masking versus stored data](002-school-developer-journey/privacy-boundary.md)
and [trusted reviewer attribution](002-school-developer-journey/actor-attribution.md),
with literal readers, public Python 0.7.0 package/SDK sealing and independent
SQLite checks. These are application-task qualifications, not encryption,
authentication, row/tenant access policy or cross-runtime parity claims.
