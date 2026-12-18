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
Use `$scq-layout` for layout, component or geometry work. This repository's
own facts:

- **Branches.** `develop` is the integration branch: Issue branches start from
  it and PRs go into it. `main` changes only through a release promotion or a
  hotfix (`docs/releasing.md`).
- **Merging into `develop`.** The Lead merges, with a merge commit, after CI
  (`orcapen-ci`) and `cross-review-gate` pass and after reading the diff,
  without asking each time. Basis: I-LI on 2026-12-11, 「開工，之後不用再問」 and
  「除非有要決策的，不然就趕緊把 issues 解決掉。」 Product semantics, public
  contracts, scope beyond the Issue and scientific thresholds still go to I-LI.
- **Required checks.** Rulesets on `develop` and `main` require `orcapen-ci`
  and `cross-review-gate` and resolved review conversations; `main` accepts
  merge commits only. GitHub counts a skipped required check as passed, so
  `orcapen-ci` never skips (`.github/workflows/pr-ci.yml`), and the Lead still
  reads `gh pr checks` and the diff before every merge. Keep per-PR auto-merge
  off.
- **Code owner approval.** A pull request into `develop` that changes
  `AGENTS.md`, `docs/releasing.md` or `.github/CODEOWNERS` also needs I-LI's
  approving review as code owner (`.github/CODEOWNERS`, enforced by the
  `develop` ruleset). The Lead does not merge it before that, and says on the
  Issue that it waits for I-LI. Everything else, `.github/` included, merges on
  the two required checks. Basis: I-LI on 2026-12-19, asked which files' pull
  requests must wait for their own approval, chose 「只管規則檔（建議）」, that
  is `AGENTS.md` and `docs/releasing.md`, over adding `.github/` or keeping
  none. The Lead added `.github/CODEOWNERS` itself, so the list cannot change
  without the same approval. `main` has no such rule: what reaches it has
  already passed `develop`.
- **Closing Issues.** A merge into `develop` closes the Issues named in a
  paragraph of the PR description that holds only closing references, such as
  `Closes #12` on a line of its own with blank lines around it
  (`.github/workflows/close-issues-on-develop.yml`). Use it only for an Issue
  the PR finishes; otherwise write `Refs #N`, which closes nothing. Merges into
  `main` follow GitHub's own behavior.
- **Review.** Codex reviews every PR. Claude reviews a PR only when the Human
  or the Lead requests it with the `claude-review` label.
- **Issues** use the compact structure: goal, scope, what must not change,
  acceptance boxes and decisions for I-LI.
- **Architecture.** The Codebase Architecture entry is #147. Review it for one
  round while preparing each MINOR or MAJOR release.
- **CI and tests.** Slow tests and CI times are recorded in #178.

## Releases

Follow `docs/releasing.md` for versions, labels and release steps. Label every
PR into `develop` with its SemVer impact: `breaking`, `enhancement`, `bug` or
`documentation`; a PR that changes only repository tooling gets none. Label
the preparation, promotion and return-to-`develop` PRs of a release `release`,
which keeps them out of the generated release notes.

The Human (I-LI) delegated package releases to this repository's Architecture
Lead on 2026-12-18: merging promotion PRs into main, pushing `vX.Y.Z` tags and
publishing GitHub releases, after CI and cross-review-gate pass. Scope:
OrcaPen SC PDK package releases only; data releases, downstream pins and
external announcements stay with the Human.

I-LI extended the delegation on 2026-12-19 to release candidates: pushing
`vX.Y.ZrcN` tags on `develop` and publishing their prereleases, as
`docs/releasing.md` describes. Asked whether these are included, I-LI
answered 「也授權給你，繼續」.

## Code Review Rules

- Review against the Issue named on the PR's `Issue:` line; a named Issue
  that cannot be read leaves acceptance unverified. A PR with no `Issue:`
  line is small work that skipped the Issue: review it against its own
  description.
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
