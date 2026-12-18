---
title: "Why OrcaPen is built in-house"
description: "What OrcaPen and SCGSim do together that existing layout and simulation tools do not, with a source for each claim."
sidebar: overview
---

OrcaPen is built in-house because its layout and its simulation are designed
together. An OrcaPen cell states in the layout what a simulation needs: which
polygons are conductors, the Net each belongs to, and where its ports are.
[SCGSim](https://ncuphy-ltlab.github.io/scgsim/), the electromagnetic
simulation package OrcaPen pairs with, reads those statements instead of
inferring them from the drawing. Four reasons follow from this pairing:

1. [SCGSim runs analyses that GDSFactory's own simulation package does not](#designed-with-scgsim).
2. [Every metal in a simulation traces back to the cell and polygon it came from](#metal-source).
3. [One builder produces multi-die flip-chip stacks with consistent physical facts](#stack-builder).
4. [A cell runs the simulation's own check while it is being drawn](#simulation-drc).

Each reason gives what we need, where existing tools stop or constrain us,
what OrcaPen does, and the evidence. OrcaPen and SCGSim sources link to fixed
revisions; the SCGSim revision is 3.0.0rc6, the version OrcaPen pinned when
this page was checked ([`pyproject.toml`][op-pyproject]). OrcaPen now pins a
later SCGSim development revision; this page has not been rechecked against it. Other tools are cited from their official
source or package page at the versions below, checked on 11 December 2026; a
later release may differ.

## The tools compared {#tools-compared}

| Tool | What it is | Version checked |
| --- | --- | --- |
| GDSFactory | The Python layout library OrcaPen is built on | [9.48.0][gf-tag], the version OrcaPen pins |
| QPDK | GDSFactory's superconducting quantum PDK | [0.4.4][qp-tag] |
| GSim | GDSFactory's simulation package, `gsim` on PyPI: "Electromagnetic simulation for photonics and electronics, powered by GDSFactory+" | [0.11.0][gs-pypi] |
| Qiskit Metal | A superconducting device design framework, now published as Quantum Metal | [0.10.2][qm-pypi] |
| KQCircuits | IQM's superconducting circuit design library on KLayout | [4.9.20][kq-tag] |

GSim's source was published as `gdsfactory/gsim`, which now redirects to the
[`doplaydo/gsim-legacy`][gs-tag] repository. Its documentation site returned
"page not found" when checked, so this page cites the PyPI release and its
tagged source.

## At a glance {#at-a-glance}

Checked on 11 December 2026 against the version in each column header.

| | OrcaPen with SCGSim 3.0.0rc6 | GDSFactory 9.48.0, QPDK 0.4.4, GSim 0.11.0 | Qiskit Metal 0.10.2 | KQCircuits 4.9.20 |
| --- | --- | --- | --- | --- |
| Layout model | A GDSFactory component ([OrcaPen][op-pyproject], [SCGSim][sg-plan-calls]) | A GDSFactory component ([GSim README][gs-readme-overview]) | A `QComponent` whose options `make` turns into shapes ([source][qm-qcomponent]) | KLayout's layout design API ([README][kq-readme]) |
| Multi-die stack | Built by `get_layer_stack(dies)` for 2 to 11 dies, with a gap check ([source][op-get-stack]) | Each `LayerLevel` sets its own `zmin` and `thickness` ([GDSFactory][gf-layer-level]); QPDK places no level for its flip-chip top-chip metal ([QPDK][qp-stack]) | Two chips with a hand-set gap, or per-layer `z_coord` and `thickness` from a CSV ([flip chip][qm-flipchip], [multi-planar][qm-ls-columns]) | Derived from `face_stack`, `substrate_height` and `chip_distance` ([source][kq-sim-stack]) |
| Solvers prepared from the layout | Palace Electrostatic and Eigenmode; HFSS Eigenmode and Driven Terminal; Q3D; Q2D ([docs][sg-calc-table]) | Palace Driven, Eigenmode, BoundaryMode, Electrostatic and Magnetostatic; Meep; GDSFactory FDTD; femwell thermal ([README][gs-readme-solvers], [source][gs-problem-types]) | Ansys HFSS and Q3D renderers, Gmsh, Elmer, a scikit-fem solver ([renderers][qm-renderers], [README][qm-readme-fem]) | Ansys HFSS and Q3D, Gmsh and Elmer, Sonnet ([docs][kq-sim-tools]) |
| Energy participation (EPR) | Palace and HFSS Eigenmode; surface EPR for MA, MS and SA films ([docs][sg-surface-epr-req]) | Junction EPR read from Palace's `port-EPR.csv` in one example notebook; no surface-participation request in the source ([notebook][gs-epr-notebook], [source][gs-domains]) | `EPRanalysis` through pyEPR and Ansys, with dielectric surfaces among its dissipatives ([source][qm-epr]) | Energy integrals from HFSS or Elmer, EPR from `export_epr.py` ([docs][kq-epr]) |
| Check before a solver run | Simulation DRC builds the 3D model before meshing ([OrcaPen](../simulation/check-layout.qmd), [SCGSim][sg-sim-drc]) | Setup check, then a mesh check after `mesh()` ([setup][gs-validate-config], [mesh][gs-validate-mesh]) | Shape design rules with waivers, `validate(design)` ([README][qm-readme-drc]) | Configuration consistency, `validate_simulation` ([source][kq-validate]) |

## SCGSim runs analyses GSim does not {#designed-with-scgsim}

**What we need.** Superconducting circuits are designed from more than
S-parameters: the capacitance matrix of a qubit's pads, the eigenmodes of a
qubit and its resonator with the junction as a lumped inductance, and the
energy participation of each mode. Energy participation is the fraction of a
mode's electric energy in each material, surface and junction; multiplied by a
loss tangent, it gives that channel's share of the mode's loss
([SCGSim: Surface EPR][sg-epr-concept]). We also compare the open-source
Palace solver with ANSYS AEDT on one model.

**Where existing tools stop.** GSim, GDSFactory's simulation package, takes
GDSFactory layouts to Palace, Meep, GDSFactory FDTD and femwell. In
version 0.11.0:

- It has no ANSYS AEDT backend: its solver table lists none
  ([README][gs-readme-solvers]), and neither its source nor its dependencies
  name AEDT, HFSS or Q3D ([source][gs-tag]).
- It writes no surface-participation request: the Palace domain output it
  configures is energies and probes ([source][gs-domains]). Junction
  participation appears in one example notebook, which reads Palace's own
  `port-EPR.csv` file ([notebook][gs-epr-notebook]).
- It requires `gdsfactoryplus` ([`pyproject.toml`][gs-pyproject]), which PyPI
  lists under a proprietary licence ([PyPI][gdsfp-pypi]).

Qiskit Metal and KQCircuits do have EPR workflows (see the
[table](#at-a-glance)), but they start from their own layout models, a
`QComponent` or a KLayout cell, not from a GDSFactory component.

GSim also covers what SCGSim does not: Palace Driven and Magnetostatic, Meep,
FDTD and thermal simulation ([GSim README][gs-readme-solvers],
[SCGSim: not available][sg-not-available]).

**What OrcaPen does.** Each OrcaPen simulation cell declares its conductors
and ports in a `component_semantics` record, and SCGSim reads conductors,
ports and ground contributions from that record, never from the drawing.
SCGSim began as a downstream derivation of GSim and now keeps its own geometry
builder, solver adapters and result readers. At the revision OrcaPen pins, it
prepares Palace Electrostatic and Eigenmode, and AEDT HFSS Eigenmode, HFSS
Driven Terminal, Q3D and Q2D, and every 3D calculation solves the same model
built from the plan. Palace and HFSS Eigenmode report EPR when asked,
and Surface EPR over MA, MS and SA films is declared once on the plan and read
by Palace Eigenmode, Palace Electrostatic and HFSS Eigenmode.

**Evidence.**

- SCGSim's [supported calculations][sg-calc-table], the
  [one model every 3D calculation solves][sg-same-model], its
  [Surface EPR requirement][sg-surface-epr-req] and the
  [MA, MS and SA interfaces][sg-epr-interfaces].
- SCGSim source: the Palace [Surface EPR configuration][sg-surface-epr-src] and
  the HFSS Eigenmode [EPR request][sg-hfss-epr].
- SCGSim's [origin and scope][sg-upstream], and the rule that it
  [reads conductors from `component_semantics`][sg-scope-semantics].
- OrcaPen: a cell's [`component_semantics` record][op-simple-pad-semantics]
  and [what SCGSim reads from a cell](../simulation/layouts-for-simulation.qmd).
- GSim 0.11.0: the [Palace problem types][gs-problem-types] and the
  [domain output][gs-domains] it writes.

## Every simulated metal traces back to the layout {#metal-source}

**What we need.** When a capacitance or a mode looks wrong, we need to know
which cell, which declaration and which drawn polygon each metal in the model
came from. Two conductors that touch but belong to different Nets must be
reported as a short, not merged into one conductor.

**Where existing tools stop.** GSim 0.11.0's mesher makes one physical group
per conductor layer. When terminals select nets, it splits each group by net
and names it `<old name>@<net name>` ([source][gs-net-groups]). It finds those
nets from the geometry: shapes that overlap or share an edge on one layer, or
that a via joins, are one net ([source][gs-nets]). A mesh group therefore
names a layer and an inferred net, not the cell or the declaration a metal came
from.

**What OrcaPen does.** Each OrcaPen simulation cell declares its conductor
regions in `component_semantics`, each with a local ID and a point that selects
its polygon. `add_net_ports` labels every declared conductor at that point, so
KLayout shows which conductor each polygon is
([Net ports](../simulation/ports-nets-lumped-elements.qmd#net-ports)). SCGSim
then:

- names each conductor an Entity whose ID is the cell's place in the assembly
  followed by its local ID, such as `chip/q0/PAD`, and keeps the occurrence
  path and local ID with it;
- records, for each polygon it builds, the GDS layer and datatype and the
  indexes of the drawn polygons it fuses;
- never infers a Net from shapes that touch: Nets are declared, and two
  touching conductors of different Nets are a short;
- writes a sidecar file beside the 3D model that records which face and volume
  came from which Entity, Net and band, and which drawn edge each model edge
  follows.

`summarize_geometry_input` shows the Entity, occurrence and Net of each
conductor before anything is meshed.

SCGSim's public documentation defines Entity IDs, Nets and the sidecar. The
per-polygon records (polygon, ring and edge numbers, and source polygon
indexes) are described in its source and sidecar schema, linked below at the
pinned revision.

**Evidence.**

- SCGSim documentation: [Entity IDs and declared Nets][sg-plan-calls], the
  [sidecar][sg-sidecar-term], and the
  [source summary][sg-inspect-source].
- SCGSim source: the [Entity ID and its source metadata][sg-entity-id], the
  [GDS polygon record][sg-polygon-record], and the
  [sidecar's prism and source-curve records][sg-sidecar-records].
- SCGSim tests: [every model edge leads to a source curve and every face to its
  Entities][sg-test-lineage]; [the source layer and occurrence of real Entities
  are recorded][sg-test-occurrence].
- OrcaPen: [`add_net_ports`][op-net-ports] and its
  [tests][op-net-ports-test].

## One builder for multi-die flip-chip stacks {#stack-builder}

**What we need.** Stacks of two to eleven dies, each face carrying M1 to M4,
airbridge piers and decks, with indium bumps and their under-bump metal between
dies. Changing one thickness or gap must move every level above it, and each
level's physical description must match its position. A face whose metal
reaches into the facing die's substrate must be refused: SCGSim does not report
a conductor inside the facing substrate, so such a stack would simulate a
plausible but wrong geometry ([source][op-gap-check]).

**Where existing tools stop.**

- GDSFactory's `LayerStack` is a dictionary of `LayerLevel`s, each with its
  own `zmin` and `thickness`; its validators check the layer type and derived
  layers, not the spacing between levels ([`LayerLevel`][gf-layer-level],
  [validators][gf-validators], [`LayerStack`][gf-layer-stack]).
- QPDK 0.4.4, GDSFactory's quantum PDK, defines the flip-chip top-chip metal
  `M2_DRAW` ([layers][qp-flip-layers]) and draws its flip-chip transmon, `flipmon`, on it
  ([cell][qp-transmon]), but its `get_layer_stack()` places no level for that
  layer ([stack][qp-stack]).
- Qiskit Metal 0.10.2 models two chips in `DesignFlipChip`, with the gap set
  by hand in `center_z` ([source][qm-flipchip]), or reads each layer's
  `thickness` and `z_coord` from a CSV in `MultiPlanar`, whose handler checks
  that each layer's datatypes are unique ([columns][qm-ls-columns],
  [check][qm-ls-unique]).
- KQCircuits 4.9.20 derives its substrates and vacuum boxes from `face_stack`,
  `substrate_height` and `chip_distance` ([source][kq-sim-stack]), for its own
  KLayout simulation objects rather than a GDSFactory `LayerStack`.

**What OrcaPen does.** `get_layer_stack(dies, overrides=...)` builds D0 to
D(dies − 1), up to D10, from one set of nominal constants. An override changes
a thickness, a spacing or a die-pair gap; the builder moves every level above
it and computes each level's physical interval and dimensions from that
level's own position. Before it returns, it refuses a face whose M2 to M4 or
airbridge reaches past the facing substrate.

**Evidence.**

- Source: the [nominal constants][op-constants], the
  [builder][op-get-stack], the [physical facts taken from each
  level][op-physical-layer] and the [gap check][op-gap-check].
- Tests: [physical facts match each level][op-test-facts],
  [an M1 override moves every level above][op-test-m1],
  [substrate and gap overrides move the upper dies][op-test-gap],
  [eleven dies build D0 to D10][op-test-eleven],
  [face metal past the facing substrate is an error][op-test-metal-past] and
  [an airbridge past the facing substrate is an error][op-test-airbridge-past].
- Documentation: [changing thicknesses, spacings and
  gaps](../start/layers.qmd#change-thicknesses-spacings-and-gaps) and
  [flip-chip stacks keep the metal-face
  gap](../simulation/tools/layer-stack-overrides.qmd#flip-chip-stacks-keep-the-metal-face-gap).

## Simulation DRC while drawing {#simulation-drc}

**What we need.** To learn, while a cell is being drawn, whether it will build
and mesh as a simulation model, before a solver run is spent on it.

**Where existing tools stop.** GSim 0.11.0 checks that a simulation is set up,
with a component, a stack and ports ([`validate_config`][gs-validate-config]),
and checks the mesh after it is generated: `validate_mesh` reports an error
until `mesh()` has run ([source][gs-validate-mesh]).

**What OrcaPen does.** `check_simulation_drc(component)` hands a cell to
SCGSim's `simulation_drc` on the smallest PDK stack that holds the levels its
semantics name, with the PDK materials, MA, MS and SA films, and a vacuum
region. The check builds the 3D model the simulation would build, meshes and
solves nothing, and names the object, layer and place of each problem. Cell
modules such as `small_airbridge_chip` end in a fixed `__main__` block that
previews the cell and, with one switch, runs this check. A test checks the
block's form and runs it in a fresh process, and the `simulation-drc` CI job
runs it, with the Simulation DRC tests of the public simulation cells, on every
pull request.

**Evidence.**

- Source: [`check_simulation_drc`][op-check-drc] and a
  [fixed `__main__` block][op-main-block]; SCGSim's
  [`simulation_drc`][sg-sim-drc].
- Tests: [the block has the fixed form][op-test-main-form],
  [it previews in a fresh process][op-test-main-preview],
  [its build passes Simulation DRC][op-test-main-drc],
  [eight public simulation cells pass for Eigenmode and
  Electrostatic][op-test-sim-drc] and
  [declared Nets that touch are a short][op-test-short].
- CI: the [`simulation-drc` job][op-ci-sim-drc].
- Documentation: [Check the layout: Simulation DRC](../simulation/check-layout.qmd).

## Related pages {#related}

- [PDK and simulation responsibilities](pdk-responsibilities.md): what
  OrcaPen, SCGSim and a consuming design each own.
- [Why SCGSim is built in-house](https://ncuphy-ltlab.github.io/scgsim/v3.0.0-dev/docs/start/why-scgsim.html):
  the same question for the simulation package OrcaPen pairs with.
- [SCGSim documentation](https://ncuphy-ltlab.github.io/scgsim/).

[op-pyproject]: https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/2c334db4d37823fcdf05654e70317eca0fdb94ab/pyproject.toml#L25-L61
[op-constants]: https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/2c334db4d37823fcdf05654e70317eca0fdb94ab/orcapen_sc_pdk/tech.py#L606-L629
[op-gap-check]: https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/2c334db4d37823fcdf05654e70317eca0fdb94ab/orcapen_sc_pdk/tech.py#L892-L924
[op-physical-layer]: https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/2c334db4d37823fcdf05654e70317eca0fdb94ab/orcapen_sc_pdk/tech.py#L1027-L1063
[op-get-stack]: https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/2c334db4d37823fcdf05654e70317eca0fdb94ab/orcapen_sc_pdk/tech.py#L1475-L1500
[op-test-facts]: https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/2c334db4d37823fcdf05654e70317eca0fdb94ab/tests/test_layer_numbering.py#L276
[op-test-m1]: https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/2c334db4d37823fcdf05654e70317eca0fdb94ab/tests/test_layer_numbering.py#L344
[op-test-gap]: https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/2c334db4d37823fcdf05654e70317eca0fdb94ab/tests/test_layer_numbering.py#L389
[op-test-eleven]: https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/2c334db4d37823fcdf05654e70317eca0fdb94ab/tests/test_layer_numbering.py#L405
[op-test-metal-past]: https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/2c334db4d37823fcdf05654e70317eca0fdb94ab/tests/test_layer_numbering.py#L432
[op-test-airbridge-past]: https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/2c334db4d37823fcdf05654e70317eca0fdb94ab/tests/test_layer_numbering.py#L482
[op-simple-pad-semantics]: https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/2c334db4d37823fcdf05654e70317eca0fdb94ab/orcapen_sc_pdk/cells/simulation/scgsim/simple_pad.py#L78-L100
[op-net-ports]: https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/2c334db4d37823fcdf05654e70317eca0fdb94ab/orcapen_sc_pdk/port_operations.py#L136-L160
[op-net-ports-test]: https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/2c334db4d37823fcdf05654e70317eca0fdb94ab/tests/test_net_ports.py#L64
[op-check-drc]: https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/2c334db4d37823fcdf05654e70317eca0fdb94ab/orcapen_sc_pdk/checks.py#L37-L70
[op-main-block]: https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/2c334db4d37823fcdf05654e70317eca0fdb94ab/orcapen_sc_pdk/cells/simulation/small_airbridge_chip.py#L155-L168
[op-test-main-form]: https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/2c334db4d37823fcdf05654e70317eca0fdb94ab/tests/test_cell_main_blocks.py#L179
[op-test-main-preview]: https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/2c334db4d37823fcdf05654e70317eca0fdb94ab/tests/test_cell_main_blocks.py#L195
[op-test-main-drc]: https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/2c334db4d37823fcdf05654e70317eca0fdb94ab/tests/test_cell_main_blocks.py#L202
[op-test-sim-drc]: https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/2c334db4d37823fcdf05654e70317eca0fdb94ab/tests/test_simulation_drc.py#L60
[op-test-short]: https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/2c334db4d37823fcdf05654e70317eca0fdb94ab/tests/test_simulation_drc.py#L118
[op-ci-sim-drc]: https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/2c334db4d37823fcdf05654e70317eca0fdb94ab/.github/workflows/simulation-checks.yml#L3-L43

[sg-calc-table]: https://github.com/NCUPHY-LTLab/scgsim/blob/4c3edcabf20964a3e8045634bffcf7b6078eea8c/docs/reference/supported-calculations.qmd#L17-L24
[sg-same-model]: https://github.com/NCUPHY-LTLab/scgsim/blob/4c3edcabf20964a3e8045634bffcf7b6078eea8c/docs/reference/supported-calculations.qmd#L28-L31
[sg-surface-epr-req]: https://github.com/NCUPHY-LTLab/scgsim/blob/4c3edcabf20964a3e8045634bffcf7b6078eea8c/docs/reference/supported-calculations.qmd#L43-L48
[sg-not-available]: https://github.com/NCUPHY-LTLab/scgsim/blob/4c3edcabf20964a3e8045634bffcf7b6078eea8c/docs/reference/supported-calculations.qmd#L68-L75
[sg-epr-concept]: https://github.com/NCUPHY-LTLab/scgsim/blob/4c3edcabf20964a3e8045634bffcf7b6078eea8c/docs/concepts/surface-epr.qmd#L14-L17
[sg-epr-interfaces]: https://github.com/NCUPHY-LTLab/scgsim/blob/4c3edcabf20964a3e8045634bffcf7b6078eea8c/docs/concepts/surface-epr.qmd#L69-L79
[sg-surface-epr-src]: https://github.com/NCUPHY-LTLab/scgsim/blob/4c3edcabf20964a3e8045634bffcf7b6078eea8c/src/scgsim/palace/config/surface_epr.py#L29
[sg-hfss-epr]: https://github.com/NCUPHY-LTLab/scgsim/blob/4c3edcabf20964a3e8045634bffcf7b6078eea8c/src/scgsim/aedt/eigenmode.py#L149
[sg-upstream]: https://github.com/NCUPHY-LTLab/scgsim/blob/4c3edcabf20964a3e8045634bffcf7b6078eea8c/docs/contribute/goals-and-upstream.qmd#L11-L23
[sg-scope-semantics]: https://github.com/NCUPHY-LTLab/scgsim/blob/4c3edcabf20964a3e8045634bffcf7b6078eea8c/docs/reference/supported-scope.qmd#L167
[sg-plan-calls]: https://github.com/NCUPHY-LTLab/scgsim/blob/4c3edcabf20964a3e8045634bffcf7b6078eea8c/docs/reference/specs/geometry-plan.qmd#L42-L45
[sg-sidecar-term]: https://github.com/NCUPHY-LTLab/scgsim/blob/4c3edcabf20964a3e8045634bffcf7b6078eea8c/docs/reference/terms-and-units.qmd#L63-L64
[sg-inspect-source]: https://github.com/NCUPHY-LTLab/scgsim/blob/4c3edcabf20964a3e8045634bffcf7b6078eea8c/docs/guides/inspect-the-source.qmd#L11-L39
[sg-entity-id]: https://github.com/NCUPHY-LTLab/scgsim/blob/4c3edcabf20964a3e8045634bffcf7b6078eea8c/src/scgsim/geometry/source/plan_assembly.py#L449-L469
[sg-polygon-record]: https://github.com/NCUPHY-LTLab/scgsim/blob/4c3edcabf20964a3e8045634bffcf7b6078eea8c/src/scgsim/geometry/source/occurrence.py#L257-L283
[sg-sidecar-records]: https://github.com/NCUPHY-LTLab/scgsim/blob/4c3edcabf20964a3e8045634bffcf7b6078eea8c/src/scgsim/contracts/sgb_sidecar/records.py#L258-L291
[sg-test-lineage]: https://github.com/NCUPHY-LTLab/scgsim/blob/4c3edcabf20964a3e8045634bffcf7b6078eea8c/tests/test_sgb_sidecar.py#L481
[sg-test-occurrence]: https://github.com/NCUPHY-LTLab/scgsim/blob/4c3edcabf20964a3e8045634bffcf7b6078eea8c/tests/test_sgb_priority.py#L163
[sg-sim-drc]: https://github.com/NCUPHY-LTLab/scgsim/blob/4c3edcabf20964a3e8045634bffcf7b6078eea8c/src/scgsim/palace/simulation/core.py#L396

[gf-tag]: https://github.com/gdsfactory/gdsfactory/releases/tag/v9.48.0
[gf-layer-level]: https://github.com/gdsfactory/gdsfactory/blob/v9.48.0/gdsfactory/technology/layer_stack.py#L325-L392
[gf-validators]: https://github.com/gdsfactory/gdsfactory/blob/v9.48.0/gdsfactory/technology/layer_stack.py#L398-L433
[gf-layer-stack]: https://github.com/gdsfactory/gdsfactory/blob/v9.48.0/gdsfactory/technology/layer_stack.py#L446-L455

[qp-tag]: https://github.com/gdsfactory/quantum-rf-pdk/releases/tag/v0.4.4
[qp-flip-layers]: https://github.com/gdsfactory/quantum-rf-pdk/blob/v0.4.4/qpdk/tech.py#L48-L58
[qp-transmon]: https://github.com/gdsfactory/quantum-rf-pdk/blob/v0.4.4/qpdk/cells/transmon.py#L244-L252
[qp-stack]: https://github.com/gdsfactory/quantum-rf-pdk/blob/v0.4.4/qpdk/tech.py#L178-L306

[gs-pypi]: https://pypi.org/project/gsim/0.11.0/
[gs-tag]: https://github.com/doplaydo/gsim-legacy/tree/0.11.0
[gs-readme-overview]: https://github.com/doplaydo/gsim-legacy/blob/0.11.0/README.md?plain=1#L11-L12
[gs-readme-solvers]: https://github.com/doplaydo/gsim-legacy/blob/0.11.0/README.md?plain=1#L15-L22
[gs-pyproject]: https://github.com/doplaydo/gsim-legacy/blob/0.11.0/pyproject.toml#L16
[gs-problem-types]: https://github.com/doplaydo/gsim-legacy/blob/0.11.0/src/gsim/palace/mesh/config_generator.py#L823-L830
[gs-domains]: https://github.com/doplaydo/gsim-legacy/blob/0.11.0/src/gsim/palace/mesh/config_generator.py#L962-L965
[gs-epr-notebook]: https://github.com/doplaydo/gsim-legacy/blob/0.11.0/nbs/palace_qpdk_filled_qubit_test_chip.ipynb
[gs-net-groups]: https://github.com/doplaydo/gsim-legacy/blob/0.11.0/src/gsim/palace/mesh/net_groups.py#L1-L16
[gs-nets]: https://github.com/doplaydo/gsim-legacy/blob/0.11.0/src/gsim/palace/mesh/nets.py#L1-L11
[gs-validate-config]: https://github.com/doplaydo/gsim-legacy/blob/0.11.0/src/gsim/palace/base.py#L1664-L1700
[gs-validate-mesh]: https://github.com/doplaydo/gsim-legacy/blob/0.11.0/src/gsim/palace/mesh/validation.py#L584-L592
[gdsfp-pypi]: https://pypi.org/project/gdsfactoryplus/2.4.588/

[qm-pypi]: https://pypi.org/project/quantum-metal/0.10.2/
[qm-qcomponent]: https://github.com/qiskit-community/qiskit-metal/blob/v0.10.2/src/qiskit_metal/qlibrary/core/base.py#L64-L80
[qm-flipchip]: https://github.com/qiskit-community/qiskit-metal/blob/v0.10.2/src/qiskit_metal/designs/design_flipchip.py#L28-L40
[qm-ls-columns]: https://github.com/qiskit-community/qiskit-metal/blob/v0.10.2/src/qiskit_metal/toolbox_metal/layer_stack_handler.py#L20-L28
[qm-ls-unique]: https://github.com/qiskit-community/qiskit-metal/blob/v0.10.2/src/qiskit_metal/toolbox_metal/layer_stack_handler.py#L228-L247
[qm-renderers]: https://github.com/qiskit-community/qiskit-metal/tree/v0.10.2/src/qiskit_metal/renderers
[qm-readme-fem]: https://github.com/qiskit-community/qiskit-metal/blob/v0.10.2/README.md?plain=1#L34
[qm-readme-drc]: https://github.com/qiskit-community/qiskit-metal/blob/v0.10.2/README.md?plain=1#L35
[qm-epr]: https://github.com/qiskit-community/qiskit-metal/blob/v0.10.2/src/qiskit_metal/analyses/quantization/energy_participation_ratio.py#L22-L38

[kq-tag]: https://github.com/iqm-finland/KQCircuits/tree/v4.9.20
[kq-readme]: https://github.com/iqm-finland/KQCircuits/blob/v4.9.20/README.rst?plain=1#L7-L8
[kq-sim-tools]: https://github.com/iqm-finland/KQCircuits/blob/v4.9.20/docs/user_guide/simulations.rst?plain=1#L4-L8
[kq-epr]: https://github.com/iqm-finland/KQCircuits/blob/v4.9.20/docs/user_guide/simulation/simulation_features.rst?plain=1#L78-L94
[kq-sim-stack]: https://github.com/iqm-finland/KQCircuits/blob/v4.9.20/klayout_package/python/kqcircuits/simulations/simulation.py#L50-L72
[kq-validate]: https://github.com/iqm-finland/KQCircuits/blob/v4.9.20/klayout_package/python/kqcircuits/simulations/export/simulation_validate.py#L39-L40
