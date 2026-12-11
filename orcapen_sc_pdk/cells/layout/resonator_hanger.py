"""CPW hanger section used as the resonator anchor near a readout line."""

from math import isfinite
from typing import Literal

import gdsfactory as gf
from gdsfactory.typings import CrossSectionSpec

import orcapen_sc_pdk.curve_sampling as curves
from orcapen_sc_pdk.helpers.layout.input_checks import check_finite_positive
from orcapen_sc_pdk.ports import add_mesh_port
from orcapen_sc_pdk.tech import LAYER, Layer


@gf.cell(tags=["layout", "resonator", "hanger"])
def resonator_hanger(
    coupling_length: float = 200.0,
    straight_length: float = 160.0,
    # XS
    cpw_xs: CrossSectionSpec = "cpw_6_10_6",
    cpw_radius: float = 100.0,
    bend_npoints: int | None = None,
    bend_segment2_angle: Literal[-90, 90] = -90,
    # Layers
    draw_layer: Layer = LAYER.D0_TOP_M1_DRAW,
    etch_layer: Layer = LAYER.D0_TOP_M1_ETCH,
    ground_mask_layer: Layer = LAYER.D0_TOP_GROUND_MASK,
    curve_sampling: curves.CurveSampling = curves.FABRICATION,
) -> gf.Component:
    """Return the hanger head of a readout resonator.

    The hanger is one CPW (coplanar waveguide) path: a coupling straight along
    +x that runs beside the readout line, a 90° Euler bend that turns away
    from it towards +y, a straight, and a second 90° Euler bend. The coupling
    straight is centered at the origin so parent qubit/chip cells can align
    the hanger to a physical qubit pocket without re-solving the CPW path.
    ``info["length"]`` is the centerline length of the whole path.

    Parameters (lengths in µm, each a whole number of nanometres):

    - ``coupling_length``: length of the coupling straight, 0 or at least
      2 nm.
    - ``straight_length``: length of the straight between the two bends, 0 or
      at least 2 nm.
    - ``cpw_xs``: the CPW cross-section; its layers are replaced by
      ``draw_layer``, ``etch_layer`` and ``ground_mask_layer``.
    - ``cpw_radius``: radius of both bends, greater than 0. An Euler bend keeps
      the footprint of a circular bend of this radius. A bend too tight for
      the cross-section, whose inner edge would fold or draw chords under
      2√2 nm, is refused (``curve_sampling.bend``).
    - ``bend_npoints``: points per bend, greater than 0; ``None`` takes the
      count from ``curve_sampling``.
    - ``bend_segment2_angle``: the turn of the second bend, ``-90`` or ``90``.
      ``-90`` turns clockwise, so ``o_hanger_end`` faces +x, away from the
      coupling straight's start; ``90`` turns counter-clockwise, so it faces
      -x, back over the coupling straight.
    - ``draw_layer``, ``etch_layer``, ``ground_mask_layer``: the center
      conductor, the etched gaps and the ground mask.
    - ``curve_sampling``: how the bends are sampled.

    Ports:

    - ``o_hanger_start``: the coupling straight's start, facing 180°.
    - ``o_hanger_center``: the origin, facing 0°. A placement anchor, not a
      route terminus.
    - ``o_hanger_end``: the second bend's end, where the resonator body
      continues.
    - ``o_hanger_readout_coupling_start`` and ``o_hanger_readout_coupling_end``:
      the span along x that faces the readout line, from the coupling
      straight's start (the same point and direction as ``o_hanger_start``)
      to the x where the first bend ends, on the coupling straight's axis,
      facing 0°.
    - ``o_mesh_hanger_coupling``, ``o_mesh_hanger_straight``: mesh ports at the
      centers of the coupling straight and the straight between the bends.
    """

    for name, value in (("coupling_length", coupling_length), ("straight_length", straight_length)):
        if not (isfinite(value) and value >= 0):
            raise ValueError(f"{name} must be finite and non-negative, got {value!r}.")
        if value:
            check_finite_positive(name, value, drawn=True)
    check_finite_positive("cpw_radius", cpw_radius)
    for name, value in (
        ("coupling_length", coupling_length),
        ("straight_length", straight_length),
        ("cpw_radius", cpw_radius),
    ):
        # An off-grid length moves the parts after it off the grid (R16, #62).
        grid_steps = value / gf.kcl.dbu
        if abs(grid_steps - round(grid_steps)) > 1e-6:
            raise ValueError(
                f"{name} must be a whole number of {gf.kcl.dbu} um grid steps, got {value!r}."
            )
    if bend_segment2_angle not in (-90, 90):
        raise ValueError(
            f"bend_segment2_angle must be either -90 or 90, got {bend_segment2_angle!r}."
        )
    if bend_npoints is not None and bend_npoints <= 0:
        raise ValueError(f"bend_npoints must be positive or None, got {bend_npoints!r}.")

    c = gf.Component()

    cpw_xs_instance = gf.get_cross_section(
        cpw_xs,
        draw_layer=draw_layer,
        etch_layer=etch_layer,
        ground_mask_layer=ground_mask_layer,
        radius=cpw_radius,
    )

    coupling_component = gf.components.straight(
        length=coupling_length,
        cross_section=cpw_xs_instance,
    )
    bend_kwargs = {
        "radius": cpw_radius,
        "cross_section": cpw_xs_instance,
    }
    if bend_npoints is not None:
        bend_kwargs["npoints"] = bend_npoints
    bend_segment1_component = curves.bend_euler(
        angle=90,
        **bend_kwargs,
        sampling=curve_sampling,
    )
    straight_component = gf.components.straight(
        length=straight_length,
        cross_section=cpw_xs_instance,
    )
    bend_segment2_component = curves.bend_euler(
        angle=bend_segment2_angle,
        **bend_kwargs,
        sampling=curve_sampling,
    )

    coupling_segment = c << coupling_component
    bend_segment1 = c << bend_segment1_component
    straight_segment = c << straight_component
    bend_segment2 = c << bend_segment2_component

    # Anchor convention: the coupling section center is the parent placement
    # point; downstream CPW geometry grows from its end port.
    coupling_segment.move(origin=coupling_segment.center, destination=(0, 0))
    bend_segment1.connect("o1", coupling_segment.ports["o2"])
    straight_segment.connect("o1", bend_segment1.ports["o2"])
    bend_segment2.connect("o1", straight_segment.ports["o2"])
    cpw_draw_width = float(cpw_xs_instance.width)

    c.add_port(
        name="o_hanger_start",
        port=coupling_segment.ports["o1"],
        layer=draw_layer,
    )
    c.add_port(
        name="o_hanger_center",
        center=coupling_segment.center,
        width=coupling_segment.ports["o1"].width,
        orientation=0,
        layer=draw_layer,
    )
    c.add_port(
        name="o_hanger_end",
        port=bend_segment2.ports["o2"],
        layer=draw_layer,
    )
    c.add_port(
        name="o_hanger_readout_coupling_start",
        port=coupling_segment.ports["o1"],
        layer=draw_layer,
    )
    c.add_port(
        name="o_hanger_readout_coupling_end",
        center=(bend_segment1.ports["o2"].x, coupling_segment.ports["o1"].y),
        width=coupling_segment.ports["o2"].width,
        orientation=0,
        layer=draw_layer,
    )
    add_mesh_port(
        c,
        name="o_mesh_hanger_coupling",
        center=coupling_segment.center,
        width=cpw_draw_width,
        orientation=0,
        layer=draw_layer,
    )
    add_mesh_port(
        c,
        name="o_mesh_hanger_straight",
        center=straight_segment.center,
        width=cpw_draw_width,
        orientation=straight_segment.ports["o1"].orientation,
        layer=draw_layer,
    )

    c.info["length"] = (
        coupling_length
        + straight_length
        + curves.design_length(bend_segment1_component)
        + curves.design_length(bend_segment2_component)
    )

    curves.record_sampling(c, curve_sampling)
    return c


if __name__ == "__main__":
    # Imported here so importing a cell module does not load the preview. The cell
    # declares no component_semantics, so there is nothing to check (H5).
    from orcapen_sc_pdk.pdk import activate
    from orcapen_sc_pdk.preview import show

    activate()
    component = resonator_hanger()
    show(component)
