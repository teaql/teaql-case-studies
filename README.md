# TeaQL Case Studies

Runnable business scenarios built with TeaQL, with source code, repeatable
checks, and recorded results. Start with the case closest to your problem.

| ID | Case | Question | Verified scope |
| --- | --- | --- | --- |
| 001 | [Parent-confirmed school RSVP](001-parent-confirmed-rsvp/) | How can an agent import a school event while leaving attendance confirmation to a parent? | TeaQL Python 0.7.0 + SQLite; 10/10 scenarios on 2026-12-07; [results](001-parent-confirmed-rsvp/README.md#verification-results) |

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
