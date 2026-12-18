---
title: "Model Gallery"
sidebar: simulation
---

These seven families are public source layouts for inspecting pads, curved
strips, finite CPW and multi-level structures. The thumbnails show actual
source polygons; **Image** opens the full view and detail panels. Axes are in
micrometres. Colours distinguish positive metal, die footprints, ground masks
and nonmetal locators. No simulation cell draws its ground: each draws its
signal or pad, its die and its mask, and SCGSim derives the ground as the die
minus the mask ([R19](../contributing/companion-layers.md#r19)).

::: {.callout-note title="Source layout inspection, not solver results"}
These images show source geometry, not solver results. They do not establish
native geometry conversion, contact conformity, mesh quality, or a successful
solve.
:::

| Model and source | Layout |
| --- | --- |
| **01 Square pad**<br>[<code>grounded_square_pad_<wbr>qubit_coupon()</code>](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/aee7f8b848895f2d107f6b086310e866e8381f73/orcapen_sc_pdk/cells/simulation/scgsim/simple_pad.py)<br>Default 200&nbsp;µm island and 20&nbsp;µm opening gap, with a nonmetal junction locator. | ![Square pad: footprint and opening detail.](../_static/images/test-components/01-source.png){width=220}<br>{{< askr-image-view src="../_static/images/test-components/01-source.png" label="View 01" >}} |
| **02 Circular disk**<br>[<code>grounded_circular_pad_<wbr>qubit_coupon()</code>](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/aee7f8b848895f2d107f6b086310e866e8381f73/orcapen_sc_pdk/cells/simulation/scgsim/simple_pad.py)<br>Outer radius 100&nbsp;µm, inner radius zero. | ![Circular disk: footprint and locator detail.](../_static/images/test-components/02-source.png){width=220}<br>{{< askr-image-view src="../_static/images/test-components/02-source.png" label="View 02" >}} |
| **03 Annulus**<br>`inner_radius_um=80`<br>Same circular factory with `inner_radius_um=80`. The inner hole is nonmetal, not Ground. | ![Annulus: actual inner hole and outer opening.](../_static/images/test-components/03-source.png){width=220}<br>{{< askr-image-view src="../_static/images/test-components/03-source.png" label="View 03" >}} |
| **04A Circular-arc strip**<br>[<code>straight_to_<wbr>circular_strip()</code>](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/aee7f8b848895f2d107f6b086310e866e8381f73/orcapen_sc_pdk/cells/simulation/scgsim/simple_pad.py)<br>Straight portions joined to the source circular arc; no background Ground or JJ. | ![Circular-arc strip: footprint and endpoint detail.](../_static/images/test-components/04a-source.png){width=220}<br>{{< askr-image-view src="../_static/images/test-components/04a-source.png" label="View 04A" >}} |
| **04B Interpolation strip**<br>[<code>interpolation_<wbr>spline_strip()</code>](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/aee7f8b848895f2d107f6b086310e866e8381f73/orcapen_sc_pdk/cells/simulation/scgsim/spline_strip.py)<br>Piecewise cubic Hermite graph through the source points. | ![Interpolation strip: actual source polygon and ports.](../_static/images/test-components/04b-source.png){width=220}<br>{{< askr-image-view src="../_static/images/test-components/04b-source.png" label="View 04B" >}} |
| **04C B-spline strip**<br>[<code>bspline_strip()</code>](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/aee7f8b848895f2d107f6b086310e866e8381f73/orcapen_sc_pdk/cells/simulation/scgsim/spline_strip.py)<br>Degree-three rational B-spline with explicit controls, knots and weights. | ![B-spline strip: actual source polygon and ports.](../_static/images/test-components/04c-source.png){width=220}<br>{{< askr-image-view src="../_static/images/test-components/04c-source.png" label="View 04C" >}} |
| **05 Finite CPW**<br><code>finite_ground_<wbr>cpw_coupon()</code><br>Draws the signal, the die and a mask over the signal and both gaps: length 500&nbsp;µm, signal 10&nbsp;µm, gaps 6&nbsp;µm. SCGSim derives the two 80&nbsp;µm grounds. | ![Finite CPW: signal, mask and die; the grounds are derived.](../_static/images/test-components/05-source.png){width=220}<br>{{< askr-image-view src="../_static/images/test-components/05-source.png" label="View 05" >}} |
| **06 Flip-chip pad**<br>[<code>flip_chip_<wbr>pad_coupon()</code>](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/aee7f8b848895f2d107f6b086310e866e8381f73/orcapen_sc_pdk/cells/simulation/scgsim/test_components.py)<br>Lower pad, the upper die with an empty mask (SCGSim derives its whole bottom face as ground) and four existing bumps at (±250, ±250)&nbsp;µm. | ![Flip-chip source: lower die with pad and bumps, upper die with nothing drawn, plus bump detail.](../_static/images/test-components/06-source.png){width=220}<br>{{< askr-image-view src="../_static/images/test-components/06-source.png" label="View 06" >}} |
| **07 CPW airbridge**<br>[<code>cpw_<wbr>airbridge_coupon()</code>](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/aee7f8b848895f2d107f6b086310e866e8381f73/orcapen_sc_pdk/cells/simulation/scgsim/test_components.py)<br>Draws the signal, the die, a mask over the signal and both gaps, and the existing deck and two piers crossing above Signal. SCGSim derives the ground the piers land on. | ![Airbridge source: signal, mask, deck and pier overlap detail.](../_static/images/test-components/07-source.png){width=220}<br>{{< askr-image-view src="../_static/images/test-components/07-source.png" label="View 07" >}} |
: {tbl-colwidths="[60,40]"}

## Checked by Simulation DRC {#checked-by-simulation-drc}

The `simulation-drc` CI job checks eight of these cells on every pull request:
01, 02, 04A, 04B, 04C, 05, 06 and 07. It builds each at
`curve_sampling="simulation"`, binds the Nets its examples use, and runs
[Simulation DRC](../simulation/check-layout.qmd) for Palace Eigenmode and
Palace Electrostatic; the job fails if SCGSim refuses any of them. 03 is 02's
factory with a hole and is not checked on its own. A pass means SCGSim can
build and mesh the model, not that a solve has been run.

## Driven Terminal: Lumped and Wave Port comparison

This selected source-layout pair uses the same through CPW, straight MTL
coupling section and short–open meander resonator. It lets readers compare
excitation geometry while keeping the resonator, Ground and airbridges fixed.
These are source geometry inspection plates, not native port assignments or
solver results.

| Layout and distinction | Inspection plate |
| --- | --- |
| **Lumped**<br>Two launchers and internal nonmetal Signal–Ground sheets. | ![Lumped source layout: shared resonator, bridge placement and internal sheet detail.](../_static/images/test-components/driven-terminal-lumped-resonator.png){width=260}<br>{{< askr-image-view src="../_static/images/test-components/driven-terminal-lumped-resonator.png" label="View Lumped" >}} |
| **Wave**<br>No launchers; constant-width CPW ends at the finite boundary. | ![Wave source layout: the same resonator and bridges with boundary-cut CPW ends.](../_static/images/test-components/driven-terminal-wave-resonator.png){width=260}<br>{{< askr-image-view src="../_static/images/test-components/driven-terminal-wave-resonator.png" label="View Wave" >}} |
: {tbl-colwidths="[60,40]"}


| Excitation detail | Lumped | Wave |
| --- | --- | --- |
| End geometry | Launcher pads and tapers | Boundary-cut CPW; no launcher or taper |
| Sheet intent | Existing 85 × 150 µm nonmetal sheet inside each launcher end gap | Proposed exterior YZ sheet at each CPW cut |
| Proposed direction | Sheet normal +Z; integration Signal → Ground | Exterior normals −X / +X; reference Ground on both sides of Signal |
| Current status | Source sheet geometry, not an assigned native terminal | Boundary geometry and proposed wave-sheet intent, not a solved port mode |

Each layout has **17 airbridges**: 11 on constant-width through leads and six
at the canonical meander's straight-section centres. The lowest meander row
is omitted because the same bridge span would also cross the through TL.
The through bridges stay outside the coupling and adjacent-turn exclusion;
there are no bridges on launchers, tapers, bends or the open cap.

::: {.callout-important title="Preview placement is not a design rule"}
Placement and pitch are preview settings, not fabrication rules or proof of
slotline suppression.
:::

These assemblies use a 12 µm-wide central deck with **14 × 14 µm full end
landings**, covering the existing 14 × 14 µm piers. The deck's overall span is
98 µm. This assembly-owned shape differs from unchanged family 07 above,
whose stock deck only partially covers each pier. The shared source stack is
100 nm base M1, 3 µm post height above M1 and a 0.3 µm deck: posts Z =
0.1–3.1 µm, deck Z = 3.1–3.4 µm. [Layers & Stack](../start/layers.qmd)
describes the physical layers and stack.

The selected assembly from the
[public PDK source](https://github.com/OrPenStrike/orcapen-sc-pdk/tree/7f89c3381097ac894705e8c54434ebfbfc758693)
provides
`cpw_meander_airbridge_lumped_coupon()` and
`cpw_meander_airbridge_wave_coupon()`. Both use one shared source implementation
and expose the complete body, occurrence and neutral support declarations.
[Downloads](../simulation/downloads.qmd#cpw-meander) lists the RLC and
Terminal examples of this pair. These coupons declare no `component_semantics`,
so SCGSim 3.0.0rc6 cannot build them yet, and Simulation DRC does not check
them.

::: {.callout-note title="Topology does not establish mode equivalence"}
The short–open topology does not establish a target frequency, exact
quarter-wavelength design, native connectivity or Lumped/Wave equivalence.
:::

## Build a registered source layout

Start with [Install & Activate](../getting-started.md), then choose a factory
from [Cells](index.md). Use [Layers & Stack](../start/layers.qmd) for physical
heights and [Materials & Interfaces](../start/materials.qmd) for model properties.

## Reading the curved-strip variants

04B interpolates through (−200, 0), (−100, 60), (0, −40), (100, 60), (200, 0)
µm. Endpoint slopes are zero; interior slopes use centred secants. Its source
polygon samples each Hermite span at 32 uniform parameter positions plus the
final endpoint. SCG's native OCC interpolation uses a different curve law:
matching through-points is not exact native curve equivalence.

04C uses controls (−200, 0), (−100, 0), (0, 150), (100, −30), (200, −30) µm,
degree 3, unit weights, distinct knots (0, 0.5, 1) and multiplicities (4, 1, 4).
Controls are not through-points. The source polygon uses 64 uniform parameter
samples per knot span plus the final endpoint; no fitting is performed.

Both spline strips have boundary graphs separated by 10 µm in Y, not constant
normal width. The end caps close the actual metal polygon; `o1` and `o2` follow
the endpoint tangents.

The 2095/0 mask covers the whole die, so SCGSim derives no background Ground;
these strip factories do not assign final electrical Nets, Ground or JJ.

## Reading the multi-level views

06 shows the upper die separately. It draws only its die and no mask, so
SCGSim derives the whole face as ground. That metal is the **bottom** face of
the upper die, outward −Z, at Z = 8.1–8.2 µm. Indium bumps span 0.1–8.1 µm; the 2085/1 UBM footprints
remain separate source process detail, excluded from simulation by PDK policy.
The lower child's unused nonmetal locator is not forwarded by this assembly.

07 separates Signal, the mask over Signal and both gaps (the ground is derived
from it), deck 2060/0 and piers 2060/1 by layer. Piers
span Z = 0.1–3.1 µm and the deck 3.1–3.4 µm. Its actual deck is 12 × 84 µm
and piers are 14 × 14 µm at Y = ±42 µm: each deck/pier overlap is 12 × 7 µm,
not full pier coverage.

Source contact intent is not native connectivity proof.

## Simulation scope

[Downloads](../simulation/downloads.qmd) lists the pad and CPW examples, and
the geometry notebooks that inspect 04A/B/C, 06 and 07. Their notebooks carry
no execution output.

05 retains the existing signal, mask and die; the 80 µm grounds are derived. Current 3D examples use the
PDK Al stack; historical Nb/sheet outputs retain their original model. The
Q2D CPW example uses gap 10 µm and
ground 40 µm, not this 3D coupon's gap 6 µm and ground 80 µm; it is not an
automatic equivalent slice. Historical 200 nm M1 evidence retains its original
identity and is not relabelled as the current 100 nm default.
