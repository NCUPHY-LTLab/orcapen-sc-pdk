"""Project-scoped GF primitive adapters used by private layout routing."""

from __future__ import annotations

import gdsfactory as gf
from gdsfactory.typings import CrossSectionSpec, LayerSpec, PortNames, PortTypes

import orcapen_sc_pdk.curve_sampling as curves
from orcapen_sc_pdk.cells.layout.taper import taper
from orcapen_sc_pdk.helpers.layout import check_finite_positive, require_on_grid
from orcapen_sc_pdk.helpers.layout.geometry import polar_point
from orcapen_sc_pdk.ports import add_mesh_port
from orcapen_sc_pdk.tech import LAYER, coplanar_waveguide


@gf.cell(tags=["layout", "primitive", "bend_circular", "circular_arc"])
def bend_circular(
    radius: float | None = None,
    angle: float = 90.0,
    npoints: int | None = None,
    angular_step: float | None = None,
    layer: LayerSpec | None = None,
    width: float | None = None,
    cross_section: CrossSectionSpec = "cpw_6_7_6",
    allow_min_radius_violation: bool = False,
    curve_sampling: curves.CurveSampling = curves.FABRICATION,
) -> gf.Component:
    """Return a circular-arc bend of a CPW cross-section, starting at the origin facing -X.

    Args:
        radius: Centreline radius in um, on the 1 nm grid. `None` takes the cross-section's radius.
            A radius too tight for the cross-section, whose inner edge would fold
            or draw chords under 2√2 nm, raises `ValueError` (`curve_sampling.bend`).
        angle: Turn in degrees; positive turns left (counter-clockwise).
        npoints: Points along the arc. `None` takes the count from `curve_sampling`.
        angular_step: Degrees between points; mutually exclusive with `npoints`.
        layer: Layer of the main section; `None` keeps the cross-section's.
        width: Width in um of the main section, on the 1 nm grid; `None` keeps the
            cross-section's.
        cross_section: Cross-section name or object; the default is the 6/7/6 um CPW.
        allow_min_radius_violation: Accept a radius below the cross-section's
            minimum instead of raising.
        curve_sampling: Fabrication or simulation sampling of the arc
            (`orcapen_sc_pdk.curve_sampling`).
    """

    # Input checks
    for name, value in (("radius", radius), ("width", width)):
        if value is not None:
            require_on_grid(name, value)

    c = curves.bend_circular(
        sampling=curve_sampling,
        radius=radius,
        angle=angle,
        npoints=npoints,
        angular_step=angular_step,
        layer=layer,
        width=width,
        cross_section=cross_section,
        allow_min_radius_violation=allow_min_radius_violation,
    )
    curves.record_sampling(c, curve_sampling)
    return c


@gf.cell(tags=["layout", "primitive", "bend_euler"])
def bend_euler(
    radius: float | None = None,
    angle: float = 90.0,
    p: float = 0.5,
    with_arc_floorplan: bool = True,
    npoints: int | None = None,
    angular_step: float | None = None,
    layer: LayerSpec | None = None,
    width: float | None = None,
    cross_section: CrossSectionSpec = "cpw_6_7_6",
    allow_min_radius_violation: bool = False,
    curve_sampling: curves.CurveSampling = curves.FABRICATION,
) -> gf.Component:
    """Return an Euler bend of a CPW cross-section, starting at the origin facing -X.

    The curvature changes gradually, so the bend has no curvature jump where it
    meets a straight.

    Args:
        radius: In um, on the 1 nm grid; `None` takes the cross-section's radius. With
            `with_arc_floorplan` the bend's footprint matches a circular arc of
            this radius; without it, this is the minimum radius of curvature.
            A radius too tight for the cross-section, whose inner edge would fold
            or draw chords under 2√2 nm, raises `ValueError` (`curve_sampling.bend`).
        angle: Turn in degrees; GDSFactory supports 90 and 180, positive turns left.
        p: Proportion from 0 to 1 of the curve that is an Euler curve; the rest is
            circular, so 0 is a circular arc.
        with_arc_floorplan: Adjust the bend's size to match an arc bend of `radius`.
        npoints: Points per 360 degrees. `None` takes the count from `curve_sampling`.
        angular_step: Degrees between points, an alternative to `npoints`.
        layer: Layer of the main section; `None` keeps the cross-section's.
        width: Width in um of the main section, on the 1 nm grid; `None` keeps the
            cross-section's.
        cross_section: Cross-section name or object; the default is the 6/7/6 um CPW.
        allow_min_radius_violation: Accept a radius below the cross-section's
            minimum instead of raising.
        curve_sampling: Fabrication or simulation sampling of the curve
            (`orcapen_sc_pdk.curve_sampling`).
    """

    # Input checks
    for name, value in (("radius", radius), ("width", width)):
        if value is not None:
            require_on_grid(name, value)

    c = curves.bend_euler(
        sampling=curve_sampling,
        radius=radius,
        angle=angle,
        p=p,
        with_arc_floorplan=with_arc_floorplan,
        npoints=npoints,
        angular_step=angular_step,
        layer=layer,
        width=width,
        cross_section=cross_section,
        allow_min_radius_violation=allow_min_radius_violation,
    )
    curves.record_sampling(c, curve_sampling)
    return c


