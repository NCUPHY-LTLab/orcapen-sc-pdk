---
title: "Releases"
sidebar: development
---

Every change merged into `develop` reaches users in a numbered release. The
labels on the merged pull requests decide the next version under
[Semantic Versioning](https://semver.org/). A release promotes `develop` to
`main`, tags `main`, and publishes the package and its documentation as a
GitHub release. The repository's Architecture Lead, the agent session that
maintains this repository, runs every step ([who runs releases](#who-runs-releases)).

## Version numbers

| Bump | When | Examples |
| --- | --- | --- |
| MAJOR | Users must change their code, layouts or environment to keep working. | A cell removed or renamed, a layer changed, an input that used to be accepted now refused, an incompatible dependency update. |
| MINOR | Something is added and existing use keeps working. | A new cell, feature or data. |
| PATCH | Fixes and documentation. | A corrected cell, a corrected page. |

## Labels

Whoever opens a pull request gives it one impact label: `breaking` (MAJOR),
`enhancement` (MINOR), or `bug` or `documentation` (PATCH). The highest label
among the pull requests merged since the last `vX.Y.Z` tag decides the bump.
[`.github/release.yml`](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/main/.github/release.yml)
groups GitHub's generated release notes by these labels; a pull request
without one appears under "Other changes".

## When to release

Prepare the next release when `develop` has merges since the last release and
its checks pass. Related pull requests merged in the same period can share one
release. The commands on this page use two shell variables: `PREVIOUS`, the
latest package release (`gh release list` shows it), and `VERSION`, the release
being made.

```bash
PREVIOUS=2.0.0   # the latest package release
git fetch origin --tags
git log --oneline --first-parent "v$PREVIOUS"..origin/develop
gh run list --branch develop --event push --commit "$(git rev-parse origin/develop)"
```

The log lists the merges since the last release. The run list shows PDK
package checks, Simulation layout checks and Tutorial preparation; each must
end in `success`.

## Release steps

### 1. Open the release Issue

Preview the generated notes. The highest group in the list decides `VERSION`.

```bash
gh api repos/NCUPHY-LTLab/orcapen-sc-pdk/releases/generate-notes \
  -f tag_name=next -f target_commitish=develop \
  -f previous_tag_name="v$PREVIOUS" --jq .body
VERSION=3.0.0    # the release being made
gh issue create --title "OrcaPen SC PDK $VERSION" --body-file release-issue.md
```

The Issue states the version, the label that decided it and the pull requests
the release contains. The pull requests in steps 2 and 3 link it.

### 2. Prepare `develop`

Open a pull request into `develop` from `release/<issue>-prepare-$VERSION`,
labeled `documentation`. It changes:

- **Version.** `version` in `pyproject.toml`, `__version__` in
  `orcapen_sc_pdk/__init__.py` (the package checks require the two to match)
  and the distribution sentence in `docs/usage/index.md`. Then run `uv lock`;
  it should report only `Updated orcapen-sc-pdk v$PREVIOUS -> v$VERSION`.
- **Versions page.** `docs/home/versions.md` and `docs/zh-TW/home/versions.md`
  show the new version as current. The previous row links its release and its
  archived edition, `https://ncuphy-ltlab.github.io/orcapen-sc-pdk/v$PREVIOUS/en/`
  (`/v$PREVIOUS/` in Chinese).
- **Install command and pinned links.** This sweep lists them; move each to
  `v$VERSION`. It searches tracked files only and skips the history manifest,
  whose entries keep their own tags.

  ```bash
  git grep -nF "v$PREVIOUS" -- README.md docs ':!docs/releases-history.json'
  ```

  The README's marked install block also feeds Overview and Get Started.
- **Version menu and badge.** `docs/askr-versions.json` holds one entry,
  `{"label": "<VERSION>", "root": "/", "latest": true}`; the build adds the
  earlier editions to the deployed menus. `docs/assets/badges/docs.svg` shows
  the new version.
- **Earlier documentation.** Add the previous release's `docs-site.tar.gz` to
  `docs/releases-history.json`, as
  [Documentation & Website](docs-publishing.md#preserve-released-documentation)
  describes, with `version`, `tag`, `asset` and the SHA-256 printed by
  `gh release download "v$PREVIOUS" --pattern SHA256SUMS --output - | grep docs-site.tar.gz`.
- **For a MAJOR release,** an "Upgrading from N.x" section on the Versions page
  (anchor `#upgrading-from-Nx`) with every breaking change and what users
  change, linked from Get Started, Overview and the README.
- **Release notes draft** in the pull request body: the install command,
  highlights, the upgrade summary for a MAJOR release, and the assets.

Merge it after CI and review pass, once the sweep finds only the previous
release's row on the two Versions pages.

### 3. Open the promotion pull request

```bash
gh pr create --base main --head develop \
  --title "Promote develop to main: OrcaPen SC PDK $VERSION" --body-file promotion.md
```

Use the pull request template. Link the release Issue on its `Issue:` line and
write `Refs #N` rather than `Closes #N`, so the Issue stays open until step 8.
The body states:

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

Merge only after CI (`orcapen-ci`) and `cross-review-gate` pass. Use a merge
commit: a squash or rebase would put commits on `main` that `develop` lacks,
and later promotions would conflict.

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

Tag `main` HEAD with a lightweight tag, as earlier releases were
(`git cat-file -t "v$PREVIOUS"` prints `commit`):

```bash
git tag "v$VERSION" origin/main
git push origin "v$VERSION"
RUN=$(gh run list --workflow release.yml --branch "v$VERSION" --json databaseId --jq '.[0].databaseId // empty')
test -n "$RUN" && gh run watch "$RUN" --exit-status
```

The push starts **Prepare release** (`.github/workflows/release.yml`). It
checks that the tag equals the `pyproject.toml` version, that the tagged commit
is `main` HEAD and that a `main` Pages run succeeded for that commit. It then
packages that run's site as `docs-site.tar.gz`, builds the wheel and sdist,
writes `SHA256SUMS` and uploads all four as the artifact
`release-candidate-v$VERSION`. The artifact exists only once the watch ends in
`success`, so start step 7 after that. If `RUN` is empty, list the run again
after a few seconds. If a check fails, nothing is published: record the failure
on the release Issue and leave the tag for the maintainer, who decides whether
to move or delete it.

### 7. Publish the GitHub release

```bash
ASSETS=$(mktemp -d)
gh run download "$RUN" --name "release-candidate-v$VERSION" --dir "$ASSETS"
(cd "$ASSETS" && shasum -a 256 -c SHA256SUMS)
gh release create "v$VERSION" --verify-tag --latest \
  --title "OrcaPen SC PDK $VERSION" \
  --notes-file notes.md --generate-notes --notes-start-tag "v$PREVIOUS" \
  "$ASSETS/docs-site.tar.gz" "$ASSETS"/dist/* "$ASSETS/SHA256SUMS"
```

`RUN` is the Prepare release run from step 6, and `notes.md` is the reviewed
draft from step 2. `--generate-notes` appends the label-grouped list of pull
requests since the previous package tag. `--latest` keeps the package release
marked Latest even when a data release is newer.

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

Then install from the tag in a clean project. The parentheses run it in a
subshell, so the shell stays in the repository for step 9:

```bash
(
  cd "$(mktemp -d)" &&
  uv init --python 3.12 &&
  uv add "orcapen-sc-pdk @ git+https://github.com/NCUPHY-LTLab/orcapen-sc-pdk.git@v$VERSION" &&
  uv run python -c "import importlib.metadata as m; print(m.version('orcapen-sc-pdk'))"
)
```

It prints `$VERSION`. Then check that the links to a fixed external version still
resolve (it requests each one, so it is not part of PR CI):

```bash
uv run python scripts/check_pinned_links.py
```

It exits non-zero and prints the file, line and URL of any link that is not 200.
Record the results on the release Issue and close it.

### 9. Bring `main` back to `develop`

```bash
git fetch origin
git diff --stat origin/develop...origin/main
```

After a normal release this prints nothing: the promotion merge commit has the
same content as `develop` had when it was promoted, so `develop` needs nothing
from `main`. If it lists files, as after a hotfix, bring them back through a
pull request into `develop`, merged with a merge commit:

```bash
git switch -c "sync/v$VERSION" origin/main
git push -u origin "sync/v$VERSION"
gh pr create --base develop --title "Bring v$VERSION back to develop" --body-file sync.md
```

Resolve any conflict on that branch with `git merge origin/develop`.

## Rollback and hotfix

- **A merged change is wrong and not yet released.** Revert it with a pull
  request into `develop`: GitHub's **Revert** button on the merged pull
  request, or `git revert -m 1 <merge-commit>` on a new branch.
- **The latest release has a defect.** Set `PREVIOUS` to that release and
  `VERSION` to its next PATCH, then branch from its tag:

  ```bash
  git switch -c "hotfix/$VERSION" "v$PREVIOUS"
  ```

  The pull request into `main` carries the fix and the step 2 changes for
  `$VERSION`. Then run steps 4 to 9; step 9 brings the fix back into `develop`.
- **A published tag stays where it is.** Users pin it; a PATCH release
  replaces a faulty one.

## Who runs releases

The Architecture Lead runs every step above, including merging the promotion
pull request, pushing the tag and publishing the release, under the
maintainer's delegation recorded in
[AGENTS.md](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/main/AGENTS.md#releases).
This page does not cover simulation-data releases (`data-YYYY.MM.DD-rN`),
version pins in downstream projects or external announcements; those stay
with the maintainer.
