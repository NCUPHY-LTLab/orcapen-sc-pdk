---
title: "Documentation & Website"
sidebar: development
---

Build the documentation site from `docs/` and the paired notebook sources with
the pinned docs environment. The build does not execute notebooks or launch a solver.

## Build locally

Generate the README and layer snippets first; Quarto scans those included files
before pre-render hooks run. The same step writes the package version from
`pyproject.toml` into `docs/_variables.yml`, the version menu and the docs
badge. Pages write the current version as `{{{< var version >}}}`, never as a
number.

```bash
uv sync -p 3.12 --locked --group docs
uv run --group docs python scripts/sync_qmd_notebooks.py notebooks/src notebooks
uv run --group docs python scripts/build_overview_snippets.py
uv run --group docs quarto render docs --no-execute
uv run python scripts/check_docs_navigation.py docs/_site
```

Run the notebook synchronization command as a check; it must report no drift.

The rendered site is in `docs/_site/`. For a local static preview, serve that
built directory on loopback with `python -m http.server --directory docs/_site
8000 --bind 127.0.0.1`.

After a release, run `uv run python scripts/check_pinned_links.py`. It requests every
link in `README.md` and `docs/` that points at a tag, a commit or a versioned documentation
site, and exits non-zero for any that is not 200. It reads `{{{< var version >}}}` in a
link as the `pyproject.toml` version. It is not part of PR CI. Before this repository's
own tag exists, add `--skip-current-version` to list its links separately.

## Edit notebook guides

Canonical tutorial sources live in `notebooks/src/`; distributed notebooks live
in `notebooks/`. Generate a changed pair only with the synchronization tool's
explicit `--generate` option. Review the matching SCGSim version and usage
instructions before changing executable examples.

## Pages and publication

Ready pull requests build the site for review. A successful build on `main`
publishes to [GitHub Pages](https://ncuphy-ltlab.github.io/orcapen-sc-pdk/).
The site uses native Quarto navigation and the Askr theme; see
[theme and toolchain](features/docs-theme.md).

Keep the older topic URLs available for existing references without restoring
them to the core References route.

::: {.callout-note title="Older topic URLs" collapse="true"}
- [CPW Resonator References](papers/cpw-resonator-references.md)
- [Transmon Reference Designs](papers/transmon-reference-designs.md)
- [Flip-Chip and 3D Integration](papers/flip-chip-3d-integration.md)
:::

## Preserve released documentation

`docs/releases-history.json` lists each earlier release's `docs-site.tar.gz`
with its version, tag and SHA-256 from that release's `SHA256SUMS`. Pages
downloads only these named archives and retains them under `vVERSION/`; Askr
lists the real editions in its version menu. Each release preparation adds the
previous release's entry ([Releases, step 2](releasing.md#prepare-develop)).
