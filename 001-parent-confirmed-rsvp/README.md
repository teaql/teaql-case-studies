# 001 — Parent-confirmed school RSVP

## Problem and source

A family assistant extracts a field-trip date from a school email and adds it
to the calendar. Before telling the school that a child will attend, it must
ask an authorized parent to confirm the exact reply.

This case comes from [Oraki's public question on X](https://x.com/oraki_ai/status/2128306481732972621).
All household, member, school, and message data is synthetic. The
[article](https://teaql.io/blog/parent-confirmation-school-rsvp/) explains the
design, and the [guide](https://teaql.io/docs/cookbook/parent-confirmed-rsvp/)
provides a longer walkthrough.

## Design

The [model](model.xml) separates a `school_event` from an `rsvp_request`.
Importing the event leaves the request pending. The application then follows:

```text
PENDING → parent reviews and confirms → APPROVED → recheck → QUEUED
```

[rsvp_service.py](rsvp_service.py) contains three application functions:

- `preview` returns the exact child, trip, reply, destination, and action digest.
- `confirm` resolves the parent from trusted context, checks authority, and
  saves approval of that digest in a transaction.
- `prepare_delivery` reloads current records, rechecks authority and the digest,
  and prepares one command. Repeating an unchanged queued request returns
  `ALREADY_QUEUED` without another write.

TeaQL generates the domain query, expression, and mutation APIs and executes
the database operations. The application defines parent authority, approval
contents, and the delivery-service boundary. A matching hash identifies the
reviewed contents; authentication and authorization establish who may approve.

## Run

Prerequisites: Python with `venv` and `pip` (the recorded run uses Python
3.15.0), and `cargo-teaql` **2.0.14**. Installing the CLI requires Rust/Cargo.
Generation and dependency installation require network access.

```bash
git clone https://github.com/teaql/teaql-case-studies.git
cd teaql-case-studies
cargo install cargo-teaql --version 2.0.14 --locked
python3 001-parent-confirmed-rsvp/verify.py
```

The runner evaluates [model.xml](model.xml), requires zero errors, warnings,
and suggestions, generates `python-web-fastapi`, installs it using the exact
[dependency constraints](dependencies.txt), compiles the application, and runs
the [ten SQLite scenarios](example.py). It checks that generated files remain
unchanged and removes the generated workspace, environment, and databases on
exit. The website repository and its npm dependencies are unnecessary.

Expected output includes:

```text
Model Ready — evaluation: 0 errors, 0 warnings, 0 suggestions
PASS compile
PASS sqlite-scenarios
```

The final JSON includes `"status": "PASS"`, ten passed tests, zero failed
tests, resolved runtime `0.7.0`, and `"scratch_removed": true`.

Use `--report /path/to/a-new-report.json` to save a compact receipt. An existing
report is rejected rather than overwritten. Agents following the
[TeaQL Agent Kit](https://github.com/teaql/teaql-agent-kit) can set
`TEAQL_SKILL_DIR` to their installed `build-teaql-app` directory for current
caller-provenance stamping. Without it, the temporary submitted copy uses
`unknown` actor fields and preserves the model UUID; the checked-in model is
unchanged. Model content is sent to `https://api.teaql.io/latest/` by default;
`--endpoint-prefix` selects another compatible service.

## Verification results

The [2026-12-07 standalone run](verification-2026-12-07.json) passes **10/10
scenarios** using this repository's runner, Python **3.15.0**, TeaQL Python
**0.7.0**, and CLI **2.0.14**. Evaluation has zero errors, warnings, and
suggestions; all 25 generated files remain unchanged. The temporary workspace
was removed after the run (about 53 MiB).

The unchanged application and model have a retained
[2026-12-03 Python/SQLite receipt](verification-2026-12-03.json): **10 passed,
0 failed**, TeaQL Python **0.7.0**, CLI **2.0.14**.

The scenarios cover a calendar-only import, parent confirmation and replay,
child-account denial, cross-household denial, an outdated preview, a changed
trip or recipient, revoked authority, an unprivileged delivery caller, and
rollback after a queue write. Some tests exercise multiple checks. Rollback
is checked through a separate read-only SQLite connection.

The retained receipt was copied byte-for-byte from the website example at
commit `e95be1a9c1526c8aa01e9321df45a8d617019d17`. Its hashes still match
`model.xml`, `rsvp_service.py`, `example.py`, and `dependencies.txt` here. It
records the original website run, not execution of this repository's adapted
runner. New runs have their own dated receipts.

The case's GitHub Actions workflow also runs it against the hosted generator
and published Python packages when this case changes. Its downloadable receipt
records that CI execution separately from the committed results above.

## Scope and limitations

- The endpoint is **command preparation (`QUEUED`)**. Email delivery, school
  forms, production authentication, and a confirmation UI are separate work.
- The fixture grants household-level parent authority. Products needing
  child-specific guardian relationships must model and enforce those rules.
- Approval is rechecked against changed contents and revoked authority. This
  case does not establish an interleaved two-session approval race or
  exactly-once external delivery.
- Replay covers the same RSVP state transition. An external sender needs
  immutable payloads, durable delivery tracking, destination idempotency, and
  a rule for changes after queueing. Database rollback cannot recall an email.
- `MUTATION-POLICY-001` warnings identify the generated default mutation policy.
  The confirmation rules here are application-service checks.
- Python + SQLite is the verified combination. PostgreSQL/MySQL and other
  languages require native implementations and equivalent checks.
- The default generator endpoint is mutable. Dependency constraints remain
  pinned; a future incompatible generator should fail this runner and produce
  a separate result, rather than silently change the historical qualification.