@gf.cell(tags=["layout", "primitive", "cpw", "taper"])
def cpw_handoff(
    length: float = 200.0,
    taper_length: float = 50.0,
    native_width: float = 10.0,
    native_gap: float = 6.0,
    route_width: float = 7.0,
    route_gap: float = 6.0,
    radius: float | None = 100.0,
    draw_layer: LayerSpec = LAYER.D0_TOP_M1_DRAW,
    etch_layer: LayerSpec = LAYER.D0_TOP_M1_ETCH,
    ground_mask_layer: LayerSpec = LAYER.D0_TOP_GROUND_MASK,
    curve_sampling: curves.CurveSampling = curves.FABRICATION,
) -> gf.Component:
    """Join a CPW of native dimensions to one of route dimensions along X.

    A straight of the native cross-section is followed by a taper to the route
    dimensions. The taper counts once in `length`. `o1` is at the origin facing
    -X with the native width; `o2` is at `(length, 0)` facing +X with the route
    width; both ports are on `draw_layer`. The defaults are neutral public
    previews, not a consumer's design targets.

    Args:
        length: Total length in um along X; finite, at least 2 nm and on the 1 nm grid.
        taper_length: Length in um of the taper inside `length`, 0 or from 2 nm to
            `length`, on the 1 nm grid. At 0 there is no transition; at `length` there
            is no straight.
        native_width: Centre-trace width in um at `o1`; on the 1 nm grid.
        native_gap: Gap in um between the trace and the ground at `o1`; on the 1 nm
            grid.
        route_width: Centre-trace width in um at `o2`; equals `native_width`
            when `taper_length` is 0.
        route_gap: Gap in um at `o2`; equals `native_gap` when `taper_length` is 0.
        radius: Bend radius in um recorded in the cross-section and `c.info`
            for routes that continue from this cell; this cell draws no bend.
        draw_layer: Layer of the centre trace.
        etch_layer: Layer of the gaps.
        ground_mask_layer: Layer of the ground-plane opening.
        curve_sampling: Recorded with the component; the straight and the taper
            have no curve.
    """
    for name, value in (("length", length), ("route_width", route_width), ("route_gap", route_gap)):
        check_finite_positive(name, value, drawn=True)
        require_on_grid(name, value)
    for name, value in (("native_width", native_width), ("native_gap", native_gap)):
        require_on_grid(name, value)
    if not 0 <= taper_length <= length:
        raise ValueError("taper_length must fit inside length")
    require_on_grid("taper_length", taper_length)
    if taper_length:
        check_finite_positive("taper_length", taper_length, drawn=True)
    if taper_length == 0 and (native_width != route_width or native_gap != route_gap):
        raise ValueError("a zero taper cannot change CPW trace width or gap")

    c = gf.Component()
    straight_length = length - taper_length
    native_xs = coplanar_waveguide(
        width=native_width,
        gap=native_gap,
        radius=radius,
        draw_layer=draw_layer,
        etch_layer=etch_layer,
        ground_mask_layer=ground_mask_layer,
    )

    # Native straight, then the taper; each piece is joined to the one before.
    if straight_length > 0:
        lead = c << gf.components.straight(length=straight_length, cross_section=native_xs)
        entry, exit_port = lead.ports["o1"], lead.ports["o2"]
    if taper_length > 0:
        transition = c << taper(
            width1=native_width,
            width2=route_width,
            gap1=native_gap,
            gap2=route_gap,
            length=taper_length,
            draw_layer=draw_layer,
            etch_layer=etch_layer,
            ground_mask_layer=ground_mask_layer,
            curve_sampling=curve_sampling,
        )
        if straight_length > 0:
            transition.connect("o_taper_in", exit_port)
        else:
            entry = transition.ports["o_taper_in"]
        exit_port = transition.ports["o_taper_out"]

    c.add_port("o1", port=entry)
    c.add_port("o2", port=exit_port)

    c.info["length"] = length
    c.info["taper_length"] = taper_length
    c.info["radius"] = radius
    curves.record_sampling(c, curve_sampling)
    return c


