---
title: "Releases"
sidebar: development
---

Every change merged into `develop` reaches users in a numbered release. This
page is the complete procedure: how to choose the version number, then the
steps that promote `develop` to `main`, tag `main` and publish the package and
its documentation as a GitHub release. The repository's Architecture Lead, the
agent session that maintains this repository, runs every step
([who runs releases](#who-runs-releases)).

There are three paths:

- **PATCH or MINOR:** the [release steps](#release-steps) 1 to 9.
- **MAJOR:** a [release candidate](#major-releases-start-with-a-release-candidate)
  first, then steps 2 to 9.
- **Hotfix:** a PATCH built from the last release's tag, when `develop`
  already holds changes that must not ship yet ([hotfix](#hotfix)).

## Version numbers {#version-numbers}

The version follows [Semantic Versioning](https://semver.org/) with one
promise about layouts: **the same parameters draw the same layout.** If a cell
called with the same parameters draws different geometry, uses different
layer numbers or has different ports, the release is MAJOR. The one exception
is a fix to geometry that broke a rule this PDK's own documentation states,
such as the [construction rules](contributing/rules.md): that fix is a PATCH,
and its release notes list the layouts to rebuild. Everything else follows
the table.

| Bump | When | Example from this Library |
| --- | --- | --- |
| MAJOR | The same parameters draw different geometry, layer numbers or ports; or users must change their code or environment: a cell removed or renamed, an input that used to be accepted now refused, an incompatible dependency update. | 3.0.0 made the `launcher` lumped-port sheet 2 µm narrower than the pad (geometry), added `net:<id>` ports to cells with component semantics (ports) and removed `straight`; 2.0.0 changed the GDS pair of every die and face layer (layer numbers). |
| PATCH, rule fix | The old geometry broke a rule this PDK documents. The notes list the layouts to rebuild. | `resonator(route_to_qubit_resonator_segment=True)` derived its etch before the route and cut the route's metal, against [R13](contributing/companion-layers.md#r13). Under this promise the fix is a PATCH, and layouts built with that option are rebuilt. |
| MINOR | Something is added and existing use draws the same layout. | A new cell, such as the floating square pad qubit, or a new function, such as `tech.custom_layer_level`. |
| PATCH | Fixes that leave every working layout unchanged, and documentation. | 3.0.1: the s-bend and all-angle routing strategies, which failed with their default arguments, now route. |

A release whose pull requests change only documentation and repository tooling
(CI, tests, scripts that are not part of the package) is a PATCH. Tooling
changes reach `main`, and so take effect there, only through a release.

## Labels {#labels}

Every pull request into `develop` gets one impact label before review:
`breaking` (MAJOR), `enhancement` (MINOR), or `bug` or `documentation`
(PATCH). A pull request that changes only repository tooling gets none. The
highest label among the pull requests merged since the last `vX.Y.Z` tag
decides the bump.

[`.github/release.yml`](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/main/.github/release.yml)
groups GitHub's generated list of pull requests by these labels; a pull
request without one appears under "Other changes". The pull requests that
only move a release along, preparation (step 2), promotion (step 3) and the
return to `develop` (step 9), are labeled `release` instead, which leaves them
out of the list.

```bash
gh pr edit <pr> --add-label documentation   # add a label to an open pull request
```

## Before you start

Run every command from a checkout of this repository, in one shell, so the
variables carry from step to step. `PREVIOUS` is the latest package release,
the release marked Latest; `VERSION` is the release being made.

```bash
git fetch origin --tags
PREVIOUS=$(gh release view --json tagName --jq '.tagName | ltrimstr("v")')
git log --oneline --first-parent "v$PREVIOUS"..origin/develop
gh run list --branch develop --event push --commit "$(git rev-parse origin/develop)"
```

The log lists the merges since the last release; release when it is not empty.
Every run in the run list must end in `success`. A run that was cancelled
because a newer commit replaced it does not count; look at the runs of the
head commit above.

The push checks on `develop` can still be running when you start. Steps 1 and
2 may begin meanwhile. If a check fails, stop the release and fix `develop`
first. Step 3 does not wait for the push checks that merging the preparation
pull request starts: the promotion pull request's head is that same commit,
and its own checks, the merge condition of step 4, run the same jobs.

Write the draft files the steps name (`release-issue.md`, `prepare.md`,
`notes.md`, `promotion.md`, `sync.md`, `body.md`) in a directory outside the
checkout, so that no `git` command can pick them up. `DRAFTS` names it, and
every command below reads and writes a draft as `"$DRAFTS/<name>.md"`. Files
that an earlier release left there may be overwritten; steps 1 and 2 replace
their drafts with fresh copies of the skeletons in
[`.github/release/`](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/tree/develop/.github/release).

```bash
DRAFTS="$HOME/orcapen-release-drafts"
mkdir -p "$DRAFTS"
```

A skeleton marks each place to fill in with a placeholder in double braces: a
variable's name, such as {{VERSION}}, or what to write there, such as
{{the line it printed}}. The copy commands fill {{VERSION}}, {{PREVIOUS}} and
{{ISSUE}} from the shell variables; replace every other placeholder by hand.
This lists the placeholders still left in a draft; for a finished draft it
prints nothing:

```bash
grep -nF '{{' "$DRAFTS/<name>.md"
```

Keep one shell for the whole release. If a new shell is unavoidable, set again
every variable the remaining steps read:

- `DRAFTS`, above;
- `VERSION` and `ISSUE`, set in step 1 (the release-candidate section sets
  `VERSION` for a release candidate);
- `PREVIOUS`, set above: the release that was Latest when you started, not
  the result of running the lookup again after publishing, which names
  `VERSION`;
- `RUN`, the workflow run id that step 6 sets (step 2 of the release-candidate
  section for a release candidate), and `PAGES_RUN`, set in step 5 and read
  only to rerun a failed Pages run.

## Release steps {#release-steps}

### 1. Open the release Issue {#open-the-release-issue}

Preview the generated list. Its highest group decides the bump
([labels](#labels)): "Breaking changes" is MAJOR, "New features" MINOR, and
"Fixes" or "Documentation" PATCH. "Other changes" holds the pull requests
without a label, which do not raise the bump, so "Other changes" alone means a
PATCH. Set `VERSION` to the
result. Steps 2 to 9 read `VERSION` and `ISSUE`, which this step sets;
"Before you start" lists what to set again if you must open a new shell.

```bash
gh api repos/NCUPHY-LTLab/orcapen-sc-pdk/releases/generate-notes \
  -f tag_name=next -f target_commitish=develop \
  -f previous_tag_name="v$PREVIOUS" --jq .body
VERSION=3.0.2    # the release being made
```

The Issue's body starts from the skeleton
[`.github/release/release-issue.md`](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/develop/.github/release/release-issue.md),
in Traditional Chinese like every Issue in this repository. Copy it into the
draft and fill the version numbers:

```bash
git show origin/develop:.github/release/release-issue.md |
  sed -e "s/{{VERSION}}/$VERSION/g" -e "s/{{PREVIOUS}}/$PREVIOUS/g" \
  > "$DRAFTS/release-issue.md"
```

Replace the other placeholders; each says what to write: the bump, its label,
the pull requests in the list above, the #147 line, what must not change and
the decisions left open. When
`grep -nF '{{' "$DRAFTS/release-issue.md"` prints nothing, open the Issue.
`gh issue create` prints the new Issue's URL, and `sed` keeps its number:

```bash
ISSUE=$(gh issue create --title "OrcaPen SC PDK $VERSION" \
  --body-file "$DRAFTS/release-issue.md" | sed 's|.*/||')
echo "$ISSUE"    # the release Issue's number
```

For a MINOR or MAJOR release, first review the architecture entry,
[#147](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/issues/147), for one
round and record the result there. For a MAJOR release, continue with
[the release candidate](#major-releases-start-with-a-release-candidate).

### 2. Prepare `develop` {#prepare-develop}

`pyproject.toml` holds the only hand-written version. The docs build writes
it into the pages, the version menu and the badge; a test finds every place in
`README.md` and the docs sources that names a different version.

```bash
git switch -c "release/$ISSUE-prepare-$VERSION" origin/develop
```

1. **Version.** `uv version` sets `version` in `pyproject.toml` and updates
   `uv.lock` in the same step; it changes nothing else. `--no-sync` leaves
   your environment alone. It reports `orcapen-sc-pdk $PREVIOUS => $VERSION`.

   ```bash
   uv version --no-sync "$VERSION"
   ```

2. **README.** Change every `$PREVIOUS` in `README.md` to `$VERSION`, then
   run the version test; if it reports another line, change it and run the
   test again until it passes.

   ```bash
   PREVIOUS="$PREVIOUS" VERSION="$VERSION" \
     perl -pi -e 's/\Q$ENV{PREVIOUS}\E/$ENV{VERSION}/g' README.md
   uv run python -m pytest tests/test_docs_versioning.py -k VersionSourceTests
   ```

3. **Versions pages.** In `docs/home/versions.md` and
   `docs/zh-TW/home/versions.md`, add a row for `PREVIOUS` (the release that
   was Latest until now) directly under the current row. The command copies
   the first row below the current row, from the same page (it is the release
   before `PREVIOUS`), changes its version to `$PREVIOUS` everywhere in the
   copy and inserts the copy between the current row and that row. Each page
   keeps its own wording: the English row links the `/v$PREVIOUS/en/`
   edition, the Chinese row `/v$PREVIOUS/`. Run it once; `git diff --stat`
   then shows one added line on each page.

   ```bash
   PREVIOUS="$PREVIOUS" perl -pi -e '
     if ($copy_next) {   # the row of the release before PREVIOUS
       ($old) = /^\| (\S+) \|/;
       ($row = $_) =~ s/\Q$old\E/$ENV{PREVIOUS}/g;
       print $row;       # its copy, naming PREVIOUS, goes above it
       $copy_next = 0;
     }
     $copy_next = 1 if /^\| \{\{< var version >\}\}/;   # the current row
   ' docs/home/versions.md docs/zh-TW/home/versions.md
   git diff --stat docs/home/versions.md docs/zh-TW/home/versions.md
   ```
4. **Earlier documentation.** Append the archive of `PREVIOUS` (not of
   `VERSION`) as the last entry of `docs/releases-history.json`. Pages downloads each listed
   archive and serves it under `/v<version>/`
   ([Documentation & Website](docs-publishing.md#preserve-released-documentation)).
   This reads the SHA-256 from that release's `SHA256SUMS` and appends the
   entry; `git diff` then shows only the new entry:

   ```bash
   SHA=$(gh release download "v$PREVIOUS" --pattern SHA256SUMS --output - |
     awk '$2 == "docs-site.tar.gz" {print $1}')
   jq --arg v "$PREVIOUS" --arg sha "$SHA" \
     '. + [{version: $v, tag: "v\($v)", asset: "docs-site.tar.gz", sha256: $sha}]' \
     docs/releases-history.json > "$DRAFTS/history.json" &&
     mv "$DRAFTS/history.json" docs/releases-history.json
   ```

   The entry, here for `PREVIOUS` 3.0.0 (made while releasing 3.0.1):

   ```json
   {
     "version": "3.0.0",
     "tag": "v3.0.0",
     "asset": "docs-site.tar.gz",
     "sha256": "e37d386838e46c5939f4d79ff4464028b4e84f0f00508ae7ddb53e04559e283a"
   }
   ```

5. **For a MAJOR release,** an "Upgrading from N.x" section on both Versions
   pages (anchor `#upgrading-from-Nx`) with every breaking change and what
   users change, linked from Get Started, Overview and the README.
6. **Pinned links.** Check that links to fixed external versions resolve. The
   new tag does not exist yet, so its links are listed as skipped, not
   requested. The edition of `PREVIOUS` that item 3 just linked is served only
   after this release is deployed, so its two links, one on each Versions
   page, fail here with 404 and the command exits 1. That is expected. Every
   other link must answer. Step 8 runs the check again after deployment, and
   there nothing may fail. This item's evidence is the summary line and the
   two failing lines.

   ```bash
   uv run python scripts/check_pinned_links.py --skip-current-version
   ```

The pull request's body starts from the skeleton
[`.github/release/prepare-pr.md`](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/develop/.github/release/prepare-pr.md).
Copy it into the draft and fill the version numbers and the Issue:

```bash
git show origin/develop:.github/release/prepare-pr.md |
  sed -e "s/{{VERSION}}/$VERSION/g" -e "s/{{PREVIOUS}}/$PREVIOUS/g" \
    -e "s/{{ISSUE}}/$ISSUE/g" > "$DRAFTS/prepare.md"
```

The skeleton follows the pull request template. It writes `Refs`, never
`Closes`, for the release Issue, which stays open until step 8. Under
Acceptance it has one box for each of items 1 to 6 above, numbered as the
item, then a Diff box and a Checks box. Delete the boxes of items that do not
apply and keep the other numbers: a release candidate deletes 3 and 4, and
only a MAJOR release keeps 5. Fill each remaining box but Checks: replace its
placeholders with the evidence they name, the command's output line, and tick
it. Boundaries stays empty unless a review finding was answered `document` or
`observe`; CI change and Open decisions say "None." unless something applies.
The [release notes](#release-notes) end the body, between their two marker
lines. CI first runs when the pull request opens, so the Checks box keeps its
placeholder until then: before you open the pull request,
`grep -nF '{{' "$DRAFTS/prepare.md"` prints that line only.

Commit, push and open the pull request. Add exactly the files listed below
with the merge conditions, not `git commit -a`.

```bash
git add pyproject.toml uv.lock README.md docs/home/versions.md \
  docs/zh-TW/home/versions.md docs/releases-history.json
```

For a MAJOR release, also add the four pages that item 5 links from:

```bash
git add docs/getting-started.md docs/zh-TW/getting-started.md \
  docs/index.qmd docs/zh-TW/index.qmd
```

Write the commit message like the repository's other commits; an agent adds
its usual co-author line, and nothing else is needed.

```bash
git commit -m "Prepare develop for OrcaPen SC PDK $VERSION (#$ISSUE)"
git push -u origin "release/$ISSUE-prepare-$VERSION"
gh pr create --base develop --label release \
  --title "Prepare develop for OrcaPen SC PDK $VERSION" \
  --body-file "$DRAFTS/prepare.md"
```

`gh pr create` opens the pull request Ready, not as a draft, so CI and the
Codex review start at once. Once both required checks have finished, this
prints the two lines the Checks box cites: the `orcapen-ci` run and the
`cross-review-gate` result, which names the commit Codex reviewed.

```bash
gh pr checks <pr> --json name,state,link,description \
  --jq '.[] | select(.name == "orcapen-ci" or .name == "cross-review-gate")
    | "\(.name) \(.state) \(.link) \(.description)"'
```

Put the two lines in the draft's Checks box in place of its placeholder, tick
it and update the description; editing it starts no CI run. After a fix round
(below), cite the new run the same way.

```bash
gh pr edit <pr> --body-file "$DRAFTS/prepare.md"
```

Merge it with a merge commit when all three hold:

- `gh pr checks <pr>` lists `orcapen-ci` and `cross-review-gate` as `pass`. It
  lists other checks too, such as `signal`; only these two are required.
  `orcapen-ci` appears only after the other jobs finish.
  `cross-review-gate` reports only after the Codex review is posted. The
  checks take about 20 minutes, so a wait of that length is normal. Watch them
  with `gh pr checks <pr> --watch`.
- `git diff --stat origin/develop...HEAD` lists only `pyproject.toml`,
  `uv.lock`, `README.md`, the two Versions pages and
  `docs/releases-history.json`, plus, for a MAJOR release,
  `docs/getting-started.md`, `docs/index.qmd` and their `docs/zh-TW/` twins,
  which link the upgrade section. A release candidate leaves out
  `docs/releases-history.json`.
- The description is complete:
  `gh pr view <pr> --json body --jq .body | grep -nF '{{'` prints nothing,
  and the release notes keep every heading of the skeleton.

When Codex or a reviewer raises a finding, make a fix round. A plain push does
not start a new Codex review, so do all of this:

1. Answer each finding on the pull request and resolve its conversation. The
   rulesets require every conversation to be resolved before a merge.
2. Convert the pull request to a draft (`gh pr ready <pr> --undo`).
3. Push the fixes.
4. Mark the pull request Ready again (`gh pr ready <pr>`). Codex reviews again
   when it becomes Ready.

Editing the pull request description starts no CI run. CI starts when a pull
request is opened, reopened, pushed to or marked Ready, so each fix round runs
the checks again, about 20 minutes.

```bash
gh pr merge <pr> --merge
```

### 3. Open the promotion pull request

Open it as soon as the preparation pull request is merged. Do not wait for
the push checks that the merge starts on `develop`: the promotion pull
request's head is that same commit, and its own `orcapen-ci` and
`cross-review-gate`, the merge condition of step 4, check the same content.

```bash
gh pr create --base main --head develop --label release \
  --title "Promote develop to main: OrcaPen SC PDK $VERSION" \
  --body-file "$DRAFTS/promotion.md"
```

Use the pull request template. Link the release Issue on its `Issue:` line and
write `Refs #$ISSUE`, so the Issue stays open until step 8. The six headings
below replace the template's Acceptance list, and the evidence goes under
**Validation**, as in the 3.0.2 promotion pull request. The body states:

- **Version and intent:** the version, the bump and why.
- **Supported consumers:** who uses this release and how they install it.
- **Compatibility and migration:** the breaking changes and the upgrade
  section, or "none".
- **Validation:** CI on the combined head and anything else checked.
- **Limits:** what the release does not cover, and known open problems.
- **Privacy check:** the diff and the body contain no private names, paths,
  hosts or data.

### 4. Merge it

```bash
gh pr checks <promotion-pr>
gh pr merge <promotion-pr> --merge
```

Merge only when `orcapen-ci` and `cross-review-gate` show `pass`; they take
about 20 minutes. Use a merge commit: a squash or rebase would put commits on
`main` that `develop` lacks, and later promotions would conflict.

The head of a promotion pull request is `develop`, so a push to the
preparation branch does not change it. When a review finding on a promotion
pull request needs a change: answer the finding and resolve its conversation
as in step 2, convert the promotion pull request to a draft
(`gh pr ready <promotion-pr> --undo`), merge the fix into `develop` through its
own pull request, and mark the promotion pull request Ready
(`gh pr ready <promotion-pr>`) once its head includes the fix. CI and the Codex
review run again when it becomes Ready. A hotfix pull request has its own head;
see [hotfix](#hotfix).

From here to step 6, work without a break: once Pages deploys, the live site
tells users to install `v$VERSION`, which does not exist until step 6 pushes
it.

### 5. Wait for the Pages deployment

```bash
git fetch origin
PAGES_RUN=$(gh run list --workflow pages.yml --branch main \
  --commit "$(git rev-parse origin/main)" --json databaseId --jq '.[0].databaseId // empty')
test -n "$PAGES_RUN" && gh run watch "$PAGES_RUN" --exit-status
```

The watch must end in `success`; the release workflow refuses a tag without
it. If `PAGES_RUN` is empty, the run has not started yet; list it again after a
few seconds.

### 6. Tag `main`

Tag `main` HEAD with a lightweight tag, as earlier releases were:

```bash
git tag "v$VERSION" origin/main
git push origin "v$VERSION"
RUN=$(gh run list --workflow release.yml --branch "v$VERSION" --json databaseId --jq '.[0].databaseId // empty')
test -n "$RUN" && gh run watch "$RUN" --exit-status
```

The push starts **Prepare release** (`.github/workflows/release.yml`). It
checks that the tag is exactly `vX.Y.Z`, equals the `pyproject.toml` version
and points at `main` HEAD, and that a `main` Pages run succeeded for that
commit. It then packages that run's site as `docs-site.tar.gz`, builds the
wheel and sdist, writes `SHA256SUMS` and uploads all four as the artifact
`release-candidate-v$VERSION`. If `RUN` is empty, list the run again after a
few seconds. Start step 7 once the watch ends in `success`.

### 7. Publish the GitHub release

Take the notes from the merged preparation pull request of step 2:

```bash
gh pr view <prepare-pr> --json body --jq .body | tr -d '\r' |
  sed '1,/^<!-- release-notes:start -->/d; /^<!-- release-notes:end -->/,$d' \
  > "$DRAFTS/notes.md"
ASSETS=$(mktemp -d)
gh run download "$RUN" --name "release-candidate-v$VERSION" --dir "$ASSETS"
(cd "$ASSETS" && shasum -a 256 -c SHA256SUMS)
gh release create "v$VERSION" --verify-tag --latest \
  --title "OrcaPen SC PDK $VERSION" \
  --notes-file "$DRAFTS/notes.md" --generate-notes --notes-start-tag "v$PREVIOUS" \
  "$ASSETS/docs-site.tar.gz" "$ASSETS"/dist/* "$ASSETS/SHA256SUMS"
```

`--generate-notes` appends the label-grouped list of pull requests since the
previous package tag. `--latest` keeps the package release marked Latest even
when a data release is newer.

### 8. Check the release

```bash
curl -fsS https://ncuphy-ltlab.github.io/orcapen-sc-pdk/docs-release.json
curl -fsS https://ncuphy-ltlab.github.io/orcapen-sc-pdk/askr-versions.json
curl -fsS https://ncuphy-ltlab.github.io/orcapen-sc-pdk/en/askr-versions.json
gh release view "v$VERSION"
```

`docs-release.json` reports `packageVersion` `$VERSION`. Both version menus
list `$VERSION` as latest and every earlier edition; open one, such as
`/v$PREVIOUS/en/`. The release shows the four files.

Then install the tag in a clean project, activate the PDK and build one cell.
The parentheses keep the shell in the repository:

```bash
(
  cd "$(mktemp -d)" &&
  uv init --quiet --python 3.12 &&
  uv add --quiet "orcapen-sc-pdk @ git+https://github.com/NCUPHY-LTLab/orcapen-sc-pdk.git@v$VERSION" &&
  uv run python -c '
import importlib.metadata
import gdsfactory as gf
from orcapen_sc_pdk.pdk import activate

activate()
cell = gf.get_component("launcher")
print(importlib.metadata.version("orcapen-sc-pdk"), cell.name, sorted(p.name for p in cell.ports))
'
)
```

It prints `$VERSION`, the cell name and `['o_lumped', 'o_neck', 'o_pad']`.
Then request every pinned link, including this release's own tag links:

```bash
uv run python scripts/check_pinned_links.py
```

It ends with `0 failed`; otherwise it prints the file, line and URL of each
link that did not answer 200. Record the three results on the release Issue
and close it.

### 9. Bring `main` back to `develop`

```bash
git fetch origin
git diff --stat origin/develop...origin/main
```

After a normal release this prints nothing: the promotion merge commit has the
same content as `develop` had when it was promoted. If it lists files, as after
a hotfix, bring them back through a pull request into `develop`, merged with a
merge commit:

```bash
git switch -c "sync/v$VERSION" origin/main
git push -u origin "sync/v$VERSION"
gh pr create --base develop --label release \
  --title "Bring v$VERSION back to develop" --body-file "$DRAFTS/sync.md"
```

Resolve any conflict on that branch with `git merge origin/develop`.

## Release notes {#release-notes}

The hand-written notes say what a user of the previous release needs to know;
the list that `--generate-notes` appends after them names every pull request.
Do not repeat that list: name a pull request in the notes only where it
explains a point. The notes are the block between
`<!-- release-notes:start -->` and `<!-- release-notes:end -->` at the end of
the [preparation skeleton](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/develop/.github/release/prepare-pr.md);
step 7 takes that block from the merged preparation pull request. Keep every
heading and write "None." under one that does not apply, so readers see that
it was checked.

- **Opening sentence:** the bump and what projects on the previous release
  must do.
- **Highlights:** the changes users notice, a few lines, not every pull request.
  Name both the Issue and the pull request when a change has both, Issue
  first, as in "(#177, #180)". A release with only tooling changes has no
  change in the package or the documentation to report; give one line that
  names the tooling, as release 3.0.2 did ("Repository tooling: CI runs both
  Python versions in parallel, ...").
- **Breaking changes and how to upgrade:** for a MAJOR release, each breaking
  change in one line and a link to the "Upgrading from N.x" section.
- **Layouts to rebuild:** the cells and parameters whose layouts change, with
  the reason: every geometry change of a MAJOR release, and each
  [rule fix](#version-numbers) of a PATCH.
- **Known limits:** open problems users can meet, with their Issues.
- **Assets:** the files attached in step 7. The copy command of step 2 has
  already written `$VERSION` into the install command and the two package file
  names. A release candidate has no `docs-site.tar.gz`; delete its line.

## MAJOR releases start with a release candidate {#major-releases-start-with-a-release-candidate}

A release candidate (RC) lets downstream projects rebuild their layouts with
the new version before it becomes final. It is built from `develop`; `main`
and the documentation site do not change.

1. Run [step 1](#open-the-release-issue), then [step 2](#prepare-develop) with
   `VERSION` set to the RC version, `X.Y.ZrcN` with N counting from 1, and
   without the Versions rows and the history entry (items 3 and 4); those come
   with the final version. The notes draft lists the breaking changes. In
   item 6 nothing may fail: a release candidate adds no row for `PREVIOUS`, so
   every archived edition answers.

   ```bash
   VERSION=4.0.0rc1   # the release candidate being made
   ```

2. Once the preparation pull request is merged, tag the head of `develop`.
   Merge nothing else into `develop` until the tag is pushed: the workflow
   refuses a tag that is not on `develop`'s head.

   ```bash
   git fetch origin
   git tag "v$VERSION" origin/develop
   git push origin "v$VERSION"
   RUN=$(gh run list --workflow release.yml --branch "v$VERSION" --json databaseId --jq '.[0].databaseId // empty')
   test -n "$RUN" && gh run watch "$RUN" --exit-status
   ```

   The run checks that the tag equals the `pyproject.toml` version and points
   at `develop`'s head, then uploads the wheel, the sdist and `SHA256SUMS` as
   `release-candidate-v$VERSION`. It needs no Pages run and makes no
   `docs-site.tar.gz`.

3. Publish it as a prerelease, not Latest:

   ```bash
   gh pr view <prepare-pr> --json body --jq .body | tr -d '\r' |
     sed '1,/^<!-- release-notes:start -->/d; /^<!-- release-notes:end -->/,$d' \
     > "$DRAFTS/notes.md"
   ASSETS=$(mktemp -d)
   gh run download "$RUN" --name "release-candidate-v$VERSION" --dir "$ASSETS"
   (cd "$ASSETS" && shasum -a 256 -c SHA256SUMS)
   gh release create "v$VERSION" --verify-tag --prerelease --latest=false \
     --title "OrcaPen SC PDK $VERSION" \
     --notes-file "$DRAFTS/notes.md" --generate-notes --notes-start-tag "v$PREVIOUS" \
     "$ASSETS"/dist/* "$ASSETS/SHA256SUMS"
   ```

4. The RC is good enough when the known downstream projects rebuild their
   layouts with it and find no unexplained difference, or when the maintainer
   says to continue. Record the outcome on the release Issue. A fix goes into
   `develop` as usual and is released as the next RC (`rc2`).

5. Set `VERSION=X.Y.Z` and run steps 2 to 9. Step 2 now changes the version
   from `X.Y.ZrcN` to `X.Y.Z` and adds the Versions rows and the history entry
   for `PREVIOUS`, the last final release.

## When a step fails

| Step | What failed | What to do |
| --- | --- | --- |
| 5 | The Pages run failed. | Nothing is deployed and nothing is tagged; the site still shows `PREVIOUS`. Rerun it with `gh run rerun "$PAGES_RUN" --failed` if the failure is transient (a download or runner error). Otherwise fix the cause in a pull request into `develop` and promote again from step 3; `VERSION` stays the same. |
| 6 | The tag cannot be pushed. | The site is live and its install command names a tag that does not exist. Push the tag as soon as the cause is fixed. If it cannot be pushed the same day, record this on the release Issue and ask the maintainer. |
| 6 | **Prepare release** failed after the tag was pushed. | The tag exists, so the site's install command works; only the release page is missing. Rerun with `gh run rerun "$RUN" --failed` for a transient failure. If a check failed, record it on the release Issue and leave the tag: moving or deleting a published tag is the maintainer's decision. A fix ships as the next PATCH. |
| 7 | `gh release create` failed. | If `gh release view "v$VERSION"` finds no release, run step 7 again. If the release exists but lacks files, add them with `gh release upload "v$VERSION" <file>...`. To correct published notes, save the whole body with `gh release view "v$VERSION" --json body --jq .body > "$DRAFTS/body.md"`, correct it and run `gh release edit "v$VERSION" --notes-file "$DRAFTS/body.md"`. |

## Rollback and hotfix {#hotfix}

- **A merged change is wrong and not yet released.** Revert it with a pull
  request into `develop`: GitHub's **Revert** button on the merged pull
  request, or `git revert -m 1 <merge-commit>` on a new branch.
- **The latest release has a defect.** If every pull request merged into
  `develop` since that release is a `bug` or `documentation` change or tooling,
  fix it in `develop` and release a normal PATCH. If `develop` already holds
  `enhancement` or `breaking` changes that are not ready to ship, make a
  hotfix from the release's tag instead. Set `PREVIOUS` to that release and
  `VERSION` to its next PATCH, then branch from its tag:

  ```bash
  git switch -c "hotfix/$VERSION" "v$PREVIOUS"
  ```

  The pull request goes into `main`, not `develop`. It is labeled `bug`,
  carries the fix and the step 2 changes for `$VERSION`, and writes
  `Refs #$ISSUE` for the release Issue. Then run steps 4 to 9; step 9 brings
  the fix back into `develop`. Fix a review finding on the hotfix pull request
  on its own branch: answer it and resolve its conversation, convert the pull
  request to a draft (`gh pr ready <pr> --undo`), push the fix to
  `hotfix/$VERSION`, and mark it Ready again (`gh pr ready <pr>`).
- **A published tag stays where it is.** Users pin it; a PATCH release
  replaces a faulty one.

## Who runs releases {#who-runs-releases}

The Architecture Lead runs every step above, including merging the promotion
pull request, pushing the tags and publishing the releases, under the
maintainer's delegation recorded in
[AGENTS.md](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/main/AGENTS.md#releases).
The delegation covers release candidates too: `vX.Y.ZrcN` tags and their
prereleases. Only the latest release receives fixes; earlier releases keep their
documentation for reference ([Versions](home/versions.md)). This page does not
cover simulation-data releases (`data-YYYY.MM.DD-rN`), version pins in
downstream projects or external announcements; those stay with the maintainer.
