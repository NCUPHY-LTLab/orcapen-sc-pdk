# OrcaPen SC PDK Agent Instructions

This public `NCUPHY-LTLab/orcapen-sc-pdk` repository owns product source and
documentation. Private layouts, parameters, notebooks and evidence stay
private. QPDK is reference material; SCGSim owns reusable solver, runtime and
result behavior.

## Task-Scoped Reading

Read only the sources relevant to the task:

- `README.md` for repository orientation.
- `pyproject.toml` for packaging or dependencies.
- `orcapen_sc_pdk/pdk.py` for registries or factories.
- `orcapen_sc_pdk/tech.py` for layers or stack definitions.
- `docs/home/pdk-responsibilities.md` for package boundaries.
- `docs/features/scgsim-integration.md` for SCGSim integration or notebook work.
- `docs/contributing/rules.md` (the construction rules) for cell geometry work.
- `LESSONS.md` for supported layout parameter scope, cross-repository
  documentation links and SCGSim handoffs.

Before a managed simulation, read the operator's local simulation operations
guide. Use its work directory and, for a heavy local Palace solve, export its
shared `PALACE_LOCK_FILE` in the launching shell. If either required setting
is unavailable, stop and ask the operator. Keep site settings outside Git.
See [local launch settings](notebooks/ComponentSimulation/GroundedSquarePadQubit/electrostatic_benchmark/README.md#shared-linux-hosts)
for coverage and standalone use.

Package usage starts at `docs/usage/index.md`.

## Implementation and Documentation

Keep one writer per overlapping path or hunk. Preserve existing work, valid
results and the running Preview. A change includes its directly related
documentation and tests under the Human-authorized scope; removing a feature
also includes its obsolete dedicated tests. Keep real failures visible rather
than skipping checks or weakening assertions or coverage.

## Shared Policy and Delivery

Use `$github-flow` for branches, allowed paths, CI, PRs, review and delivery.
Use `$scq-layout` for layout, component or geometry work.
Until this repository's required checks and `cross-review-gate` are verified
and enforced, retain the current CI and existing authorized merge process; do
not enable per-PR auto-merge. After that gate is verified and enforced, follow
the shared GitHub Flow merge process.

## Releases

Follow `docs/releasing.md` for versions, labels and release steps. Label every
PR with its SemVer impact: `breaking`, `enhancement`, `bug` or `documentation`.

The Human (I-LI) delegated package releases to this repository's Architecture
Lead on 2026-12-18: merging promotion PRs into main, pushing `vX.Y.Z` tags and
publishing GitHub releases, after CI and cross-review-gate pass. Scope:
OrcaPen SC PDK package releases only; data releases, downstream pins and
external announcements stay with the Human.

## Code Review Rules

- Review against the Issue named on the PR's `Issue:` line; a PR with no
  readable Issue has unverified acceptance.
- Review in two stages. First look for counterexamples from the change's
  normal entry points, including combinations that break assumptions (two
  valid inputs paired wrongly, two calls writing one output target, a result
  that passes quality but exceeds a limit the caller set). Then weigh each
  against the Issue, the public docs and the callers you can see.
- Each finding states the condition that reproduces it, what the code does,
  the code or assumption that causes it, and a proposed disposition with its
  basis: `fix` (a supported use breaks a promised behavior), `document` (the
  formal flow guarantees a precondition nothing states) or `observe` (no
  known caller reaches it). "Callers outside this repository not checked" is
  a valid basis.
- Flag as P1: a supported use breaking an acceptance criterion, a public
  contract, data or security, or Human-confirmed UI; an out-of-scope input
  that silently produces a plausible but wrong result; a test double
  standing in for the result being claimed (a real solver, database,
  authorization or integration). A counterexample outside the supported use
  is not P1 by itself.
- Test doubles that isolate dependencies are fine; call counts are fine when
  the count is the contract. Do not ask for checks the Issue does not need.
- A CI change must say in the PR what runs when, before and after, the
  expected time change and what could break.