@gf.cell(tags=["layout", "primitive", "metal", "rounded_end"])
def rounded_end_metal_segment(
    length: float = 100.0,
    width: float = 10.0,
    ground_mask_margin: float = 6.0,
    n_cap_points: int | None = None,
    draw_layer: LayerSpec = LAYER.D0_TOP_M1_DRAW,
    etch_layer: LayerSpec = LAYER.D0_TOP_M1_ETCH,
    ground_mask_layer: LayerSpec = LAYER.D0_TOP_GROUND_MASK,
    curve_sampling: curves.CurveSampling = curves.FABRICATION,
) -> gf.Component:
    """Return a metal strip with a flat face at X=0 and a half-disk cap ending at X=length.

    A DRAW outline carries the strip. The MASK opening is that outline grown by
    `ground_mask_margin` (polygon offset in um, not an analytic circle), and ETCH
    is MASK minus DRAW, a clearance ring of that width around the strip. `o1` is
    the flat face's centre facing -X; `o_mesh` marks the cap centre
    `(length - width/2, 0)` facing +X, not a route, load or mesh-size policy. At
    `length = width/2` the cap is a half disk whose marker lies on the flat face,
    at `o1`'s centre but with another orientation and type.

    Args:
        length: Distance in um from the flat face to the cap tip; the cap counts
            once. At least `width / 2` and on the 1 nm grid.
        width: Strip width in um, twice the cap radius; finite, at least 2 nm and on the 1 nm grid.
        ground_mask_margin: Distance in um the MASK opening extends beyond the
            DRAW outline; 0 or at least 2 nm, on the 1 nm grid.
        n_cap_points: Points per quarter of the cap including its endpoints and
            apex, at least 2. `None` takes the count from `curve_sampling`; the
            MASK then also takes its own count from its larger radius at the
            fabrication "diameter" sampling.
        draw_layer: Layer of the strip.
        etch_layer: Layer of the clearance ring.
        ground_mask_layer: Layer of the ground-plane opening.
        curve_sampling: Sampling of the cap when `n_cap_points` is `None`.
    """
    check_finite_positive("width", width, drawn=True)
    check_finite_positive("length", length, drawn=True)
    for name, value in (("width", width), ("length", length)):
        require_on_grid(name, value)
    if length < width / 2:
        raise ValueError("length must contain the half-width cap")
    if ground_mask_margin < 0:
        raise ValueError("ground_mask_margin must be nonnegative for expansion")
    require_on_grid("ground_mask_margin", ground_mask_margin)
    if ground_mask_margin:
        check_finite_positive("ground_mask_margin", ground_mask_margin, drawn=True)
    radius = width / 2
    center_x = length - radius

    # Cap samples: the MASK opening has its own radius, so at "diameter" sampling
    # it does not inherit the metal's count.
    automatic_cap = n_cap_points is None
    if automatic_cap:
        n_cap_points = curves.arc_points(radius, 90, curve_sampling)
    if n_cap_points < 2:
        raise ValueError("each cap quarter needs its two endpoints")
    mask_cap_points = n_cap_points
    if automatic_cap and curves.resolve_sampling(curve_sampling)[0] == "diameter":
        mask_cap_points = curves.arc_points(radius + ground_mask_margin, 90, curve_sampling)

    # One outline per sample count: the flat face, then the cap from -90 to +90 degrees.
    draw_points, mask_points = [
        [
            (0.0, -radius),
            *[
                polar_point(radius, -90 + 90 * k / (count - 1), (center_x, 0.0))
                for k in range(2 * count - 1)
            ],
            (0.0, radius),
        ]
        for count in (n_cap_points, mask_cap_points)
    ]

    c = gf.Component()
    draw = gf.Component()
    draw.add_polygon(draw_points, layer=draw_layer)
    c << draw
    mask = gf.Component()
    mask.add_polygon(mask_points, layer=ground_mask_layer)
    mask.offset(layer=ground_mask_layer, distance=ground_mask_margin)
    c << mask
    c << gf.boolean(
        A=mask,
        B=draw,
        operation="not",
        layer=etch_layer,
        layer1=ground_mask_layer,
        layer2=draw_layer,
    )
    c.add_port("o1", center=(0.0, 0.0), width=width, orientation=180.0, layer=draw_layer)
    add_mesh_port(
        c, name="o_mesh", center=(center_x, 0.0), width=width, orientation=0.0, layer=draw_layer
    )
    curves.record_sampling(c, curve_sampling)
    return c


