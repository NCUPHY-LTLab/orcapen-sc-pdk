Issue: <https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/issues/{{ISSUE}}>

Refs #{{ISSUE}}

## Acceptance

- [ ] 1. Version: `uv version --no-sync {{VERSION}}` printed `{{the line it printed}}`.
- [ ] 2. README: the lines naming {{PREVIOUS}} now name {{VERSION}}; `uv run python -m pytest tests/test_docs_versioning.py -k VersionSourceTests` ended `{{its summary line}}`.
- [ ] 3. Versions pages: a {{PREVIOUS}} row added under the current row on `docs/home/versions.md` and `docs/zh-TW/home/versions.md`, copied from each page's own row below it; `git diff --stat` of the two pages ended `{{its summary line}}`.
- [ ] 4. Earlier documentation: the {{PREVIOUS}} archive appended to `docs/releases-history.json` with the sha256 that the v{{PREVIOUS}} `SHA256SUMS` lists, `{{the sha256}}`; `git diff` shows only the new entry.
- [ ] 5. Upgrade section: {{a MAJOR release only, otherwise delete this box: the "Upgrading from N.x" section on both Versions pages, linked from Get Started, Overview and the README}}.
- [ ] 6. Pinned links: `uv run python scripts/check_pinned_links.py --skip-current-version` ended `{{its summary line}}`; failing lines: {{each failing line, quoted; a final release has two, the expected 404s of the previous release's editions, one per Versions page; a release candidate has none}}.
- [ ] Diff: `git diff --stat origin/develop...HEAD` lists only {{the files it lists}}.
- [ ] Checks: `orcapen-ci` and `cross-review-gate` pass; {{the two lines that the runbook's `gh pr checks` command prints once CI finishes}}

## Boundaries

## CI change

None.

## Open decisions

None.

<!-- release-notes:start -->
## OrcaPen SC PDK {{VERSION}}

{{the bump and what projects on the previous release must do, for example "A PATCH release: projects on the previous release need no changes."}}

```bash
uv add "orcapen-sc-pdk @ git+https://github.com/NCUPHY-LTLab/orcapen-sc-pdk.git@v{{VERSION}}"
```

### Highlights

- {{one line per change a user notices, Issue first, then pull request, for example "(#168, #170)"}}

### Breaking changes and how to upgrade

{{None. Or, for a MAJOR release, one line per breaking change and a link to the "Upgrading from N.x" section}}

### Layouts to rebuild

{{None. Or the cells and parameters whose layouts change, with the reason}}

### Known limits

{{None. Or the open problems users can meet, with their Issues}}

### Assets

- `docs-site.tar.gz`: this release's documentation site
- `orcapen_sc_pdk-{{VERSION}}-py3-none-any.whl` and `orcapen_sc_pdk-{{VERSION}}.tar.gz`: the package
- `SHA256SUMS`: checksums of the three files above
<!-- release-notes:end -->
