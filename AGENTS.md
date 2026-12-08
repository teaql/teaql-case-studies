# TeaQL Case Studies

- Put each case in one root-level `NNN-descriptive-name` directory. Use the next
  unused three-digit ID, keep it stable, and update the root README index.
- A case is complete only when its README, implementation, verification receipt,
  and catalog entry have been committed, pushed, and included in `origin/main`.
  Passing checks on a task branch or opening a PR alone is not completion.
- Before reporting completion, verify the public `main` case directory, README,
  source, and linked receipt are accessible. Report the merged main commit and
  verification outcome. Public blog/guide links must not depend on an unmerged
  case branch. Dated evidence may pin a commit already included in main.
- Keep each case flat. Its README covers problem/source, design, run instructions,
  verification results, and scope/limitations. Prefer English for public content.
- Keep model, editable application code, fixtures, and the runner together. Use
  public or synthetic inputs; private messages and credentials are not case data.
- Follow the current TeaQL Agent Kit when building or changing a TeaQL application.
  Preserve model identity during migration. Do not edit generated domain code or
  discover generated APIs by searching its implementation; use current Assist.
- Verify examples with published, pinned dependencies. Local source overrides
  must be identified as separate development runs, never published-package passes.
- Report actual language/database/version coverage. A successful compile,
  generated workspace, or available provider does not prove business behavior.
- Preserve dated verification receipts and their source identities. Run to a new
  report path; never rewrite a historical pass as a current execution result.
- Before builds, inspect free space and output/cache paths. Use owned temporary
  directories with exit cleanup; keep compact reports, not build trees, virtual
  environments, copied dependencies, or databases. Do not clean shared caches or
  other sessions' outputs and services.
- Run the affected case verifier for runtime changes. Documentation-only changes
  need relevant link/source checks rather than unrelated native builds.
