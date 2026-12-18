---
title: "Start contributing"
sidebar: development
page-navigation: true
---

Contribute reusable cells, process records, examples, or documentation through
the [public repository](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk). This
page sets up a checkout and takes a change from an Issue to a merged pull
request. To write a cell, continue with [What is a cell](contributing/what-is-a-cell.md)
and the [construction rules](contributing/rules.md).

## Set up a development checkout

```bash
git clone https://github.com/NCUPHY-LTLab/orcapen-sc-pdk.git
cd orcapen-sc-pdk
uv sync -p 3.12
```

This installs the PDK plus pytest and Ruff. Run `uv run python --version` to
check your interpreter. For viewer setup, see [Preview Cells](start/preview-cells.qmd).
For documentation dependencies and preview, see
[Documentation & Website](docs-publishing.md).

If the GDSFactory+ extension adds machine-specific settings to `pyproject.toml`
or `uv.lock`, keep those edits in your local checkout.

## How a change flows

1. **Issue.** Describe the goal and what done looks like. Larger work, a new
   cell or a change to a public interface starts here; a small, clear fix may
   go straight to a pull request.
2. **Issue branch.** Work on a branch made for that Issue, from `develop`.
3. **Pull request into `develop`.** Name the Issue, say what changed, and give
   the evidence for each acceptance item (see [Submit a change](#submit-a-change)).
   Add one impact label, `breaking`, `enhancement`, `bug` or `documentation`,
   which sets the next version ([Releases](releasing.md#labels)).
4. **Review.** A reviewer checks the change against the Issue and, for a cell,
   against the [construction rules](contributing/rules.md). The repository's
   Architecture Lead merges it once CI and review pass.

## Preview and check a cell {#preview-a-component}

See [Preview Cells](start/preview-cells.qmd) for viewer setup and usage. End
every cell module with this block ([H5](contributing/what-is-a-cell.md#h5)).
Running the file then activates the PDK, shows its main cell and, with the
switch on, checks that SCGSim can model and mesh it. The cell is built after
`activate()`, because a cell looks up other cells and cross-sections by name in
the active PDK.

```python
if __name__ == "__main__":
    # Imported here so importing a cell module loads neither the preview nor the check.
    from orcapen_sc_pdk.checks import check_simulation_drc
    from orcapen_sc_pdk.pdk import activate
    from orcapen_sc_pdk.preview import show

    RUN_SIMULATION_DRC = False

    activate()
    component = my_cell()
    show(component)
    if RUN_SIMULATION_DRC:
        check_simulation_drc(component)
```

- **The switch.** `RUN_SIMULATION_DRC` stays `False` in the repository; set it
  to `True` in your checkout to run the check. The check needs SCGSim, from the
  `palace-notebooks` dependency group: `uv sync --group palace-notebooks`.
- **What the check does.** `check_simulation_drc` gives the component to
  SCGSim as the Palace notebooks do: on the smallest PDK layer stack that holds
  the levels it declares, with the PDK materials, the literature-central
  Surface-EPR films and a vacuum envelope. It runs SCGSim's `simulation_drc`
  for the Palace Eigenmode and Electrostatic simulations and prints each
  report. When a stage refuses, it raises SCGSim's error, which says where the
  layout fails and how to fix it.
- **Nets.** The check binds the Nets it is given, for example
  `check_simulation_drc(component, nets={"signal": ("SIGNAL",), "ground": ("GROUND",)})`.
  Without them it binds the `metadata.physical_net` that conductor regions
  declare: regions naming the same Net share it, and a region naming none is a
  Net of its own. A cell that declares none gets one Net for every conductor,
  so the check finds what keeps the geometry from modeling and meshing, but not
  two conductors meant to be apart that touch. Each printed report says which
  of the three it used.
- **Curves.** A cell with curves is checked at `curve_sampling="simulation"`;
  its fabrication default need not pass ([H5](contributing/what-is-a-cell.md#h5)).
- **A layout-only cell.** A cell without `component_semantics` is refused with
  the reason, so its block only shows the cell.

## Annotate conductors after the geometry {#annotate-conductors}

Write a cell in two parts: draw the geometry first, then end with one
annotation block that describes it. The block sets
`c.info["component_semantics"]`, the record that names each conductor and the
point that selects it, and then calls `add_net_ports(c)`. A reader can then
tell what the cell draws from what it says about the drawing. Write each
conductor entry with `conductor_region`, so the entry's format lives in one
place.

```python
import gdsfactory as gf

from orcapen_sc_pdk.helpers.layout.component_semantics import conductor_region
from orcapen_sc_pdk.ports import add_net_ports
from orcapen_sc_pdk.tech import LAYER


@gf.cell
def pad(size: float = 100.0) -> gf.Component:
    c = gf.Component()
    c << gf.components.rectangle(size=(size, size), centered=True, layer=LAYER.D0_TOP_M1_DRAW)

    c.info["component_semantics"] = {
        "schema_version": 2,
        "conductor_regions": [
            conductor_region("PAD", "D0_TOP_M1", LAYER.D0_TOP_M1_DRAW, (0.0, 0.0)),
        ],
    }
    add_net_ports(c)
    return c
```

Call `add_net_ports` inside the cell function: `@gf.cell` locks the component
when the function returns.

### Net ports {#net-ports}

A Net port names the Net of the conductor under it. In KLayout, **Show Ports**
then shows which Net each conductor belongs to, at the point SCGSim uses to
select that conductor. `add_net_ports` derives the ports from
`component_semantics`, so the record stays the only source.

| Selector point | Port name | Layer |
| --- | --- | --- |
| `conductor_regions[*].geometry.selector_point_um` | `net:<semantic_id>` | the region's `gds_layer` |
| each point of `conductor_regions[*].geometry.include_selector_points_um` | `net:<semantic_id>` | the region's `geometry.include_layer` |
| `ground_plane_contributions[*].selector_point_um` | `net:<plane_id>` | the contribution's `layer` |

- Each port has type `net_label`, width 1 µm and orientation 0°. It sits on its
  selector point, rounded to the 1 nm database grid. A record without a
  selector point gets no port.
- A name that repeats within one cell gets `#2`, `#3`, … in declaration order,
  for example `net:D1_BOTTOM_GROUND_PLANE#2`.
- A cell shows only its own Nets. A parent that reuses a child does not copy
  the child's Net ports. It names each copy in its own `component_semantics`
  (for example `Q1_Disk` and `Q2_Disk`) and calls `add_net_ports` on itself.
- `NON_SIMULATION_PORT_TYPES`, which holds `net_label`, lists the port types
  that only annotate a cell. Code that copies a child's ports, or reads every
  port of a cell, skips these types:

```python
from orcapen_sc_pdk.ports import NON_SIMULATION_PORT_TYPES

parent.add_ports(
    port for port in child_ref.ports if port.port_type not in NON_SIMULATION_PORT_TYPES
)
```

## Keep changes focused

- Put reusable layout and process definitions in OrcaPen.
- Reuse GDSFactory for component composition and routing.
- Decorate cells with plain `@gf.cell`, the only form GDSFactory+ discovers. A
  cell with curves takes `curve_sampling: CurveSampling = FABRICATION` and passes it
  to nested cells and curve helpers; see [Curve sampling](usage/curve-sampling.md).
- Lay out each cell module the same way: the geometry, then the
  [annotation block](#annotate-conductors), then the
  [`__main__` block](#preview-a-component) ([H5](contributing/what-is-a-cell.md#h5)).
- Prefer an existing shared helper. A new helper function, private or shared,
  is listed on the Issue with why no existing one fits, for the repository
  owner's approval ([H2](contributing/what-is-a-cell.md#h2)).
- Use SCGSim for simulation preparation, solver integration, and returned results.
- Keep private layouts, parameters, and run directories in the consuming project.

Inspect the relevant existing source and examples before introducing a new
interface. Keep the related documentation next to the public behavior it describes.

## Submit a change {#submit-a-change}

Describe the behavior changed, the affected public interfaces, and the checks
you ran in a pull request. Keep saved scientific results associated with their
original model and runtime; editing a tutorial does not rerun it.

See [Workspace & Related Packages](home/ecosystem-workspace.md) for package roles,
[SCGSim integration](features/scgsim-integration.md) for the source/runtime boundary,
and [Documentation & Website](docs-publishing.md) for notebook pairing and deployment.

### Candidate cells

A candidate cell is a new cell that is not yet part of the Library, the set of
registered cells that this repository's `develop` branch carries. Everything
merged into `develop` ships in the next release, which users install from its
tag, and GDSFactory+ lists `develop`'s cells. So `develop` holds no
candidates: a candidate there would become something others can depend on.

A candidate lives on its Issue branch, the branch made for the Issue that
proposes it. The repository owner may merge it into a personal branch, a
branch of their own used to preview work, to try it out. Personal branches
here are public, so a candidate that carries a private design starts in the
private layout repository instead.
