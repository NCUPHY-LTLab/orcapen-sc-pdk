"""Composite readout resonator cells with explicit length ownership."""

from collections.abc import Sequence
from functools import partial
from typing import Literal

import gdsfactory as gf
from gdsfactory.typings import ComponentSpec, CrossSectionSpec

import orcapen_sc_pdk.curve_sampling as curves
from orcapen_sc_pdk.cells.layout.resonator_hanger import resonator_hanger
from orcapen_sc_pdk.cells.layout.resonator_meander import resonator_meander
from orcapen_sc_pdk.helpers.layout.cpw import add_cpw_open_end
from orcapen_sc_pdk.helpers.layout.etch import add_etch_for_component
from orcapen_sc_pdk.helpers.layout.input_checks import check_finite_positive
from orcapen_sc_pdk.ports import add_mesh_port
from orcapen_sc_pdk.tech import (
    LAYER,
    Layer,
)

# The route to the qubit segment starts where the meander ends, and the meander's
# end moves with its length, so the two are solved together: a pass stops once the
# route length changes by no more than the 1 nm grid, or after the last pass.
_ROUTE_LENGTH_PASSES = 12
_ROUTE_LENGTH_TOLERANCE_UM = 1e-3


@gf.cell(tags=["layout", "resonator", "hanger", "meander"])
def resonator(
    length: float = 4000.0,
    meanders: int = 6,
    coupling_length: float = 200.0,
    hanger_straight_length: float = 160.0,
    hanger_bend_segment2_angle: Literal[-90, 90] = 90,
    tail_straight_length: float = 0.0,
    tail_bend_angle: Literal[-90, 0, 90] = 0,
    tail_after_bend_length: float = 0.0,
    qubit_resonator_segment_reference_point: tuple[float, float] | None = None,
    qubit_resonator_segment_length: float = 0.0,
    qubit_resonator_segment_gap: float = 10.0,
    route_to_qubit_resonator_segment: bool = False,
    # XS
    cpw_xs: CrossSectionSpec = "cpw_6_10_6",
    cpw_radius: float = 100.0,
    hanger_radius: float | None = None,
    meander_radius: float | None = None,
    tail_radius: float | None = None,
    bend_npoints: int | None = None,
    meander_bend_spec: ComponentSpec = "bend_euler",
    tail_bend_spec: ComponentSpec = "bend_euler",
    meander_straight_length_weights: tuple[float, ...] | None = None,
    meander_start_with_bend: bool = False,
    meander_end_with_bend: bool = False,
    open_end: bool = True,
    # Layers
    draw_layer: Layer = LAYER.D0_TOP_M1_DRAW,
    etch_layer: Layer = LAYER.D0_TOP_M1_ETCH,
    ground_mask_layer: Layer = LAYER.D0_TOP_GROUND_MASK,
    curve_sampling: curves.CurveSampling = curves.FABRICATION,
) -> gf.Component:
    """Create a hanger + meander + optional tail CPW resonator.

    The resonator is one CPW (coplanar waveguide) path: a ``resonator_hanger``
    whose coupling straight is centered at the origin, a ``resonator_meander``
    from the hanger's end, and an optional tail (a straight, a bend, a
    straight). Optionally a qubit segment, a straight conductor with a round
    end that sits in a qubit pocket, is placed at an anchor the parent gives,
    and the path is routed into it.

    ``length`` is the target centerline length of the full resonator, including
    the hanger, the meander, the optional tail segment, the optional route to a
    qubit resonator segment, and that qubit segment itself. The meander absorbs
    the remaining length after the fixed and routed lengths are accounted for.
    This keeps the parent-facing resonator contract stable while allowing the
    local hanger/tail/qubit-pocket geometry to change independently.

    Parameters (lengths and positions in µm):

    - ``length``: the target centerline length, greater than 0. What the other
      parts leave for the meander must be greater than 0 and longer than the
      meander's bends (see ``resonator_meander``).
    - ``meanders``: the meander's number of 180° bends, 0 or more.
    - ``coupling_length``, ``hanger_straight_length``,
      ``hanger_bend_segment2_angle``: the hanger's ``coupling_length``,
      ``straight_length`` and ``bend_segment2_angle`` (see
      ``resonator_hanger``): its lengths and its radius are whole numbers of
      nanometres. The default ``90`` turns the hanger's end back over the
      coupling straight.
    - ``tail_straight_length``: a straight after the meander, 0 or more; 0
      leaves it out.
    - ``tail_bend_angle``: a bend after that straight, ``-90`` (clockwise),
      ``90`` (counter-clockwise) or ``0`` (no bend).
    - ``tail_after_bend_length``: a straight after the tail bend, 0 or more; 0
      leaves it out.
    - ``qubit_resonator_segment_reference_point``: where the qubit segment's
      port lands, in this cell's frame; ``None`` draws no segment. The segment
      runs from its port towards -y.
    - ``qubit_resonator_segment_length``: the segment's length, from its port
      to the tip of its round end; with a segment it must exceed half the CPW
      width. It counts towards ``length``.
    - ``qubit_resonator_segment_gap``: the segment's ground clearance on every
      side, 0 or more.
    - ``route_to_qubit_resonator_segment``: route from the end of the tail
      into the segment's port; needs the reference point. The route's length
      counts towards ``length``. Without the route the segment is a separate
      conductor and the path ends at the tail.
    - ``cpw_xs``: the CPW cross-section of every part; its layers are replaced
      by ``draw_layer``, ``etch_layer`` and ``ground_mask_layer``.
    - ``cpw_radius``: the bend radius of the hanger and the meander, greater
      than 0. ``hanger_radius`` and ``meander_radius`` replace it for one of
      them; ``tail_radius`` is the radius of the tail bend and of the route's
      bends, and ``None`` takes ``meander_radius``. Each radius must leave room
      for the cross-section's half-width plus gap inside the bend; the cell
      does not check this.
    - ``bend_npoints``: points per bend of the hanger, meander and tail,
      greater than 0; ``None`` takes the count from ``curve_sampling``.
    - ``meander_bend_spec``, ``tail_bend_spec``: the meander's 180° bend and
      the tail bend.
    - ``meander_straight_length_weights``, ``meander_start_with_bend``,
      ``meander_end_with_bend``: the meander's ``straight_length_weights``,
      ``start_with_bend`` and ``end_with_bend``.
    - ``open_end``: without the route, end the CPW at ``o2`` with an open end
      (``add_cpw_open_end``).
    - ``draw_layer``, ``etch_layer``, ``ground_mask_layer``: the center
      conductor, the etched gaps and the ground mask.
    - ``curve_sampling``: how the curves are sampled.

    Ports:

    - ``o1``, ``o_hanger_center``, ``o_hanger_end``,
      ``o_hanger_readout_coupling_start``, ``o_hanger_readout_coupling_end``:
      the hanger's ports; ``o1`` is its ``o_hanger_start``.
    - ``o_qubit_resonator_segment``: the segment's port, at the reference point
      facing 90°, when there is a segment.
    - ``o2``: the far end. With the route it is the segment's port; with an
      open end, the open end's outer edge, a placement port; otherwise the
      CPW's end.
    - ``o_mesh_resonator``: a mesh port at the hanger's center.

    ``info`` holds ``length`` (the target), ``hanger_length``,
    ``meander_length``, ``tail_length``, ``qubit_route_length`` and
    ``qubit_resonator_segment_length``.
    """

    check_finite_positive("length", length)
    for name, value in (
        ("tail_straight_length", tail_straight_length),
        ("tail_after_bend_length", tail_after_bend_length),
        ("qubit_resonator_segment_gap", qubit_resonator_segment_gap),
        ("qubit_resonator_segment_length", qubit_resonator_segment_length),
    ):
        if value < 0:
            raise ValueError(f"{name} must be non-negative, got {value!r}.")
    if tail_bend_angle not in (-90, 0, 90):
        raise ValueError(f"tail_bend_angle must be -90, 0, or 90, got {tail_bend_angle!r}.")
    if route_to_qubit_resonator_segment and qubit_resonator_segment_reference_point is None:
        raise ValueError(
            "route_to_qubit_resonator_segment=True requires "
            "qubit_resonator_segment_reference_point."
        )
    if qubit_resonator_segment_reference_point is not None and qubit_resonator_segment_length <= 0:
        raise ValueError(
            "qubit_resonator_segment_length must be positive when "
            "qubit_resonator_segment_reference_point is provided."
        )
    if bend_npoints is not None and bend_npoints <= 0:
        raise ValueError(f"bend_npoints must be positive or None, got {bend_npoints!r}.")

    hanger_radius = cpw_radius if hanger_radius is None else hanger_radius
    meander_radius = cpw_radius if meander_radius is None else meander_radius
    tail_radius = meander_radius if tail_radius is None else tail_radius

    # Parts whose lengths the parameters fix: the hanger, the tail and the qubit
    # segment. The meander takes the length they leave.
    hanger = resonator_hanger(
        coupling_length=coupling_length,
        straight_length=hanger_straight_length,
        cpw_xs=cpw_xs,
        cpw_radius=hanger_radius,
        bend_npoints=bend_npoints,
        bend_segment2_angle=hanger_bend_segment2_angle,
        draw_layer=draw_layer,
        etch_layer=etch_layer,
        ground_mask_layer=ground_mask_layer,
        curve_sampling=curve_sampling,
    )

    tail_xs = gf.get_cross_section(
        cpw_xs,
        draw_layer=draw_layer,
        etch_layer=etch_layer,
        ground_mask_layer=ground_mask_layer,
        radius=tail_radius,
    )
    tail_bend = None
    if tail_bend_angle:
        tail_bend_kwargs = {
            "radius": tail_radius,
            "angle": tail_bend_angle,
            "cross_section": tail_xs,
        }
        if bend_npoints is not None:
            tail_bend_kwargs["npoints"] = bend_npoints
        tail_bend_kwargs |= curves.sampling_settings(tail_bend_spec, curve_sampling)
        tail_bend = gf.get_component(tail_bend_spec, **tail_bend_kwargs)
    tail_parts = []
    if tail_straight_length > 0:
        tail_parts.append(
            gf.components.straight(length=tail_straight_length, cross_section=tail_xs)
        )
    if tail_bend is not None:
        tail_parts.append(tail_bend)
    if tail_after_bend_length > 0:
        tail_parts.append(
            gf.components.straight(length=tail_after_bend_length, cross_section=tail_xs)
        )

    qubit_segment = None
    if qubit_resonator_segment_reference_point is not None:
        qubit_segment = _qubit_resonator_segment(
            length=qubit_resonator_segment_length,
            gap=qubit_resonator_segment_gap,
            cpw_xs=cpw_xs,
            draw_layer=draw_layer,
            etch_layer=etch_layer,
            ground_mask_layer=ground_mask_layer,
            curve_sampling=curve_sampling,
        )

    hanger_length = curves.design_length(hanger)
    tail_length = (
        tail_straight_length
        + tail_after_bend_length
        + (curves.design_length(tail_bend) if tail_bend is not None else 0.0)
    )
    fixed_length = hanger_length + tail_length
    if qubit_segment is not None:
        fixed_length += qubit_resonator_segment_length

    meander_with_length = partial(
        resonator_meander,
        meanders=meanders,
        straight_length_weights=meander_straight_length_weights,
        bend_spec=meander_bend_spec,
        cpw_xs=cpw_xs,
        cpw_radius=meander_radius,
        bend_npoints=bend_npoints,
        start_with_bend=meander_start_with_bend,
        end_with_bend=meander_end_with_bend,
        open_start=False,
        open_end=False,
        draw_layer=draw_layer,
        etch_layer=etch_layer,
        ground_mask_layer=ground_mask_layer,
        curve_sampling=curve_sampling,
    )
    route_to_segment = partial(
        gf.routing.route_bundle,
        cross_section=tail_xs,
        radius=tail_radius,
        # The PDK has no straight cell since #103; route_bundle's default names one.
        straight=gf.components.straight,
        allow_width_mismatch=True,
        allow_layer_mismatch=True,
        raise_on_error=True,
    )

    # Meander length: what the fixed parts and the route to the qubit segment
    # leave of `length`. Each pass builds the path in a trial component to
    # measure the route for the meander length the last pass left.
    qubit_route_length = 0.0
    if route_to_qubit_resonator_segment:
        for _ in range(_ROUTE_LENGTH_PASSES):
            candidate_meander_length = length - fixed_length - qubit_route_length
            if candidate_meander_length <= 0:
                raise ValueError(
                    "Resonator length is too short for the requested hanger, tail, "
                    "qubit segment, and route. "
                    f"length={length!r}, fixed_length={fixed_length!r}, "
                    f"route_length={qubit_route_length!r}."
                )

            trial = gf.Component()
            trial_end = _add_body(
                trial, hanger, (meander_with_length(length=candidate_meander_length), *tail_parts)
            )
            trial_segment = _add_qubit_segment(
                trial, qubit_segment, qubit_resonator_segment_reference_point
            )
            route = route_to_segment(
                component=trial,
                ports1=[trial_end],
                ports2=[trial_segment.ports["o_resonator_segment"]],
            )[0]
            measured_route_length = route.length * gf.kcl.dbu

            converged = (
                abs(measured_route_length - qubit_route_length) <= _ROUTE_LENGTH_TOLERANCE_UM
            )
            qubit_route_length = measured_route_length
            if converged:
                break

    meander_length = length - fixed_length - qubit_route_length
    if meander_length <= 0:
        raise ValueError(
            "Resonator length is too short for the requested fixed sections. "
            f"length={length!r}, fixed_length={fixed_length!r}, "
            f"route_length={qubit_route_length!r}."
        )

    c = gf.Component()

    # Hanger, meander and tail, from the hanger's coupling center at the origin
    end_port = _add_body(c, hanger, (meander_with_length(length=meander_length), *tail_parts))

    # Hanger ports. The hanger sits at its own origin, so its ports are the resonator's.
    add_mesh_port(
        c,
        name="o_mesh_resonator",
        center=hanger.ports["o_hanger_center"].center,
        width=float(tail_xs.width),
        orientation=hanger.ports["o_hanger_center"].orientation,
        layer=draw_layer,
    )
    c.add_port("o1", port=hanger.ports["o_hanger_start"])
    for name in (
        "o_hanger_center",
        "o_hanger_end",
        "o_hanger_readout_coupling_start",
        "o_hanger_readout_coupling_end",
    ):
        c.add_port(name, port=hanger.ports[name])

    # Qubit segment, then the far end: the route into the segment (which the route
    # setting requires, as checked above), an open end or the bare CPW end.
    if qubit_segment is not None:
        segment = _add_qubit_segment(c, qubit_segment, qubit_resonator_segment_reference_point)
        segment_port = segment.ports["o_resonator_segment"]
        c.add_port("o_qubit_resonator_segment", port=segment_port)
    if route_to_qubit_resonator_segment:
        route = route_to_segment(component=c, ports1=[end_port], ports2=[segment_port])[0]
        qubit_route_length = route.length * gf.kcl.dbu
        c.add_port("o2", port=segment_port)
    elif open_end:
        c.add_port("o2", port=add_cpw_open_end(c, end_port, tail_xs), port_type="placement")
    else:
        c.add_port("o2", port=end_port)

    c.info["length"] = length
    c.info["hanger_length"] = hanger_length
    c.info["meander_length"] = meander_length
    c.info["tail_length"] = tail_length
    c.info["qubit_route_length"] = qubit_route_length
    c.info["qubit_resonator_segment_length"] = qubit_resonator_segment_length

    # TODO(human): why the resonator is flattened; it drops the hanger, meander and
    # tail cells from the hierarchy.
    c.flatten()

    curves.record_sampling(c, curve_sampling)
    return c


