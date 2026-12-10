# Track a financial filing through three revisions

An analyst records an annual filing. A reviewer corrects the revenue classification.
The analyst then includes reconciled sales. The current row should show the last
amount, while a reader can still recover each earlier amount, its source text,
the person who made the change and the recorded reason.

This tutorial uses synthetic text, integer USD cents, the published TeaQL Python
0.7.0 runtime, and two SQLite files. It runs application functions inside a generated
FastAPI workspace; it does not expose an HTTP filing service.

## Run the complete example

Install Python with `venv` and `pip`, and the pinned TeaQL CLI:

```bash
cargo install cargo-teaql --version 2.0.14 --locked
git clone https://github.com/teaql/teaql-case-studies.git
cd teaql-case-studies
python3 006-financial-filing-revisions/verify.py
```

The runner uses `https://api.teaql.io/latest/` explicitly, regardless of a locally
configured TeaQL endpoint. Generation and package installation require network
access. The retained run uses Python 3.15.0 on macOS. The exact application and
transitive package constraints are in [dependencies.txt](dependencies.txt).

To retain your own receipt, add `--report /path/to/a-new-report.json`. An existing
report is rejected. The runner cleans its generated workspace, environment and
databases on success or failure. It does not leave a running service.

For agent-driven work, set `TEAQL_SKILL_DIR` to a current installed
`build-teaql-app` Skill. The runner then stamps its temporary model copy before
every evaluate, generate and Assist operation. Without that helper it declares
unknown caller metadata, preserving the model UUID. The checked-in model is
unchanged. Model content is submitted to the selected generation service.

## Model the source and the revision explicitly

[model.xml](model.xml) contains three entities:

| Entity | Responsibility |
| --- | --- |
| `filing_workspace` | The trusted business scope. |
| `source_document` | Source key, URI, exact synthetic text, SHA-256 and predecessor key. |
| `financial_filing` | Current figures, source relation, source locator, revision reason, business revision number and full snapshot JSON. |

`source_text` and `snapshot_json` are `text()` fields. Plain representative strings
would infer a short-string validation limit. `_audit_value_max_len="4096"` is a
separate event projection limit, not the field's storage size.

Two counters have different jobs. TeaQL's entity `version` rejects stale saves.
The application's `revision_number` identifies revisions in the history store.
This example increments both once per accepted filing revision and checks their
agreement when serving history. It does not derive a revision ID from the
runtime's process-local governance execution ID.

## Configure a subscriber once

The application builds a context with generated metadata, the SQLite provider,
server-owned identity and workspace. The registration point is:

```python
context.with_app_audit_event_sink(store)
```

The [subscriber](history_store.py) implements the published runtime interface:

```python
def on_safe_event(self, context, event):
    # Actual implementation validates the event, then archives source or filing data.
    ...
```

Read [trusted_context](filing_service.py) for the complete composition. Its actor
and workspace are synthetic server fixtures. Production authentication and role
authorization must supply those trusted values. The read service scopes the
generated query by the context's workspace before reading the internal archive.

## Commit the contents that belong to this revision

The verified update events contain changed fields, rather than a guaranteed full
row or the new database version. A subscriber that reloads the current row could
observe a later revision. Instead, [capture_snapshot](filing_service.py) serializes
the exact business facts and source copy prepared for this save.

The service loads the complete authorized filing, checks the expected entity
version, sets the changed fields, increments `revision_number`, and sets
`snapshot_json`. It saves these together with the ordinary generated API:

```python
row.update_revenue_minor(revenue_minor)
row.update_source_document(source)
row.update_revision_note(note)
row.update_revision_number(E.financial_filing(row).revision_number().eval() + 1)
capture_snapshot(row, source)
await row.audit_as(note).save(transaction_context)
```

`revise_filing` runs that work through `context.transaction(work)`. It never calls
the subscriber directly. TeaQL invokes the registered callback after the real
transaction commits in the tested path; a rolled-back revision produces no
committed history event.

The snapshot includes the source's key, URI, digest, text and predecessor, plus a
locator such as `Statement of operations: revenue`. No parser infers these links.
The source hash binds the stored bytes, not the authenticity of a filing or URL.

## Append the event's snapshot to an independent archive

`HistoryStore` owns its SQLite schema; it is application infrastructure, separate
from generated TeaQL business tables. It accepts only the two tracked entity
types, rejects masked or truncated events, verifies the source text's digest and
requires the snapshot to agree with the event's changed fields.

Filing history is keyed by `(workspace, filing, revision_number)`. Repeating the
same captured event is a no-op. A different event for an occupied revision is a
conflict. Missing predecessors and skipped revisions fail rather than silently
creating a partial lineage. Records include the runtime actor, audit trace,
capture time, event fingerprint and previous record hash.

The subscriber does not re-read the live filing to assemble an older snapshot.
Source contents are copied into the filing revision, so an earlier revision keeps
its original source text even after later sources have been registered.

## Read back the history and source chain

The [demonstration](demo.py) writes three revisions and opens a separate reader
context. The runner invokes that reader again in a new Python process:

| Revision | Revenue in USD | Actor | Source |
| --- | ---: | --- | --- |
| 1 | 125,000.00 | analyst-alex | annual-original |
| 2 | 120,000.00 | reviewer-blair | annual-amendment-1 |
| 3 | 121,500.00 | analyst-alex | annual-amendment-2 |

The declared source chain is:

```text
annual-original -> annual-amendment-1 -> annual-amendment-2
```

Amounts remain integer cents in the captured JSON. The [receipt](verification-2026-12-10.json)
contains the actual output, source digests, test names, resolved packages and
generated-file check. Earlier actors remain attached to their revisions when
`auditor-casey` reads the archive.

## Recognize a capture gap

The live filing and the subscriber's archive use different commits. The real
failure scenario deliberately makes the subscriber fail: TeaQL raises
`GraphCommittedError`, while the new live value remains committed. Reading history
then raises `CAPTURE_GAP`. The service also detects a controlled direct generated
write that bypasses the revision envelope.

A callback is not a durable outbox. A process crash between the business commit
and archive write can lose an event. This example does not implement durable
capture, automatic redelivery, gap repair or exactly-once external effects. A
production design needs a qualified transactional outbox or another durable
capture mechanism, retries and reconciliation; do not blindly repeat the filing
write after a post-commit error.

Checksums detect the demonstrated corruptions, but a database operator can rewrite
records and recompute hashes. Retention, access governance, encryption, external
anchors and regulatory qualification require separate work. Safe event truncation
or masking must never be bypassed to recover protected fields. Large or confidential
filings need a governed source store and a smaller, versioned projection.

The history reader is bounded to 100 revisions and source traversal to 20 documents.
The case tests a serial filing workflow, not concurrent event ordering, a broker,
PostgreSQL/MySQL, other runtimes or an installed end-user filing product.
