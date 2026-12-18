"""Length-controlled CPW meander body for readout resonators."""

import gdsfactory as gf
from gdsfactory.typings import ComponentSpec, CrossSectionSpec

import orcapen_sc_pdk.curve_sampling as curves
from orcapen_sc_pdk.helpers.layout.cpw import add_cpw_open_end
from orcapen_sc_pdk.helpers.layout.input_checks import check_finite_positive, require_on_grid
from orcapen_sc_pdk.ports import add_mesh_port
from orcapen_sc_pdk.tech import (
    LAYER,
    Layer,
)


@gf.cell(tags=["layout", "resonator", "meander"])
def resonator_meander(
    length: float = 4000.0,
    meanders: int = 6,
    straight_length_weights: tuple[float, ...] | None = None,
    bend_spec: ComponentSpec = "bend_euler",
    cpw_xs: CrossSectionSpec = "cpw_6_10_6",
    cpw_radius: float = 100.0,
    bend_npoints: int | None = None,
    start_with_bend: bool = False,
    end_with_bend: bool = False,
    open_start: bool = False,
    open_end: bool = False,
    # Layers
    draw_layer: Layer = LAYER.D0_TOP_M1_DRAW,
    etch_layer: Layer = LAYER.D0_TOP_M1_ETCH,
    ground_mask_layer: Layer = LAYER.D0_TOP_GROUND_MASK,
    curve_sampling: curves.CurveSampling = curves.FABRICATION,
) -> gf.Component:
    """Create a meandering coplanar waveguide resonator.

    The meander is one CPW (coplanar waveguide) path of straights joined by
    180° bends. Bend ``i`` turns clockwise when ``i`` is even and
    counter-clockwise when it is odd, so the straights stack on one side of the
    first. Starting with a straight, ``o1`` sits at the origin facing 180°, the
    straights run along x and stack towards -y. Starting with a bend, ``o1``
    sits at the origin facing 90° and the chain is turned by 90°: the
    straights run along y and stack towards -x.

    The CPW cross-section is rebuilt with the provided DRAW / ETCH /
    GROUND_MASK layers, so the same resonator can be placed on either chip face.
    ``length`` is the intended centerline length of this meander body only; the
    parent resonator decides how much length is left after fixed hanger, tail,
    and qubit-pocket geometry.

    Parameters (lengths in µm):

    - ``length``: centerline length of the body, greater than 0. The bends take
      ``meanders`` times the bend's design length and the straights share the
      rest, which must be greater than 0.
    - ``meanders``: the number of 180° bends, 0 or more.
    - ``straight_length_weights``: one positive weight per straight, in path
      order; each straight gets its share of the straight length. ``None``
      shares it equally.
    - ``bend_spec``: the 180° bend, built with ``radius``, ``angle=180`` and the
      cross-section; a PDK bend also gets ``curve_sampling``.
    - ``cpw_xs``: the CPW cross-section; its layers are replaced by
      ``draw_layer``, ``etch_layer`` and ``ground_mask_layer``.
    - ``cpw_radius``: the bend radius, greater than 0 and on the 1 nm grid. A bend too tight for
      the cross-section, whose inner edge would fold or draw chords under
      2√2 nm, is refused (``curve_sampling.bend``).
    - ``bend_npoints``: points per bend, greater than 0; ``None`` takes the
      count from ``curve_sampling``.
    - ``start_with_bend``, ``end_with_bend``: start or end the chain with a
      bend instead of a straight. The chain keeps at least one straight, which
      takes ``length``: each needs at least one meander, and both together at
      least two.
    - ``open_start``, ``open_end``: end the CPW at ``o1`` or ``o2`` with an
      open end (``add_cpw_open_end``): the etch wraps the conductor's end.
    - ``draw_layer``, ``etch_layer``, ``ground_mask_layer``: the center
      conductor, the etched gaps and the ground mask.
    - ``curve_sampling``: how the bends are sampled.

    Ports: ``o1`` and ``o2`` at the two ends of the path. At an open end the
    port is the open end's outer edge, a placement port. Each straight has a
    mesh port ``o_mesh_meander_straight_<i>`` at its center, in path order.
    ``info`` holds ``length`` (the centerline length drawn), ``bend_length``,
    ``straight_lengths`` in path order and ``meanders``.
    """

    check_finite_positive("length", length)
    check_finite_positive("cpw_radius", cpw_radius)
    require_on_grid("cpw_radius", cpw_radius)
    if meanders < 0:
        raise ValueError(f"meanders must be non-negative, got {meanders!r}.")
    # A bend in place of the first or last straight leaves one straight fewer, and
    # without a straight nothing takes `length`.
    num_straights = meanders + 1 - start_with_bend - end_with_bend
    if num_straights < 1:
        raise ValueError(
            "start_with_bend and end_with_bend each need at least one meander, and both "
            "together at least two, so that a straight takes the length; got "
            f"meanders={meanders!r}, start_with_bend={start_with_bend!r}, "
            f"end_with_bend={end_with_bend!r}."
        )
    if bend_npoints is not None and bend_npoints <= 0:
        raise ValueError(f"bend_npoints must be positive or None, got {bend_npoints!r}.")

    c = gf.Component()
    xs = gf.get_cross_section(
        cpw_xs,
        draw_layer=draw_layer,
        etch_layer=etch_layer,
        ground_mask_layer=ground_mask_layer,
        radius=cpw_radius,
    )
    bend_kwargs = {
        "cross_section": xs,
        "radius": cpw_radius,
        "angle": 180,
    }
    if bend_npoints is not None:
        bend_kwargs["npoints"] = bend_npoints
    bend_kwargs |= curves.sampling_settings(bend_spec, curve_sampling)
    bend = gf.get_component(bend_spec, **bend_kwargs)

    # Straight lengths: what the bends leave of `length`, shared equally or by weight.
    bend_length = curves.design_length(bend)
    total_straight_length = length - meanders * bend_length
    if total_straight_length <= 0:
        raise ValueError(
            f"Resonator length {length} is too short for {meanders} meanders "
            f"with bend {bend.name!r}. Increase length, reduce meanders, or "
            "change bend_spec/cpw_radius."
        )

    if straight_length_weights is None:
        straight_lengths = [total_straight_length / num_straights] * num_straights
    else:
        if len(straight_length_weights) != num_straights:
            raise ValueError(
                "straight_length_weights must have one value per straight section. "
                f"Expected {num_straights}, got {len(straight_length_weights)}."
            )
        if any(weight <= 0 for weight in straight_length_weights):
            raise ValueError("straight_length_weights values must all be positive.")

        weight_sum = sum(straight_length_weights)
        straight_lengths = [
            total_straight_length * weight / weight_sum for weight in straight_length_weights
        ]

    # Chain, in path order: a straight before each bend and one after the last,
    # except where start_with_bend or end_with_bend puts a bend first or last.
    # Each part comes with whether it is mirrored: even bends are, so they turn
    # clockwise where the odd ones turn counter-clockwise.
    straights = iter(straight_lengths)
    chain: list[tuple[gf.Component, bool]] = []
    for index in range(meanders + 1):
        bend_first = index == 0 and start_with_bend
        bend_last = index == meanders and end_with_bend
        if not (bend_first or bend_last):
            straight = gf.components.straight(length=next(straights), cross_section=xs)
            chain.append((straight, False))
        if index < meanders:
            chain.append((bend, index % 2 == 0))

    refs: list[gf.ComponentReference] = []
    straight_refs: list[gf.ComponentReference] = []
    for part, mirrored in chain:
        ref = c << part
        if refs:
            ref.connect("o1", refs[-1].ports["o2"], mirror=mirrored)
        elif part is bend:
            # A leading bend has nothing to connect to. mirror() flips it about the
            # y axis and rotate(90) then turns it about the origin, so o1 sits at
            # the origin facing +y and the bend turns clockwise.
            ref.mirror()
            ref.rotate(90)
        if part is not bend:
            straight_refs.append(ref)
        refs.append(ref)

    # Ends: an open end wraps the etch around the conductor's end, and its outer
    # edge becomes the port. The ports of open ends are listed first.
    start_port = refs[0].ports["o1"]
    end_port = refs[-1].ports["o2"]
    if open_end:
        c.add_port("o2", port=add_cpw_open_end(c, end_port, xs), port_type="placement")
    if open_start:
        c.add_port("o1", port=add_cpw_open_end(c, start_port, xs), port_type="placement")
    if not open_end:
        c.add_port("o2", port=end_port)
    if not open_start:
        c.add_port("o1", port=start_port)

    cpw_draw_width = float(xs.width)
    for index, straight_ref in enumerate(straight_refs):
        add_mesh_port(
            c,
            name=f"o_mesh_meander_straight_{index}",
            center=straight_ref.center,
            width=cpw_draw_width,
            orientation=straight_ref.ports["o1"].orientation,
            layer=draw_layer,
        )

    c.info["length"] = meanders * bend_length + sum(straight_lengths)
    c.info["bend_length"] = bend_length
    c.info["straight_lengths"] = tuple(straight_lengths)
    c.info["meanders"] = meanders

    curves.record_sampling(c, curve_sampling)
    return c


if __name__ == "__main__":
    # Imported here so importing a cell module does not load the preview. The cell
    # declares no component_semantics, so there is nothing to check (H5).
    from orcapen_sc_pdk.pdk import activate
    from orcapen_sc_pdk.preview import show

    activate()
    component = resonator_meander()
    show(component)
