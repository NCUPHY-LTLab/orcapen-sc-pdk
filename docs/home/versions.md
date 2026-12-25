---
title: "Documentation versions"
sidebar: overview
---

This site documents OrcaPen **{{< var version >}}**. Install it from the
[`v{{< var version >}}` tag](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/tree/v{{< var version >}}) as described in
[distribution and installation](../distribution.md). If your project uses
2.0.0, read [Upgrading from 2.x](#upgrading-from-2x) first.

| Version | Installation | Documentation |
| --- | --- | --- |
| {{< var version >}} (current) | Release tag `v{{< var version >}}` | This site |
| 3.0.6 | [Release tag `v3.0.6`](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/releases/tag/v3.0.6) | [3.0.6 edition](https://ncuphy-ltlab.github.io/orcapen-sc-pdk/v3.0.6/en/) |
| 3.0.5 | [Release tag `v3.0.5`](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/releases/tag/v3.0.5) | [3.0.5 edition](https://ncuphy-ltlab.github.io/orcapen-sc-pdk/v3.0.5/en/) |
| 3.0.4 | [Release tag `v3.0.4`](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/releases/tag/v3.0.4) | [3.0.4 edition](https://ncuphy-ltlab.github.io/orcapen-sc-pdk/v3.0.4/en/) |
| 3.0.3 | [Release tag `v3.0.3`](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/releases/tag/v3.0.3) | [3.0.3 edition](https://ncuphy-ltlab.github.io/orcapen-sc-pdk/v3.0.3/en/) |
| 3.0.2 | [Release tag `v3.0.2`](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/releases/tag/v3.0.2) | [3.0.2 edition](https://ncuphy-ltlab.github.io/orcapen-sc-pdk/v3.0.2/en/) |
| 3.0.1 | [Release tag `v3.0.1`](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/releases/tag/v3.0.1) | [3.0.1 edition](https://ncuphy-ltlab.github.io/orcapen-sc-pdk/v3.0.1/en/) |
| 3.0.0 | [Release tag `v3.0.0`](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/releases/tag/v3.0.0) | [3.0.0 edition](https://ncuphy-ltlab.github.io/orcapen-sc-pdk/v3.0.0/en/) |
| 2.0.0 | [Release tag `v2.0.0`](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/releases/tag/v2.0.0) | [2.0.0 edition](https://ncuphy-ltlab.github.io/orcapen-sc-pdk/v2.0.0/en/) |
| Preview (metadata 1.0.0) | [Public source preview](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/tree/947a216d295d3ceadd1dc06bcd34e8aebf61ff0c) | Not archived |

Only the latest release receives fixes; earlier releases keep their
documentation for reference. Each released edition keeps the documentation
published with its release, and the version menu lists them. The preview's
package metadata reports `1.0.0`, but it was never tagged or released, and its
documentation is not kept as a separate edition.

See [simulation cases and downloads](../simulation/downloads.qmd) for version-bound simulation inputs and results.

## Upgrading from 2.x {#upgrading-from-2x}

3.0.0 removes or renames some cells, refuses inputs that 2.0.0 drew without
complaint, changes how several simulation cells declare their grounds and
ports, and changes the optional dependencies. Layer names and the GDS pairs of
the 2.0.0 layers are unchanged. Work through the parts that apply to your
project, then rebuild your layouts with 3.0.0 and compare them with your 2.0.0
GDS before you use them.

### Renamed and removed cells

The old names have no aliases. Change imports, module paths and
`gf.get_component()` names.

| 2.0.0 | 3.0.0 |
| --- | --- |
| `straight` | Removed. Use `gf.components.straight(length=..., cross_section="cpw_6_7_6")` or another CPW cross-section. |
| `square_pad_capacitor` | `grounded_square_pad_qubit_coupon` |
| `circular_pad_capacitor` | `grounded_circular_pad_qubit_coupon` |
| `tsv_grounded_simple_pad` | `tsv_grounded_square_pad_qubit` |
| Module `orcapen_sc_pdk.cells.simulation.scgsim.simple_pad` | Module `orcapen_sc_pdk.cells.simulation.scgsim.grounded_pad_qubit_coupon` |

### Inputs that now raise an error

2.0.0 rounded or drew these inputs silently. 3.0.0 raises a `ValueError` that
names the parameter.

- **Off-grid lengths and positions.** Every length and position a cell draws
  directly must be a whole number of 1 nm grid steps (0.001 µm). Round
  computed values, for example with `round(value, 3)`; the error gives the two
  nearest grid values.
- **Features under 2 nm.** A drawn width, gap, length or radius under
  0.002 µm (2 grid steps) is refused, and so is a bend too tight for its
  cross-section to keep its inner edge at that size.
- **Zero, negative and non-finite sizes.** NaN, infinite, zero or negative
  sizes raise `... must be finite and positive`. Many error messages changed
  wording, so update code that matches error text.
- **Meanders without a straight.** When `resonator_meander` starts and ends
  with a bend, it needs `meanders >= 2`; the same applies to `resonator` with
  `meander_start_with_bend` and `meander_end_with_bend`. 2.0.0 drew a single
  bend and ignored `length`.
- **`launcher`.** `pad_width` must exceed 2 µm so that the lumped-port sheet
  fits inside the pad.
- **`kosen2024_flip_chip_xmon_qubit`.** `qubit_pad_length`, `qubit_pad_width`
  and `coupling_electrode_width` must be an even number of grid steps, and
  dimensions the qubit cannot draw are refused.
- **Purcell readout cell**
  (`capacitive_coupling_intrinsic_individual_purcell_filter_readout_resonators`).
  The defaults of `readout_open_length`, `shared_short_length`,
  `coupled_length` and `filter_open_length` are rounded to the grid. Passing
  the 2.0.0 defaults explicitly, such as `readout_open_length=2539.512388`,
  now raises; use the new defaults.

### Layouts that change for the same inputs

Rebuild these cells and compare them with your 2.0.0 GDS:

- `disk_flip_chip_qubit`: the two junction lead caps change slightly and the
  far ends of the leads are square. At the defaults the difference is about
  0.002 µm² per layer.
- `kosen2024_flip_chip_xmon_qubit`: builds that drew 1 nm edges change shape,
  and the pad and coupling-electrode subcells are now drawn in the qubit cell
  itself, so the GDS hierarchy changes.
- `resonator(route_to_qubit_resonator_segment=True)`: the etch is derived
  after the route, so the route's metal is no longer cut where it meets the
  qubit segment.
- Corners and arcs with radii of about 0.1 µm or less are drawn with fewer
  points so that no edge is shorter than 2 nm.
- `launcher`: the lumped-port sheet on `D0_TOP_SIM_BOUNDARY` is 2 µm narrower
  than the pad and overlaps pad and ground by 1 nm. This changes
  `small_airbridge_chip` and `cpw_meander_airbridge_lumped_coupon`.
- `manhattan_style_junction` has one more child cell; its flattened shapes are
  unchanged.

### Simulation cells, ports and grounds

- **Net ports.** Cells that declare component semantics carry one port per
  Net, named `net:<id>`, with port type `net_label`. These ports mark a
  conductor; they are not simulation ports. When you copy or count every port
  of a child, skip them:

  ```python
  from orcapen_sc_pdk.ports import NON_SIMULATION_PORT_TYPES

  c.add_ports([p for p in ref.ports if p.port_type not in NON_SIMULATION_PORT_TYPES])
  ```

- **Grounds from the PDK recipe.** `finite_ground_cpw_coupon` and
  `cpw_airbridge_coupon` declare one `GROUND` instead of `GROUND_PLUS` and
  `GROUND_MINUS`; `flip_chip_pad_coupon` declares `GROUND` instead of
  `UPPER_GROUND`. SCGSim derives the ground from the ground mask, so these
  cells and the grounded pad qubit coupons no longer draw ground polygons on
  the M1 drawing layer. Bind your Nets to `GROUND`.
- **`small_airbridge_chip`.** It adds the lumped ports `o_lumped_left` and
  `o_lumped_right`, and names its bridges `AIRBRIDGE_0`, `AIRBRIDGE_1` and so
  on, as listed in `info["airbridge_instance_names"]`.
- **Spline strips at simulation sampling.** Built with
  `curve_sampling="simulation"`, they are drawn as polygons only and no longer
  declare `boundary_curves` in their component semantics.

### Environment and notebooks

- The `circuit-runtime` optional extra is removed; drop `[circuit-runtime]`
  from your install command. In a checkout, circuit notebooks use SCNSim from
  `uv sync --group circuit-notebooks`.
- The checkout's notebook groups pin a newer SCGSim 3.0.0rc6 revision. Run
  `uv sync` again with your groups. This SCGSim treats junction and
  lumped-port sheet edges as surface-band origins, so its surface-band values
  are not comparable with runs made with the 2.0.0 pin.
- The tutorial folders `SimplePad` and `CircularPad` under
  `notebooks/SCGSimExamples/` are now `GroundedSquarePadQubit` and
  `GroundedCircularPadQubit`. Their environment variables are renamed the same
  way: `SIMPLEPAD_*` and `SIMPLE_PAD_*` become `GROUNDED_SQUARE_PAD_QUBIT_*`,
  and `CIRCULAR_PAD_*` becomes `GROUNDED_CIRCULAR_PAD_QUBIT_*`.

### Documentation links

The Simulation area was rebuilt. The 2.0.0 pages on simulation notebooks,
recorded cases, the Driven Modal, lumped RLC Eigenmode and Q3D ACRL
requirements, and the six simulation tool topics have no page at the same
address, nor does the `straight` component page. The
[2.0.0 edition](https://ncuphy-ltlab.github.io/orcapen-sc-pdk/v2.0.0/en/)
keeps them.

## Upgrading from 1.x {#upgrading-from-1x}

2.0.0 changes the GDS layer and datatype pair of every die and face layer.
Layer names stay the same, and global layers such as `DICE` and `TEXT` keep
their pairs.

- Cells that draw with layer names, such as `L.D0_TOP_M1_DRAW`, need no
  change; rebuild them with 2.0.0.
- Code that hard-codes a layer tuple, such as `(1, 0)` for `D0_TOP_M1_DRAW`,
  must use the layer name or its 2.0.0 pair, here `(2051, 0)`.
- Convert a GDS file written with 1.x with
  `remap_legacy_layers(gf.import_gds(path))` from `orcapen_sc_pdk.tech`.

[Migrate a layout from OrcaPen 1.x](../start/layers.qmd#migrate-a-layout-from-orcapen-1x)
gives the complete example and the old-to-new pair table.

## Simulation-data snapshot

Simulation data uses independent `data-YYYY.MM.DD-rN` releases. The [data-2026.11.01-r1 snapshot](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/releases/tag/data-2026.11.01-r1) contains four Grounded Square Pad Qubit cases; each retains its recorded PDK, SCGSim and solver versions.
