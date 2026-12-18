<!-- Differs from the internal template in two places, for this repository:
1. The link line explains Closes versus Refs, because a merge into develop
   closes Closes/Fixes/Resolves Issues here (close-issues-on-develop.yml).
2. It asks for the SemVer impact label that docs/releasing.md requires.
Reviewers read the Issue from the line below; keep it even when the PR body
also says "Closes". Small, clear work that skips the Issue (github-flow)
deletes both reference lines. -->
Issue: <https://github.com/OWNER/REPO/issues/N>

<!-- Use Closes #N only for an Issue this merge finishes: merging into develop
or main then closes it. Into develop, Closes #N closes only as a paragraph of
its own, as below, with blank lines around it; in a sentence, list, quote or
code it closes nothing. Keep Refs #N for partial delivery, pending acceptance
(for example "appears in release X", closed after the release) and
dependencies; Refs #N never closes. -->
Refs #N

<!-- Add one impact label before Ready: breaking, enhancement, bug or
documentation (docs/releasing.md). -->

## Acceptance

<!-- One box per acceptance criterion of the Issue, ticked with its evidence.
Claude review is opt-in only, including high-risk PRs. Add `claude-review`
only when the Human or the Lead explicitly requests it on the Issue or PR;
carry their explicit Issue request here, never auto-label for risk or size. -->
- [ ] <criterion> — <evidence: test, screenshot, CI run, log line>

## Boundaries

<!-- Review findings answered `document` or `observe` (github-flow Two-stage
findings), one line each, so the Human sees what this PR declares outside the
supported use. Empty if none. -->
- <condition> — document: <where it is stated> | observe: <precondition and evidence; link follow-up if needed>

## CI change

<!-- Only when .github/ or CI config changes. Plain words for the Human:
what runs on which event before and after, the expected time change, and
what could break. -->

## Open decisions

<!-- Anything the Human must decide goes on the linked Issue's panel
(issue-structure P-8); link each item here. Empty if none. -->