@gf.cell(tags=["layout", "primitive", "rounded_rectangle"])
def rounded_rectangle(
    width: float = 100.0,
    height: float = 50.0,
    corner_radius: float = 7.0,
    n_corner_points: int | None = None,
    ground_mask_margin: float = 6.0,
    draw_layer: LayerSpec = LAYER.D0_TOP_M1_DRAW,
    ground_mask_layer: LayerSpec | None = None,
    port_type: str | None = "electrical",
    curve_sampling: curves.CurveSampling = curves.FABRICATION,
) -> gf.Component:
    """Return a centred rounded rectangle on DRAW with an optional wider MASK.

    The MASK, when `ground_mask_layer` is given, is a second rounded rectangle
    grown by `ground_mask_margin` on every side, its corner radius grown by the
    same. The ports are GDSFactory's edge ports; each spans the straight part of
    its edge, shorter than the full edge by the two corner radii. Oversize corner
    radii raise instead of being clamped as GDSFactory would.

    Args:
        width: Size in um along X; finite, at least 2 nm and on the 1 nm grid.
        height: Size in um along Y; finite, at least 2 nm and on the 1 nm grid.
        corner_radius: Radius in um of the four corners, 0 (square) or from 2 nm
            to half the smaller of `width` and `height`, on the 1 nm grid.
        n_corner_points: Points per corner including its two endpoints, at least
            2. `None` takes the count from `curve_sampling`.
        ground_mask_margin: Distance in um the MASK extends beyond the DRAW
            outline; 0 or at least 2 nm, on the 1 nm grid, used only with
            `ground_mask_layer`.
        draw_layer: Layer of the rectangle.
        ground_mask_layer: Layer of the ground-plane opening; `None` draws no MASK.
        port_type: Port type of the edge ports, or `None` for ports without a type.
        curve_sampling: Sampling of the corners when `n_corner_points` is `None`;
            at "diameter" sampling the DRAW and MASK corners each count from
            their own radius.
    """
    check_finite_positive("width", width, drawn=True)
    check_finite_positive("height", height, drawn=True)
    for name, value in (("width", width), ("height", height)):
        require_on_grid(name, value)
    if not 0 <= corner_radius <= min(width, height) / 2:
        raise ValueError("corner_radius must be from 0 to half the smaller side")
    require_on_grid("corner_radius", corner_radius)
    if corner_radius:
        check_finite_positive("corner_radius", corner_radius, drawn=True)
    if ground_mask_layer is not None and ground_mask_margin < 0:
        raise ValueError("ground_mask_margin must be nonnegative for expansion")
    if ground_mask_layer is not None:
        require_on_grid("ground_mask_margin", ground_mask_margin)
    if ground_mask_layer is not None and ground_mask_margin:
        check_finite_positive("ground_mask_margin", ground_mask_margin, drawn=True)

    # Corner samples. Without a MASK the two radii are equal; a zero radius is a
    # sharp corner that keeps just its two endpoints.
    mask_corner_points = n_corner_points
    if n_corner_points is None:
        mask_margin = ground_mask_margin if ground_mask_layer is not None else 0
        draw_count, mask_count = [
            curves.arc_points(radius, 90, curve_sampling) if radius > 0 else 2
            for radius in (corner_radius, corner_radius + mask_margin)
        ]
        diameter_sampling = curves.resolve_sampling(curve_sampling)[0] == "diameter"
        n_corner_points = draw_count if diameter_sampling else mask_count
        if not diameter_sampling and corner_radius > 0:
            # At a fixed count the metal takes the mask's full-circle count, so the
            # two outlines step alike; its own radius still sets the chord floor.
            mask_circle = curves.circle_segments(corner_radius + mask_margin, curve_sampling)
            n_corner_points = curves.arc_points(corner_radius, 90, (mask_circle, None))
        mask_corner_points = mask_count
    if n_corner_points < 2:
        raise ValueError("each rounded corner needs its two endpoints")

    c = gf.Component()
    draw = c << gf.components.rounded_rectangle(
        width=width,
        height=height,
        corner_radius_x=corner_radius,
        corner_radius_y=corner_radius,
        n_corner_points=n_corner_points,
        layer=draw_layer,
        port_type=port_type,
    )
    c.add_ports(draw.ports)
    if ground_mask_layer is not None:
        c << gf.components.rounded_rectangle(
            width=width + 2 * ground_mask_margin,
            height=height + 2 * ground_mask_margin,
            corner_radius_x=corner_radius + ground_mask_margin,
            corner_radius_y=corner_radius + ground_mask_margin,
            n_corner_points=mask_corner_points,
            layer=ground_mask_layer,
        )
    curves.record_sampling(c, curve_sampling)
    return c