def _add_body(
    component: gf.Component,
    hanger: gf.Component,
    following: Sequence[gf.Component],
) -> gf.Port:
    """Place the hanger at its own origin and each following part on the end of the one before.

    The hanger continues at its ``o_hanger_end`` port; every following part
    runs from its ``o1`` to its ``o2``. Returns the last part's end.
    """

    end_port = (component << hanger).ports["o_hanger_end"]
    for part in following:
        ref = component << part
        ref.connect("o1", end_port)
        end_port = ref.ports["o2"]
    return end_port


def _add_qubit_segment(
    component: gf.Component,
    qubit_segment: gf.Component,
    reference_point: tuple[float, float],
) -> gf.ComponentReference:
    """Place the qubit segment with its port on the parent's anchor point."""

    segment = component << qubit_segment
    segment.move(origin=segment.ports["o_resonator_segment"].center, destination=reference_point)
    return segment


@gf.cell
def _qubit_resonator_segment(
    length: float,
    gap: float = 10.0,
    cpw_xs: CrossSectionSpec = "cpw_6_10_6",
    draw_layer: Layer = LAYER.D0_TOP_M1_DRAW,
    etch_layer: Layer = LAYER.D0_TOP_M1_ETCH,
    ground_mask_layer: Layer = LAYER.D0_TOP_GROUND_MASK,
    curve_sampling: curves.CurveSampling = curves.FABRICATION,
) -> gf.Component:
    """Rounded-end metal segment used to insert the resonator into a qubit pocket.

    The DRAW segment owns a rounded dead-end metal finger. The GROUND_MASK is
    sized from that finger and ETCH is derived locally so the segment can be
    placed independently of the parent resonator body.
    """

    xs = gf.get_cross_section(
        cpw_xs,
        draw_layer=draw_layer,
        etch_layer=etch_layer,
        ground_mask_layer=ground_mask_layer,
    )
    cpw_width = float(xs.width)
    radius = cpw_width / 2
    if length <= radius:
        raise ValueError(
            "qubit_resonator_segment_length must be larger than half the CPW width "
            f"({radius}), got {length!r}."
        )

    c = gf.Component()
    temp = gf.Component()

    rectangle_segment = temp << gf.components.rectangle(
        size=(cpw_width, length - radius),
        layer=draw_layer,
    )
    rectangle_segment.move((-cpw_width / 2, -(length - radius)))

    semicircle_segment = temp << curves.circle(
        radius=radius,
        layer=draw_layer,
        sampling=curve_sampling,
    )
    semicircle_segment.move((0, -length + radius))

    _ = c << gf.boolean(
        A=rectangle_segment,
        B=semicircle_segment,
        operation="or",
        layer=draw_layer,
    )

    segment_region = c.get_region(layer=draw_layer)
    c.add_polygon(
        segment_region.size(d=gf.kcl.to_dbu(gap)),
        layer=ground_mask_layer,
    )

    c = add_etch_for_component(
        component=c,
        draw_layer=draw_layer,
        mask_layer=ground_mask_layer,
        etch_layer=etch_layer,
    )
    c.add_port(
        name="o_resonator_segment",
        center=(0, 0),
        width=cpw_width,
        orientation=90,
        layer=draw_layer,
    )
    c.info["length"] = length

    curves.record_sampling(c, curve_sampling)
    return c


if __name__ == "__main__":
    # Imported here so importing a cell module does not load the preview. The cell
    # declares no component_semantics, so there is nothing to check (H5).
    from orcapen_sc_pdk.pdk import activate
    from orcapen_sc_pdk.preview import show

    activate()
    component = resonator()
    show(component)
