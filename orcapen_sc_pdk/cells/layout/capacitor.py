"""The interdigital capacitor (IDC): two interleaved combs between CPW terminals."""

from __future__ import annotations

from collections.abc import Iterable
from itertools import chain
from math import atan2, ceil, degrees, hypot, isfinite, radians, tan

import gdsfactory as gf
from gdsfactory.typings import CrossSectionSpec, Layer

import orcapen_sc_pdk.curve_sampling as curves
from orcapen_sc_pdk.helpers.layout import (
    add_etch_for_component,
    check_finite_positive,
    require_on_grid,
)
from orcapen_sc_pdk.helpers.layout.geometry import polar_point
from orcapen_sc_pdk.tech import LAYER

# The sharpest corner SCGSim's Simulation DRC accepts, in degrees: class B of its
# meshing stage, `FineStructureLimits.wedge_angle_deg` in scgsim/meshing/fine_structure.py.
_MIN_WEDGE_ANGLE_DEG = 1.0


@gf.cell(tags=["layout", "capacitor", "interdigital"])
def interdigital_capacitor(
    fingers: int = 20,
    finger_length: float = 100.0,
    finger_gap: float = 3.3,
    finger_width: float = 3.3,
    taper_length: float = 150.0,
    terminal_extension_length_um: float = 100.0,
    capacitor_ground_gap: float = 85.0,
    cpw_xs: CrossSectionSpec = "coplanar_waveguide",
    half: bool = False,
    draw_layer: Layer = LAYER.D0_TOP_M1_DRAW,
    etch_layer: Layer = LAYER.D0_TOP_M1_ETCH,
    ground_mask_layer: Layer = LAYER.D0_TOP_GROUND_MASK,
    corner_radius_um: float = 0.0,
    curve_sampling: curves.CurveSampling = curves.FABRICATION,
) -> gf.Component:
    """Return an IDC with symmetric CPW terminal extensions and derived etch.

    Two combs face each other along x on the axis y = 0. Counted from the top,
    the even fingers belong to the input comb on the left and the odd ones to
    the output comb on the right. A linear taper joins each comb to a straight
    CPW terminal extension of the CPW centre width. The ground mask clears
    ``capacitor_ground_gap`` above and below the combs and the CPW gap along
    the terminals; the etch is the ground mask minus the metal.

    ``half=True`` draws the input comb only and moves the output taper up to
    its finger tips, so the two terminals are one conductor and each gap
    between two input fingers is a closed hole in the metal.

    The ports ``o_capacitor_in`` (facing 180°) and ``o_capacitor_out`` (facing
    0°) sit on the outer CPW cut planes at y = 0, as wide as the CPW centre. A
    standalone IDC leaves them open; an assembly connects CPW routes there.

    Supported range: every length is finite, at least 2 grid steps (2 nm, the
    smallest drawn size) and a whole number of grid steps, and
    ``corner_radius_um`` is 0 or such a length. The comb height ``fingers *
    finger_width + (fingers - 1) * finger_gap`` is an even number of grid
    steps, so the combs centre on the port axis. A positive radius fits each
    edge of the merged outlines with both of its corners rounded; on a finger
    tip that means a radius below ``finger_width / 2``. With sharp corners, a
    taper that widens to the comb is long enough that it meets the comb at no
    corner sharper than 1°, the sharpest SCGSim's Simulation DRC accepts: at
    least 1.036 µm with the default comb and CPW; a positive radius rounds that
    corner instead. Anything else raises ``ValueError``; a radius is
    refused, never reduced. The fillet arcs keep chords of at least 2√2 grid
    steps, so a small radius is drawn with fewer points (``curve_sampling``).

    Parameters
    ----------
    fingers
        Number of fingers of both combs together, at least 1.
    finger_length
        Length of each finger along x, in µm.
    finger_gap
        Gap between neighbouring fingers, and between a finger tip and the
        opposite comb, in µm.
    finger_width
        Width of each finger, in µm.
    taper_length
        Length of each taper along x, in µm.
    terminal_extension_length_um
        Length of each straight CPW terminal extension, in µm.
    capacitor_ground_gap
        Clearance from the outermost fingers to the ground mask, in µm.
    cpw_xs
        CPW cross-section of the terminals. Its ``cpw_draw`` section sets the
        centre width and its ``cpw_etch_pos`` section the gap.
    half
        Draw the input comb only, as described above.
    draw_layer, etch_layer, ground_mask_layer
        Layers of the metal, the derived etch and the ground mask.
    corner_radius_um
        Fillet radius of the merged metal and ground-mask outlines, in µm;
        0 keeps every corner sharp. The corners on the two outer CPW cut
        planes stay sharp, so the ports keep their width. Clearances at a
        rounded corner can differ from the nominal straight gaps.
    curve_sampling
        Sampling of the fillet arcs: ``"fabrication"``, ``"simulation"`` or
        ``(points per circle, max sagitta in µm)``.
    """

    # Input checks
    if fingers < 1:
        raise ValueError("fingers must be at least 1.")
    for name, value in (
        ("finger_length", finger_length),
        ("finger_gap", finger_gap),
        ("finger_width", finger_width),
        ("taper_length", taper_length),
        ("terminal_extension_length_um", terminal_extension_length_um),
        ("capacitor_ground_gap", capacitor_ground_gap),
    ):
        check_finite_positive(name, value, drawn=True)
        require_on_grid(name, value)
    if not isfinite(corner_radius_um) or corner_radius_um < 0:
        raise ValueError("corner_radius_um must be finite and nonnegative.")
    require_on_grid("corner_radius_um", corner_radius_um)
    if corner_radius_um:
        check_finite_positive("corner_radius_um", corner_radius_um, drawn=True)

    height = fingers * finger_width + (fingers - 1) * finger_gap
    # The tapers are symmetric about the port axis, so each comb edge sits at
    # ±height / 2; with an odd number of steps neither edge is on the grid.
    if gf.kcl.to_dbu(height) % 2:
        raise ValueError(
            "fingers * finger_width + (fingers - 1) * finger_gap must be an even "
            f"number of grid steps ({gf.kcl.dbu} um), got {height!r} um."
        )

    xs = gf.get_cross_section(cpw_xs)
    cpw_width = xs["cpw_draw"].width
    cpw_gap = xs["cpw_etch_pos"].width
    # A taper that widens to the comb meets the comb's outer edge, where no finger
    # of its own comb runs on, at atan(taper_length / rise). Only the half comb
    # with an odd number of fingers runs a finger on at every such corner, and a
    # positive corner_radius_um replaces the corner by a fillet arc (#117).
    rise = (height - cpw_width) / 2
    if rise > 0 and not (half and fingers % 2) and not corner_radius_um:
        if degrees(atan2(taper_length, rise)) < _MIN_WEDGE_ANGLE_DEG:
            steps = ceil(rise * tan(radians(_MIN_WEDGE_ANGLE_DEG)) / gf.kcl.dbu - 1e-9)
            raise ValueError(
                f"taper_length must be at least {round(steps * gf.kcl.dbu, 9)} um for a "
                f"{height!r} um comb on a {cpw_width!r} um CPW: a shorter taper meets the comb "
                f"at a corner sharper than {_MIN_WEDGE_ANGLE_DEG}°, which SCGSim's Simulation "
                f"DRC refuses, got {taper_length!r}."
            )
    width = finger_length + finger_gap if not half else finger_length
    pitch = finger_width + finger_gap
    component = gf.Component()

    # Combs. Each comb is one polygon: its fingers join a spine of positive
    # width, so the comb is connected without its taper. The spine lies inside
    # the taper's wide end, so the merged outline does not change: over the
    # spine width the taper edge moves in by at most finger_width / 8, and the
    # spine stops finger_width / 4 inside the comb's outermost fingers.
    combs = gf.Component()
    taper_narrowing = max(height - cpw_width, finger_width / 4)
    spine_width = taper_length * finger_width / (4 * taper_narrowing)
    comb_layouts = [(0.0, 1, range(0, fingers, 2))]
    if not half:
        comb_layouts.append((width, -1, range(1, fingers, 2)))
    for root_x, direction, finger_indices in comb_layouts:
        finger_tops = [height - index * pitch for index in finger_indices]
        if not finger_tops:
            continue
        tip_x = root_x + direction * finger_length
        spine_x = root_x - direction * spine_width
        spine_top = finger_tops[0] - finger_width / 4
        spine_bottom = finger_tops[-1] - 3 * finger_width / 4
        comb_points = [
            (spine_x, spine_bottom),
            (spine_x, spine_top),
            (root_x, spine_top),
            *chain.from_iterable(
                (
                    (root_x, top),
                    (tip_x, top),
                    (tip_x, top - finger_width),
                    (root_x, top - finger_width),
                )
                for top in finger_tops
            ),
            (root_x, spine_bottom),
        ]
        combs.add_polygon(points=comb_points, layer=draw_layer)
    # An odd number of grid steps cannot be centred exactly on x = 0; the
    # combs then sit half a step left.
    dbu = gf.kcl.dbu
    comb_xmin = -((round(width / dbu) + 1) // 2) * dbu
    comb_xmax = comb_xmin + width
    (component << combs).dmove((comb_xmin, -height / 2))

    # Tapers, from the CPW centre width to the comb height
    in_taper = component << gf.components.taper(
        length=taper_length,
        width1=cpw_width,
        width2=height,
        layer=draw_layer,
    )
    in_taper.dmovex(comb_xmin - taper_length)
    out_taper = component << gf.components.taper(
        length=taper_length,
        width1=height,
        width2=cpw_width,
        layer=draw_layer,
    )
    out_taper.dmovex(comb_xmax)

    # Terminal extensions, outside the tapers
    terminal_extension = gf.path.extrude(
        gf.path.straight(terminal_extension_length_um),
        width=cpw_width,
        layer=draw_layer,
    )
    in_extension = component << terminal_extension
    in_extension.dmovex(in_taper.xmin - in_extension.xmax)
    out_extension = component << terminal_extension
    out_extension.dmovex(out_taper.xmax - out_extension.xmin)

    # Ports on the outer CPW cut planes
    component.add_port(
        name="o_capacitor_in",
        center=(component.xmin, 0),
        width=cpw_width,
        orientation=180,
        layer=draw_layer,
    )
    component.add_port(
        name="o_capacitor_out",
        center=(component.xmax, 0),
        width=cpw_width,
        orientation=0,
        layer=draw_layer,
    )

    # Ground mask: the CPW gap along the terminals, widening along the tapers
    # to capacitor_ground_gap around the combs
    mask_points = [
        (component.xmin, cpw_width / 2 + cpw_gap),
        (in_taper.xmin, cpw_width / 2 + cpw_gap),
        (comb_xmin, height / 2 + capacitor_ground_gap),
        (comb_xmax, height / 2 + capacitor_ground_gap),
        (out_taper.xmax, cpw_width / 2 + cpw_gap),
        (component.xmax, cpw_width / 2 + cpw_gap),
        (component.xmax, -cpw_width / 2 - cpw_gap),
        (out_taper.xmax, -cpw_width / 2 - cpw_gap),
        (comb_xmax, -height / 2 - capacitor_ground_gap),
        (comb_xmin, -height / 2 - capacitor_ground_gap),
        (in_taper.xmin, -cpw_width / 2 - cpw_gap),
        (component.xmin, -cpw_width / 2 - cpw_gap),
    ]
    component.add_polygon(points=mask_points, layer=ground_mask_layer)

    # Rounding, once per merged outline (R5): after the merge the joins of
    # fingers, spines, tapers and extensions are no longer corners. The merged
    # outlines are read on the grid, so a corner lies on a cut plane exactly.
    if corner_radius_um > 0:
        cut_planes = (component.xmin, component.xmax)
        rounded = gf.Component()
        for layer in (draw_layer, ground_mask_layer):
            for polygon in component.get_region(layer, merge=True).each():
                outline = polygon.to_dtype(dbu)
                hull = gf.Component()
                hull.add_polygon(
                    _rounded_contour(
                        outline.each_point_hull(), corner_radius_um, cut_planes, curve_sampling
                    ),
                    layer=layer,
                )
                if not outline.holes():
                    rounded << hull
                    continue
                holes = gf.Component()
                for index in range(outline.holes()):
                    holes.add_polygon(
                        _rounded_contour(
                            outline.each_point_hole(index),
                            corner_radius_um,
                            cut_planes,
                            curve_sampling,
                        ),
                        layer=layer,
                    )
                rounded << gf.boolean(hull, holes, operation="not", layer=layer)
        rounded.add_ports(component.ports)
        component = rounded

    # Etch: the ground mask minus the metal
    result = add_etch_for_component(
        component=component,
        draw_layer=draw_layer,
        mask_layer=ground_mask_layer,
        etch_layer=etch_layer,
    )
    result.info["cpw_gap_um"] = float(cpw_gap)
    curves.record_sampling(result, curve_sampling)
    return result


def _rounded_contour(
    points: Iterable[gf.kdb.DPoint],
    radius: float,
    cut_planes: tuple[float, float],
    curve_sampling: curves.CurveSampling,
) -> list[tuple[float, float]]:
    """Fillet each corner of one closed outline in µm, except corners on a cut plane.

    Each corner becomes a circular arc tangent to both of its edges, sampled
    with ``curve_sampling`` and including both tangent points; ``add_polygon``
    then puts the samples on the grid. A corner whose x is in ``cut_planes``
    stays sharp, so the CPW ends stay flat. When the tangent setbacks of an
    edge's two corners are longer than the edge, raise ``ValueError``: the
    radius is refused, never reduced.

    ``Region.rounded_corners`` does not replace this function: it places its
    arc samples differently, so the shape would change (0.956 µm² of XOR on
    the metal of the default IDC at a 1 µm radius), and it rounds the cut
    planes too unless the outline is extended past them and clipped back.
    """
    vertices = [(point.x, point.y) for point in points]
    corners = []
    for index, point in enumerate(vertices):
        previous, following = vertices[index - 1], vertices[(index + 1) % len(vertices)]
        incoming = (point[0] - previous[0], point[1] - previous[1])
        outgoing = (following[0] - point[0], following[1] - point[1])
        before, after = hypot(*incoming), hypot(*outgoing)
        u = (incoming[0] / before, incoming[1] / before)
        v = (outgoing[0] / after, outgoing[1] / after)
        turn = atan2(u[0] * v[1] - u[1] * v[0], u[0] * v[0] + u[1] * v[1])
        setback = 0.0 if point[0] in cut_planes else radius * tan(abs(turn) / 2)
        corners.append((point, u, turn, setback, after))
    for index, (_, _, _, setback, length) in enumerate(corners):
        if setback + corners[(index + 1) % len(corners)][3] > length:
            raise ValueError(
                f"corner_radius_um={radius!r} does not fit tangent segments "
                f"at {vertices[index]!r} -> {vertices[(index + 1) % len(vertices)]!r}."
            )
    rounded = []
    for point, u, turn, setback, _ in corners:
        if setback == 0:
            rounded.append(point)
            continue
        direction = 1 if turn > 0 else -1
        start = (point[0] - setback * u[0], point[1] - setback * u[1])
        center = (start[0] - direction * radius * u[1], start[1] + direction * radius * u[0])
        start_angle = degrees(atan2(start[1] - center[1], start[0] - center[0]))
        turn_angle = degrees(turn)
        steps = curves.arc_points(radius, turn_angle, curve_sampling) - 1
        rounded.extend(
            polar_point(radius, start_angle + turn_angle * i / steps, center)
            for i in range(steps + 1)
        )
    return rounded


if __name__ == "__main__":
    # Imported here so importing a cell module does not load the preview. The cell
    # declares no component_semantics, so there is nothing to check (H5).
    from orcapen_sc_pdk.pdk import activate
    from orcapen_sc_pdk.preview import show

    activate()
    component = interdigital_capacitor()
    show(component)