@gf.cell(tags=["layout", "primitive", "wire_corner"])
def wire_corner(
    cross_section: CrossSectionSpec = "cpw_6_7_6",
    port_names: PortNames = ("e1", "e2"),
    port_types: PortTypes = ("electrical", "electrical"),
    width: float | None = None,
    radius: float | None = None,
    curve_sampling: curves.CurveSampling = curves.FABRICATION,
) -> gf.Component:
    """Return GDSFactory's sharp 45-degree wire corner, a copy of the native component.

    The corner is not rounded: GDSFactory 9.48 accepts `radius` and ignores it, so
    it is kept here only to forward the native signature.

    Args:
        cross_section: Cross-section name or object; the default is the 6/7/6 um CPW.
        port_names: Names of the two ports.
        port_types: Types of the two ports.
        width: Wire width in um, on the 1 nm grid; `None` takes the cross-section's width.
        radius: Ignored by GDSFactory; no effect on the geometry.
        curve_sampling: Recorded with the component; the corner has no curve.
    """
    if width is not None:
        require_on_grid("width", width)
    c = gf.components.wire_corner(
        cross_section=cross_section,
        port_names=port_names,
        port_types=port_types,
        width=width,
        radius=radius,
    ).copy()
    curves.record_sampling(c, curve_sampling)
    return c


__all__ = [
    "bend_circular",
    "bend_euler",
    "cpw_handoff",
    "rounded_end_metal_segment",
    "rounded_rectangle",
    "wire_corner",
]


if __name__ == "__main__":
    from orcapen_sc_pdk.pdk import activate
    from orcapen_sc_pdk.preview import show

    activate()
    component = cpw_handoff()
    show(component)
