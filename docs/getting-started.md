---
title: "Install & Get Started"
sidebar: get-started
---

Install OrcaPen 2.0.0, activate its GDSFactory process design kit (PDK), and
build a registered resonator. Layout creation does not require a solver.

With a GDSFactory+ license, you can preview layouts from a local or remote
OrcaPen project. Without a license, use KLayout with a local project.
See [Preview Cells](start/preview-cells.qmd) for setup.

## Install

Use Python 3.12 or 3.13 with uv. For a new Python 3.12 project:

{{< include _includes/_readme-install.md >}}

For an existing project, run:

```bash
uv add "orcapen-sc-pdk @ git+https://github.com/NCUPHY-LTLab/orcapen-sc-pdk.git@v2.0.0"
uv run python -c "import importlib.metadata as m; print(m.version('orcapen-sc-pdk'))"
```

The version command reports `2.0.0`.

::: {.callout-important title="Upgrading a 1.x project"}
2.0.0 renumbers the GDS layer pairs of every die and face layer. Read
[Upgrading from 1.x](home/versions.md#upgrading-from-1x) before you rebuild or
convert existing layouts.
:::

## Activate and build {#activate-and-see-a-cell}

```python
import gdsfactory as gf
from orcapen_sc_pdk import activate

activate()
component = gf.get_component("resonator")
print(component.name, component.dbbox())
component.plot()
```

The output includes the resonator name and bounding box, and a 2D layout
appears. Physical dimensions are in micrometres.

## Continue

Choose a layout in [Common Cells](start/common-cells.qmd), then set up
GDSFactory+ or local KLayout with [Preview Cells](start/preview-cells.qmd).
Continue to [Layers & Stack](start/layers.qmd) and
[Materials & Interfaces](start/materials.qmd). Each [simulation guide](notebooks.qmd)
identifies its SCGSim version and solver requirements.
