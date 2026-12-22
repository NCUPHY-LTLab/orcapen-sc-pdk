---
title: "Theme and toolchain"
sidebar: development
---

This site uses the public `askr-html` format from an
[Askr release](https://github.com/arfiligol/askr/releases).
The unchanged extension is
vendored at `docs/_extensions/arfiligol/askr`, including its MIT license,
third-party notices and local font/icon assets. Its manifest `_extension.yml`
states the installed version and the Quarto versions it supports.

The root `_extensions` symlink points to `docs/_extensions`. It lets relative
extension includes resolve through the existing `docs/notebooks` symlink when
rendering saved notebooks. There is one vendored extension, not a second copy;
canonical notebook source, pairing and outputs are unchanged.

Use Quarto **1.10.19**, the selected stable consumer/CI toolchain. Install that
version from the [official release](https://github.com/quarto-dev/quarto-cli/releases/tag/v1.10.19),
then check `quarto --version`.

`.github/workflows/update-askr.yml` compares the installed copy with the latest
Askr release every week and opens a pull request into `develop` when it is behind.
To install a release by hand, replace `X.Y.Z`:

```bash
cd docs
quarto add arfiligol/askr@vX.Y.Z --no-prompt
```

Commit reviewed extension updates as consumer bytes; do not edit the installed
copy or track a moving branch. `_quarto.yml` selects `askr-html` without
replacing its themes, reading measure, fonts, colors or native controls.
The site uses Askr's native table scrolling and viewers without a consumer
stylesheet. The [Cells gallery](../public-pdk-examples/index.md#components-layout)
uses the stock inline Image Viewer; the previous custom iframe viewer is retired.
Reader Mode stays disabled. See the [viewer usage](https://arfiligol.github.io/askr/usage/image-viewer.html).

## Languages and repository link

The published homepage is Traditional Chinese; English is at `en/`. Each edition
has its own navigation and search, connected by Askr's documented
[`askr.languages` selector](https://arfiligol.github.io/askr/usage/languages.html).
The GitHub button uses native `website.navbar.tools`, not a local widget.

English sources remain in `docs/`; their Traditional Chinese translations live
in `docs/zh-TW/`. A full render writes English to `_site/en/`, then
`scripts/build_bilingual_docs.py` stages the shared theme, assets and API
reference to render Chinese at `_site/`. Generated references and executable
notebooks remain English and are linked from the Chinese guides. Update the
corresponding translation when reader content changes; keep code identifiers
and examples consistent between editions.

For the existing local Preview, render with `--profile preview`; the language
links then use `/` and `/en/` instead of the deployed project prefix.

Documentation rendering keeps `execute.enabled: false`. For build commands,
notebook pairing, and Pages deployment, use [Documentation & Website](../docs-publishing.md).
