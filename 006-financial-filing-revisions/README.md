# 006 — Financial filing revision history and provenance

## Problem and source

An analyst and reviewer amend a financial filing. A later reader needs each
revision's figures, original source text, source lineage, actor and reason.
TeaQL's optimistic entity version protects writes; the application must explicitly
define provenance and persist history from emitted events.

This case is motivated by [Colin McCrea's public question](https://x.com/colin_mccrea/status/2130908747589648550)
about version history and audit trails. All filings, amounts, identities and URLs
in [fixtures.json](fixtures.json) are synthetic. The discussion is a requirements
reference, not an endorsement.

## Design

[model.xml](model.xml) defines a workspace, source documents and a current financial
filing. Each filing write includes an explicit business revision number and full
snapshot containing source key, URI, content digest, exact text and predecessor.
[filing_service.py](filing_service.py) uses the generated Q/E and audited save APIs.

TeaQL automatically invokes the registered `on_safe_event` subscriber in the tested
published Python path. [history_store.py](history_store.py) validates that event's
snapshot and appends it to an application-owned SQLite archive. It never re-reads
the latest live row to infer older contents. The archive retains original actors,
audit reasons, capture times and source bytes, rejects gaps, and treats a replay of
the same captured event as a no-op.

The [developer walkthrough](walkthrough.md) explains the model, runtime registration,
revision service, subscriber, queries and failure boundaries. Generated files remain
unchanged. The history store and snapshot format are application code, not a new
built-in TeaQL document-versioning feature.

## Run

Prerequisites: Python with `venv` and `pip`, Rust/Cargo and network access.

```bash
cargo install cargo-teaql --version 2.0.14 --locked
git clone https://github.com/teaql/teaql-case-studies.git
cd teaql-case-studies
python3 006-financial-filing-revisions/verify.py
```

The runner evaluates the model, generates `python-web-fastapi`, obtains current
progressive Assist, installs the [pinned published dependencies](dependencies.txt),
compiles the application and runs [thirteen scenarios](example.py). It then executes
[demo.py](demo.py) in separate writing and reading processes. Temporary generation,
environment and database outputs are removed on exit.

Use `--report /path/to/a-new-report.json` for a new receipt; existing receipts are
never overwritten. For agent runs, `TEAQL_SKILL_DIR` selects a current installed
`build-teaql-app` Skill and runtime provenance helper. Without it, the temporary
submitted model uses unknown caller metadata while retaining the model UUID. See
the walkthrough for endpoint selection and the exact setup boundary.

## Verification results

The [2026-12-10 receipt](verification-2026-12-10.json) records **13 passed, 0 failed**
using Python **3.15.0**, published TeaQL Python **0.7.0**, SQLite and CLI **2.0.14** on
macOS. Evaluation returns **0 errors, 0 warnings, 0 suggestions**. All **21 generated
files** remain unchanged. The independent reader process returns the same three
revisions and source chain. The runner removed about **65.4 MiB** of scratch data.

The captured revisions are USD 125,000.00 → 120,000.00 → 121,500.00, with actors
`analyst-alex` → `reviewer-blair` → `analyst-alex`. Each keeps its own source digest
and bytes. Tests also cover native stale-write rejection, rollback without a history
event, replay/conflict handling, workspace-scoped reads, revision gaps, source and
snapshot corruption, and a real post-commit subscriber failure. Masked/truncated
event rejections are explicitly modified-event subscriber controls, not a fresh
qualification of all runtime privacy policies.

## Scope and limitations

- The runtime emits events; the model, revision envelope, subscriber and archive
  provide this case's history. A direct generated write can bypass the envelope;
  the controlled test detects a history gap, not a rollback of that committed write.
- The synchronous callback runs after commit in this tested path. A subscriber
  failure or crash can leave the filing committed without its archived revision.
  The reader reports `CAPTURE_GAP`. Durable outbox capture, automatic retries,
  reconciliation and event-ordering guarantees are separate work.
- Registered sources are new documents in this application flow. Neither database
  is protected against an operator rewriting storage. Source SHA-256 and linked
  record hashes detect the tested corruptions; they are not externally anchored
  tamper evidence, proof of document authenticity or regulatory qualification.
- Inputs are small public synthetic texts. Safe event projection is bounded at
  4,096 characters per value. Masked/truncated snapshots are rejected; large or
  confidential sources need a governed storage/projection design.
- Reads are bounded to 100 revisions and 20 source predecessors. The workflow is
  serial. Other providers/runtimes, concurrent delivery, production authentication,
  retention and an HTTP filing product are not qualified by this run.
- The hosted generator is mutable. Packages are pinned; a future incompatible
  generator must fail a new run instead of changing this historical receipt.
