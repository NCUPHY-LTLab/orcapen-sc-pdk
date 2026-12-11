"""Public two-die flip-chip disk transmon reference cell.

Independent OrcaPen source for a single-junction disk island inside a circular
ground clearance, with optional arc couplers at a fixed radius. Prior art:

- KQCircuits ``CircularTransmonSingleIsland`` (GPL-3.0), cited as published
  prior art only; no KQCircuits code is used.
- J. Braumüller et al., Appl. Phys. Lett. 108, 032601 (2016),
  https://doi.org/10.1063/1.4940230 (circular island and clearance).
- S. Kosen et al., Quantum Sci. Technol. 7, 035018 (2022),
  https://doi.org/10.1088/2058-9565/ac734b (two dies joined by indium bumps,
  readout and drive on the control die).

The four grounded or floating claws, the tapered junction leads and the
control-die readout/drive tips combine those patterns; they are not taken from
a single paper. Defaults are a layout preset, not a measured or qualified
device.

The module owns the one cell, ``disk_flip_chip_qubit``. Its parts (the disk
with its junction and leads, the claws, the readout and drive lines, the
grounds) are drawn by the functions after it, in the order the cell places
them. None of them is a cell of its own: each takes its shape or position from
the site, such as the clearance radius or the handoff square (rule H3).
"""

from __future__ import annotations

import itertools
import math

import gdsfactory as gf

import orcapen_sc_pdk.curve_sampling as curves
from orcapen_sc_pdk.cells.layout.indium import indium_bump
from orcapen_sc_pdk.cells.layout.junction import manhattan_style_junction

# The __main__ block checks the site in the assembly that gives it its ground planes.
from orcapen_sc_pdk.helpers.assembly import author_common_flip_chip_ground_planes
from orcapen_sc_pdk.helpers.layout.component_semantics import conductor_region
from orcapen_sc_pdk.helpers.layout.geometry import polar_point
from orcapen_sc_pdk.helpers.layout.input_checks import check_finite_positive, require_on_grid
from orcapen_sc_pdk.helpers.layout.regions import merge_component_layers
from orcapen_sc_pdk.ports import add_net_ports
from orcapen_sc_pdk.tech import LAYER, Layer, coplanar_waveguide

# Q is the qubit die (D1_BOTTOM), C the control die (D0_TOP).
QDRAW, QMASK = LAYER.D1_BOTTOM_M1_DRAW, LAYER.D1_BOTTOM_GROUND_MASK
CDRAW, CMASK = LAYER.D0_TOP_M1_DRAW, LAYER.D0_TOP_GROUND_MASK
JJ_DRAW = LAYER.D1_BOTTOM_JJ_DRAW
TC_SIDES = (("N", 90.0), ("E", 0.0), ("S", 270.0), ("W", 180.0))
GROUNDED_PRESET_DISK_RADIUS_UM = 110.5
FLOATING_PRESET_DISK_RADIUS_UM = 119.83949086316494
PRESET_HANDOFF_HALF_EXTENT_UM = 412.3141121612922
_JUNCTION_CROSS_CENTER_UM = (4.0, 4.0)
_SITE_DIAGONALS = (45.0, 135.0, 225.0, 315.0)
# The shortest edge the construction checks accept, in DBU (1 nm); see
# docs/contributing/construction-checks.md.
_MIN_EDGE_DBU = 2
# The shortest wall piece SCGSim's meshing stage accepts, in DBU: 10 grid steps,
# `WALL_COLUMN_LIMIT_STEPS` in scgsim/geometry/models/grid.py (class A of its
# layout check, reference/specs/layout-check.qmd).
_MIN_WALL_DBU = 10


@gf.cell(check_instances=False, tags=["layout", "qubit", "disk", "flip_chip"])
def disk_flip_chip_qubit(
    disk_radius: float | None = None,
    include_tc: bool = True,
    tc_grounded_sides: tuple[str, ...] = ("N", "E", "S", "W"),
    tc_disk_gap: float = 60.0,
    tc_disk_gap_by_side: tuple[tuple[str, float], ...] = (),
    tc_width: float = 60.0,
    tc_span: float = 45.0,
    tc_landing_span: float | None = 45.0,
    tc_cpw_width: float = 3.0,
    tc_cpw_gap: float = 40.0,
    tc_corner_radius: float = 5.0,
    tc_outer_extension_start_radius: float | None = None,
    tc_outer_extension_width: float | None = None,
    tc_outer_extension_gap: float | None = None,
    tc_outer_extension_end_clearance: float | None = None,
    ground_clearance_diameter: float = 700.0,
    ground_outer_half_extent: float = 500.0,
    handoff_half_extent: float = PRESET_HANDOFF_HALF_EXTENT_UM,
    junction_angle: float = 315.0,
    junction_open_lead_angles: tuple[float, ...] = (),
    junction_overlap_radius: float = 237.5,
    junction_lead_span: float = 20.0,
    junction_lead_width: float = 2.0,
    junction_ground_lead_end_radius: float = 360.0,
    junction_width: float = 0.09,
    junction_length: float = 5.0,
    include_junction: bool = True,
    ro_angle: float = 135.0,
    ro_tip_radius: float = 0.0,
    ro_cpw_width: float = 7.0,
    ro_cpw_gap: float = 6.0,
    xy_angle: float = 225.0,
    xy_tip_radius: float = 412.0,
    xy_cpw_width: float = 4.0,
    xy_cpw_gap: float = 6.0,
    bump_center_radius: float = 400.0,
    bump_lattice_count: int = 32,
    bump_skip_period: int = 4,
    indium_bump_size: float = 20.0,
    under_bump_size: float = 40.0,
    include_ground: bool = True,
    corner_rounding_points: int | None = None,
    curve_sampling: curves.CurveSampling = curves.FABRICATION,
) -> gf.Component:
    """Return a two-die flip-chip disk transmon site centred at the origin.

    Qubit die (``D1_BOTTOM``): a disk island inside a circular ground
    clearance, one Manhattan junction from the disk to ground with tapered
    leads, and optionally four arc claws at N, E, S and W. Each claw tapers to
    a CPW (coplanar waveguide) that ends at its ``tc_<side>`` port on the
    handoff square. A grounded claw ends in a radial tail into the ground; a
    floating claw is an isolated conductor.

    Control die (``D0_TOP``): a circular clearance of the same diameter, a
    readout CPW (RO) and a drive CPW (XY), each with a round tip on its side
    of the qubit and its port on the handoff square. Indium bumps on a ring
    join the two dies' grounds.

    Each die's ground is its own instance beside its mask, so a parent can
    draw one common ground over several sites: ``include_ground=False``
    leaves out ``QGround`` and ``CGround`` and keeps the masks. All defaults
    are a layout preset, not a measured or qualified device.

    Args:
        disk_radius: radius of the disk island, in µm. ``None`` selects the
            preset: 110.5 µm with all four claws grounded, 119.839 µm with
            none; a mixed set of grounded claws needs a value. Below
            ``junction_overlap_radius``.
        include_tc: draw the four claws.
        tc_grounded_sides: the claws, of ``"N"``, ``"E"``, ``"S"`` and
            ``"W"``, that end in a tail into the ground; each at most once.
        tc_disk_gap: gap from the disk's edge to each claw's inner arc, in µm.
        tc_disk_gap_by_side: per-side overrides of ``tc_disk_gap``, as
            ``(("E", 40.0),)``; each side at most once. Every claw's outer
            arc, at ``disk_radius + gap + tc_width``, stays inside the
            clearance and inside the extension start.
        tc_width: radial width of each claw's arc, in µm.
        tc_span: angle the claw's arc spans, in degrees; at most 60°.
        tc_landing_span: angle over which the claw's taper meets the claw's
            outer arc, in degrees; ``None`` draws no taper. It equals
            ``tc_span`` or differs from it by at least the angle that
            ``2 * tc_corner_radius`` subtends at the claw's outer radius
            (2.486° at the defaults).
        tc_cpw_width: centre width of each claw's CPW lead, in µm.
        tc_cpw_gap: gap of each claw's CPW lead, in µm.
        tc_corner_radius: radius the claw's corners are rounded to, in µm;
            0 leaves them sharp. Below about 0.115 µm the corners get fewer
            points, so no chord is under 2√2 nm.
        tc_outer_extension_start_radius: radius where the claw's lead widens
            to the extension CPW, in µm; inside the handoff square, and equal
            to the clearance radius when the claw has a taper.
        tc_outer_extension_width: centre width of the extension CPW, in µm.
        tc_outer_extension_gap: gap of the extension CPW, in µm.
        tc_outer_extension_end_clearance: how far the extension's mask runs
            past the handoff square, in µm. The four extension values are
            given together or not at all.
        ground_clearance_diameter: diameter of the circular ground opening on
            both dies, in µm.
        ground_outer_half_extent: half side of the site square, the extent of
            each die's ground, in µm.
        handoff_half_extent: half side of the square the ports sit on, in µm;
            between the clearance radius and ``ground_outer_half_extent``.
            With grounded claws, it plus the claw's mask end (``tc_cpw_gap``
            or ``tc_outer_extension_end_clearance``) plus one CPW width fits
            in the site.
        junction_angle: direction of the junction from the disk's centre, in
            degrees. With claws it lies on a diagonal, 45° + k·90°.
        junction_open_lead_angles: directions of up to three lead pairs drawn
            without a junction, in degrees; quarter turns from
            ``junction_angle`` and distinct.
        junction_overlap_radius: radius of the junction's overlap point, in
            µm; between ``disk_radius`` and the clearance radius.
        junction_lead_span: angle over which each junction lead fans out to
            the disk and to the ground, in degrees; 0 draws straight leads.
            Otherwise at least the angle at which the ground-side fan, at
            ``junction_ground_lead_end_radius``, spans the lead's offset from
            the fan's axis (0.955° at the defaults), so the fan stays on the
            lead.
        junction_lead_width: width of the junction leads, in µm; below the
            5.657 µm spacing of the junction's two contacts. With the junction
            it also lies outside the band where a side of the junction's
            simulation sheet, three junction widths wide, passes within 10
            grid steps of the corner where a lead's cap meets its side, which
            SCGSim's meshing stage refuses: 0.354 to 0.410 µm at the default
            ``junction_width``.
        junction_ground_lead_end_radius: radius where the ground-side lead
            ends, in µm; beyond the clearance radius.
        junction_width: width of the junction's fingers, in µm.
        junction_length: length of the junction's fingers, in µm.
        include_junction: draw the junction and its ``o_junction_lumped``
            port; without it the leads stay open.
        ro_angle: direction of the readout line, in degrees.
        ro_tip_radius: radius of the readout line's round tip, in µm; at least
            0 and half the line's width inside the handoff square.
        ro_cpw_width: centre width of the readout CPW, in µm.
        ro_cpw_gap: gap of the readout CPW, in µm.
        xy_angle: direction of the drive line, in degrees.
        xy_tip_radius: radius of the drive line's round tip, in µm; as
            ``ro_tip_radius``.
        xy_cpw_width: centre width of the drive CPW, in µm.
        xy_cpw_gap: gap of the drive CPW, in µm.
        bump_center_radius: radius of the bump ring, in µm.
        bump_lattice_count: number of bump sites on the ring, at least 1.
        bump_skip_period: every ``bump_skip_period``-th site stays empty, at
            least 1. Each bump, measured by half the diagonal of its larger
            square, clears the clearance and the readout, drive and claw
            masks.
        indium_bump_size: side of each square indium bump, in µm.
        under_bump_size: side of each square under-bump pad, in µm.
        include_ground: draw ``QGround`` and ``CGround``.
        corner_rounding_points: points per rounded corner, at least 4;
            ``None`` takes them from ``curve_sampling``.
        curve_sampling: how circles and arcs are sampled,
            ``"fabrication"`` or ``"simulation"``.

    Every length is finite and positive unless said otherwise, and every
    size the site draws at least 2 nm, the smallest drawn size;
    ``junction_lead_span`` and ``tc_corner_radius`` may also be 0. Each size the
    site draws, each claw gap and ``tc_corner_radius`` is also a whole number of
    nanometres (the 1 nm grid). The radii and distances that place a part along
    an angle, such as ``junction_overlap_radius`` and ``bump_center_radius``, are
    not checked: the point they set comes out of trigonometry.

    Returns:
        The site. Ports: ``tc_N``, ``tc_E``, ``tc_S``, ``tc_W`` (with claws),
        ``ro_out``, ``xy_out``, ``o_junction_lumped`` (with the junction, on
        the simulation sheet on ``D1_BOTTOM_SIM_BOUNDARY``) and one Net port
        per declared conductor. Instances: ``QFace`` (disk and junction),
        ``TC_<side>``, ``RO``, ``XY``, ``QGroundMask``, ``CGroundMask``,
        ``QGround`` and ``CGround`` (ground metal plus the die domain on
        ``D1_SUBSTRATE_AREA`` / ``D0_SUBSTRATE_AREA``) and ``bump_<nn>``.

    Raises:
        ValueError: a setting outside the supported scope above, which would
            draw a plausible layout with a short or an open.

    Prior art: KQCircuits ``CircularTransmonSingleIsland`` (GPL-3.0, cited
    only, no code used); Braumüller et al., APL 108, 032601 (2016); Kosen et
    al., QST 7, 035018 (2022). The claws, tapered leads and control-die lines
    are OrcaPen's adaptation.
    """
    # --- Supported scope: the inputs a valid site needs
    grounded_sides = set(tc_grounded_sides)
    if len(grounded_sides) != len(tc_grounded_sides) or grounded_sides - {"N", "E", "S", "W"}:
        raise ValueError("tc_grounded_sides names each of N, E, S, W at most once")
    disk_radius_given = disk_radius is not None
    if disk_radius is None:
        if grounded_sides == {"N", "E", "S", "W"}:
            disk_radius = GROUNDED_PRESET_DISK_RADIUS_UM
        elif not grounded_sides:
            disk_radius = FLOATING_PRESET_DISK_RADIUS_UM
        else:
            raise ValueError("a mixed set of grounded claws needs an explicit disk_radius")
    # The sizes the site draws, then an angle and the radii that place parts
    for name, value in (
        ("disk_radius", disk_radius),
        ("tc_width", tc_width),
        ("tc_cpw_width", tc_cpw_width),
        ("tc_cpw_gap", tc_cpw_gap),
        ("ground_clearance_diameter", ground_clearance_diameter),
        ("ground_outer_half_extent", ground_outer_half_extent),
        ("junction_lead_width", junction_lead_width),
        ("junction_width", junction_width),
        ("junction_length", junction_length),
        ("ro_cpw_width", ro_cpw_width),
        ("ro_cpw_gap", ro_cpw_gap),
        ("xy_cpw_width", xy_cpw_width),
        ("xy_cpw_gap", xy_cpw_gap),
        ("indium_bump_size", indium_bump_size),
        ("under_bump_size", under_bump_size),
    ):
        check_finite_positive(name, value, drawn=True)
        # The preset disk radius without claws, 119.83949... µm, is not on the grid; it is
        # a preset, not a value the caller passed, so only a given radius is checked.
        if name != "disk_radius" or disk_radius_given:
            require_on_grid(name, value)
    for name, value in (
        ("tc_span", tc_span),
        ("handoff_half_extent", handoff_half_extent),
        ("junction_overlap_radius", junction_overlap_radius),
        ("junction_ground_lead_end_radius", junction_ground_lead_end_radius),
        ("bump_center_radius", bump_center_radius),
    ):
        check_finite_positive(name, value)
    if not math.isfinite(junction_lead_span) or junction_lead_span < 0:
        raise ValueError("junction_lead_span must be finite and non-negative")
    if not math.isfinite(tc_corner_radius) or tc_corner_radius < 0:
        raise ValueError("tc_corner_radius must be finite and non-negative")
    require_on_grid("tc_corner_radius", tc_corner_radius)
    if tc_corner_radius:
        check_finite_positive("tc_corner_radius", tc_corner_radius, drawn=True)
    if tc_landing_span is not None:
        check_finite_positive("tc_landing_span", tc_landing_span)
    clearance_radius = ground_clearance_diameter / 2
    if disk_radius >= clearance_radius:
        raise ValueError("disk_radius must be smaller than the ground clearance radius")
    if not clearance_radius < handoff_half_extent < ground_outer_half_extent:
        raise ValueError(
            "handoff_half_extent must lie between the clearance radius and the site edge"
        )
    if not disk_radius < junction_overlap_radius < clearance_radius:
        raise ValueError("the junction must sit between the disk and the clearance edge")
    if junction_ground_lead_end_radius <= clearance_radius:
        raise ValueError("the junction ground lead must end beyond the clearance edge")
    # The round tip needs half the CPW width of straight line before the handoff.
    for name, tip, angle, width in (
        ("RO", ro_tip_radius, ro_angle, ro_cpw_width),
        ("XY", xy_tip_radius, xy_angle, xy_cpw_width),
    ):
        if not 0 <= tip < _square_edge_radius(handoff_half_extent, angle) - width / 2:
            raise ValueError(
                f"{name.lower()}_tip_radius must be non-negative and half the {name} width"
                " inside the handoff square"
            )
    for name, value in (
        ("bump_lattice_count", bump_lattice_count),
        ("bump_skip_period", bump_skip_period),
    ):
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise ValueError(f"{name} must be a positive integer")
    if corner_rounding_points is not None and corner_rounding_points < 4:
        raise ValueError("corner_rounding_points must be at least four")

    lead_angles = tuple(float(angle) % 360 for angle in junction_open_lead_angles)
    junction_angle = float(junction_angle) % 360
    if len(set(lead_angles + (junction_angle,))) != len(lead_angles) + 1 or len(lead_angles) > 3:
        raise ValueError("open lead angles must be distinct from each other and the junction")
    if any((angle - junction_angle) % 90 for angle in lead_angles):
        raise ValueError("open lead angles must be quarter turns from junction_angle")

    extension_values = (
        tc_outer_extension_start_radius,
        tc_outer_extension_width,
        tc_outer_extension_gap,
        tc_outer_extension_end_clearance,
    )
    extension = None
    if any(value is not None for value in extension_values):
        if any(value is None for value in extension_values):
            raise ValueError("the claw outer extension needs start radius, width, gap, clearance")
        check_finite_positive("tc_outer_extension_start_radius", tc_outer_extension_start_radius)
        for name, value in (
            ("tc_outer_extension_width", tc_outer_extension_width),
            ("tc_outer_extension_gap", tc_outer_extension_gap),
            ("tc_outer_extension_end_clearance", tc_outer_extension_end_clearance),
        ):
            check_finite_positive(name, value, drawn=True)
            require_on_grid(name, value)
        if tc_landing_span is not None and tc_outer_extension_start_radius != clearance_radius:
            raise ValueError("a tapered claw extension must start at the clearance radius")
        if tc_outer_extension_start_radius >= handoff_half_extent:
            raise ValueError("the claw extension must start inside the handoff square")
        extension = extension_values

    gaps = dict(tc_disk_gap_by_side)
    if len(gaps) != len(tc_disk_gap_by_side) or set(gaps) - {"N", "E", "S", "W"}:
        raise ValueError("tc_disk_gap_by_side names each of N, E, S, W at most once")
    gaps = {side: gaps.get(side, tc_disk_gap) for side, _ in TC_SIDES}
    inner_lead_end = extension[0] if extension else handoff_half_extent
    claw_half_clearance = tc_cpw_width / 2 + tc_cpw_gap
    if include_tc:
        for side, gap in gaps.items():
            check_finite_positive(f"tc_disk_gap[{side}]", gap, drawn=True)
            require_on_grid(f"tc_disk_gap[{side}]", gap)
            outer = disk_radius + gap + tc_width
            if disk_radius + gap + tc_width / 2 >= inner_lead_end:
                raise ValueError(f"claw {side} must start inside its CPW lead end")
            # Past the clearance radius the claw arc lies on the ground metal.
            if outer >= clearance_radius:
                raise ValueError(f"claw {side} must stay inside the ground clearance")
            if extension and outer >= extension[0]:
                raise ValueError(f"claw {side} must stay inside the extension start")
            # A taper landing next to the claw's outer corner leaves an outer
            # edge, or a taper overhang, too short for the corner radius: the
            # corner would be rounded far tighter, in single-DBU steps.
            margin = 2 * math.degrees(tc_corner_radius / outer)
            if tc_landing_span is not None and 0 < abs(tc_landing_span - tc_span) < margin:
                raise ValueError(
                    f"tc_landing_span must equal tc_span or differ from it by at least"
                    f" {margin:.3f}° (claw {side})"
                )
        # The supported layouts keep the junction leads on the diagonals, at
        # least 15 degrees from a claw edge; a lead on a claw would short it.
        if tc_span > 60:
            raise ValueError("tc_span must be at most 60 degrees")
        if any((angle - 45) % 90 for angle in (junction_angle, *lead_angles)):
            raise ValueError("with claws, junction and open lead angles must be 45° + k·90°")
        if extension:
            claw_half_clearance = max(claw_half_clearance, extension[1] / 2 + extension[2])
        # A grounded claw's tail overlaps the ground by one CPW width past its
        # mask end, so that overlap has to fit inside the site.
        tail_end = (
            handoff_half_extent + extension[3] + extension[1]
            if extension
            else handoff_half_extent + tc_cpw_gap + tc_cpw_width
        )
        if grounded_sides and tail_end > ground_outer_half_extent:
            raise ValueError("a grounded claw's mask end plus one CPW width must fit in the site")
    # Every bump_skip_period-th site of the lattice stays empty.
    bump_angles = {
        f"bump_{index:02d}": index * 360.0 / bump_lattice_count
        for index in range(bump_lattice_count)
        if index % bump_skip_period
    }
    _check_bump_clearance(
        bump_angles,
        bump_center_radius,
        max(indium_bump_size, under_bump_size),
        clearance_radius,
        (
            ("RO", ro_angle, ro_cpw_width / 2 + ro_cpw_gap),
            ("XY", xy_angle, xy_cpw_width / 2 + xy_cpw_gap),
            *((f"TC_{side}", angle, claw_half_clearance) for side, angle in TC_SIDES if include_tc),
        ),
    )

    sampling = curve_sampling
    if corner_rounding_points is None:
        lead_points = curves.circle_segments(junction_lead_width / 2, sampling)
        claw_points = curves.circle_segments(tc_corner_radius or 1.0, sampling)
    else:
        lead_points = claw_points = corner_rounding_points
    c = gf.Component()

    # --- Qubit die: the disk, the junction and its leads
    qface, ground_leads, junction_center = _disk_and_junction(
        disk_radius=disk_radius,
        ground_lead_end_radius=junction_ground_lead_end_radius,
        junction_angle=junction_angle,
        open_lead_angles=lead_angles,
        overlap_radius=junction_overlap_radius,
        lead_span=junction_lead_span,
        lead_width=junction_lead_width,
        junction_width=junction_width,
        junction_length=junction_length,
        include_junction=include_junction,
        rounding_points=lead_points,
        sampling=sampling,
    )
    qface_ref = c.add_ref(qface, name="QFace")

    # --- Qubit die: the claws. Each is drawn on local +x at its radius and
    # turned about the origin onto its side, an exact quarter turn.
    claw_masks = gf.Component()
    if include_tc:
        for side, angle in TC_SIDES:
            claw, claw_mask = _claw(
                center_radius=disk_radius + gaps[side] + tc_width / 2,
                width=tc_width,
                span=tc_span,
                landing_span=tc_landing_span,
                taper_end_radius=clearance_radius,
                handoff_radius=handoff_half_extent,
                cpw_width=tc_cpw_width,
                cpw_gap=tc_cpw_gap,
                extension=extension,
                clearance_radius=clearance_radius,
                grounded=side in grounded_sides,
                corner_radius=tc_corner_radius,
                rounding_points=claw_points,
                sampling=sampling,
            )
            claw_ref = c.add_ref(claw, name=f"TC_{side}")
            claw_ref.drotate(angle)
            claw_masks.add_ref(claw_mask).drotate(angle)
            c.add_port(name=f"tc_{side}", port=claw_ref.ports["out"])

    # --- Control die: the readout and drive lines. Each is drawn along local
    # +x from the qubit's centre, so turning it about the origin puts it on
    # its ray.
    line_masks = gf.Component()
    for name, angle, tip, width, gap in (
        ("RO", ro_angle, ro_tip_radius, ro_cpw_width, ro_cpw_gap),
        ("XY", xy_angle, xy_tip_radius, xy_cpw_width, xy_cpw_gap),
    ):
        handoff = _square_edge_radius(handoff_half_extent, angle)
        line, line_mask = _rounded_tip_line(tip, handoff - tip, width, gap, sampling)
        line_ref = c.add_ref(line, name=name)
        line_ref.drotate(angle)
        c.add_port(name=f"{name.lower()}_out", port=line_ref.ports["out"])
        line_masks.add_ref(line_mask).drotate(angle)
    if include_junction:
        c.add_port(name="o_junction_lumped", port=qface_ref.ports["o_junction_lumped"])

    # --- Ground masks: each die's clearance with its line masks. The
    # ground-side junction lead stays metal, so it is cut out of the mask.
    # Where a mask or the lead crosses the sampled clearance circle, the
    # crossing is a vertex of both outlines, so no merge rounds it on its own
    # (R12, #63). The masks live only in these two instances: a second copy
    # in a claw or line would be merged again and rounded again.
    (q_clearance,) = curves.circle(
        radius=clearance_radius, layer=QMASK, sampling=sampling
    ).get_region(QMASK)
    q_clearance, claw_outlines = _share_crossings(
        q_clearance, list(claw_masks.get_region(QMASK, merge=True).each())
    )
    q_clearance, lead_outlines = _share_crossings(
        q_clearance, list(ground_leads.get_region(QDRAW, merge=True).each())
    )
    q_ground_mask = gf.Component()
    q_ground_mask.add_polygon(
        gf.kdb.Region([q_clearance, *claw_outlines]) - gf.kdb.Region(lead_outlines), layer=QMASK
    )
    (c_clearance,) = curves.circle(
        radius=clearance_radius, layer=CMASK, sampling=sampling
    ).get_region(CMASK)
    c_clearance, line_outlines = _share_crossings(
        c_clearance, list(line_masks.get_region(CMASK, merge=True).each())
    )
    c_ground_mask = gf.Component()
    c_ground_mask.add_polygon(gf.kdb.Region([c_clearance, *line_outlines]).merged(), layer=CMASK)
    c.add_ref(q_ground_mask, name="QGroundMask")
    c.add_ref(c_ground_mask, name="CGroundMask")

    # --- Grounds: each die's site square minus its mask
    if include_ground:
        c.add_ref(
            _ground(ground_outer_half_extent, q_ground_mask, QDRAW, QMASK, LAYER.D1_SUBSTRATE_AREA),
            name="QGround",
        )
        c.add_ref(
            _ground(ground_outer_half_extent, c_ground_mask, CDRAW, CMASK, LAYER.D0_SUBSTRATE_AREA),
            name="CGround",
        )

    # --- Indium bump ring between the dies
    bump = indium_bump(
        indium_bump_size=indium_bump_size,
        under_bump_size=under_bump_size,
        curve_sampling=sampling,
    )
    bump_names = []
    for name, angle in bump_angles.items():
        bump_ref = c.add_ref(bump, name=name)
        bump_ref.dmove(polar_point(bump_center_radius, angle))
        bump_names.append(bump_ref.name)

    # --- Annotation: what the drawing is
    claw_sides = [side for side, _ in TC_SIDES] if include_tc else []
    floating_claws = [f"TC_{side}" for side in claw_sides if side not in grounded_sides]
    grounded_claws = [f"TC_{side}" for side in claw_sides if side in grounded_sides]
    c.info["topology"] = (
        "two-die flip-chip disk transmon: D1 disk with one Manhattan junction to ground"
        + (f", four claws ({len(grounded_claws)} grounded)" if include_tc else "")
        + "; D0 readout and drive tips; indium bump ring"
    )
    c.info["preset_provenance"] = "Layout preset defaults; not a measured or qualified device."
    c.info["disk_radius_um"] = float(disk_radius)
    c.info["tc_disk_gap_by_side_um"] = {side: float(gap) for side, gap in gaps.items()}
    c.info["junction_center_um"] = junction_center
    c.info["bump_instance_names"] = tuple(bump_names)
    c.info["ground_instance_names"] = (
        ("QGround", "CGround", "QGroundMask", "CGroundMask")
        if include_ground
        else ("QGroundMask", "CGroundMask")
    )
    c.info["grounded_tc_sides"] = tuple(claw.removeprefix("TC_") for claw in grounded_claws)
    c.info["ordered_port_names"] = (
        *(f"tc_{side}" for side in claw_sides),
        "ro_out",
        "xy_out",
        *(("o_junction_lumped",) if include_junction else ()),
    )
    c.info["source_references"] = (
        "KQCircuits CircularTransmonSingleIsland (GPL-3.0; cited as prior art, no code used)",
        "https://doi.org/10.1063/1.4940230",
        "https://doi.org/10.1088/2058-9565/ac734b",
    )

    # SCGSim selects the connected metal at each selector point. The ground
    # selector lies between the handoff square and the site edge, on the site
    # diagonal farthest from the readout and drive lines (the claws and their
    # masks run along the axes), so it is ground metal on both dies. A
    # grounded claw's tail joins it to that ground metal, so the claw is
    # declared on its own only when the cell draws no ground.
    distance_to_lines = {
        corner: min(abs((corner - line + 180) % 360 - 180) for line in (ro_angle, xy_angle))
        for corner in _SITE_DIAGONALS
    }
    ground_point = polar_point(
        math.sqrt(2) * (handoff_half_extent + ground_outer_half_extent) / 2,
        max(distance_to_lines, key=distance_to_lines.get),
    )
    c.info["component_semantics"] = {
        "schema_version": 2,
        "conductor_regions": [
            conductor_region(
                "Disk", "D1_BOTTOM_M1", QDRAW, (0.0, 0.0), metadata={"physical_net": "Disk"}
            ),
            *[
                conductor_region(
                    f"TC_{side}",
                    "D1_BOTTOM_M1",
                    QDRAW,
                    polar_point(disk_radius + gaps[side] + tc_width / 2, angle),
                    metadata={"physical_net": f"TC_{side}"},
                )
                for side, angle in TC_SIDES
                if f"TC_{side}" in floating_claws
            ],
            conductor_region(
                "RO",
                "D0_TOP_M1",
                CDRAW,
                polar_point(ro_tip_radius + ro_cpw_width / 2, ro_angle),
                metadata={"physical_net": "RO"},
            ),
            conductor_region(
                "XY",
                "D0_TOP_M1",
                CDRAW,
                polar_point(xy_tip_radius + xy_cpw_width / 2, xy_angle),
                metadata={"physical_net": "XY"},
            ),
        ],
        # SCGSim's documented contribution form.
        "ground_plane_contributions": [
            {
                "local_id": instance,
                "plane_id": plane,
                "level": level,
                "layer": tuple(draw),
                "selector_point_um": ground_point,
            }
            for instance, plane, level, draw in (
                ("QGround", "D1_BOTTOM_GROUND_PLANE", "D1_BOTTOM_M1", QDRAW),
                ("CGround", "D0_TOP_GROUND_PLANE", "D0_TOP_M1", CDRAW),
            )
            if include_ground
        ]
        + [
            {
                "local_id": claw,
                "plane_id": "D1_BOTTOM_GROUND_PLANE",
                "level": "D1_BOTTOM_M1",
                "layer": tuple(QDRAW),
                "selector_point_um": polar_point(disk_radius + gaps[side] + tc_width / 2, angle),
            }
            for side, angle in TC_SIDES
            if (claw := f"TC_{side}") in grounded_claws and not include_ground
        ],
        "ports": (
            [
                {
                    "name": "o_junction_lumped",
                    "layer": tuple(LAYER.D1_BOTTOM_SIM_BOUNDARY),
                    "target_layer": "D1_BOTTOM_M1",
                }
            ]
            if include_junction
            else []
        ),
    }
    add_net_ports(c)
    curves.record_sampling(c, curve_sampling)
    return c


def _check_bump_clearance(
    bump_angles: dict[str, float],
    ring_radius: float,
    bump_size: float,
    clearance_radius: float,
    lines: tuple[tuple[str, float, float], ...],
) -> None:
    """Reject a bump ring that reaches the clearance or a radial line's mask.

    A bump joins both grounds, so it must sit on ground metal on both dies.
    Each line is ``(name, angle, half width of its mask)`` and is treated as a
    ray from the centre. Half the bump diagonal bounds the square's reach in
    any direction.
    """
    reach = bump_size * math.sqrt(2) / 2
    if ring_radius - reach <= clearance_radius:
        raise ValueError("the bump ring must lie outside the ground clearance")
    for bump, bump_angle in bump_angles.items():
        for line, line_angle, half_clearance in lines:
            offset = abs((bump_angle - line_angle + 180) % 360 - 180)
            if offset < 90 and ring_radius * math.sin(math.radians(offset)) - reach <= (
                half_clearance
            ):
                raise ValueError(f"{bump} overlaps the {line} clearance")


def _square_edge_radius(half_extent: float, angle: float) -> float:
    """Distance from the centre to the edge of a square of ``half_extent`` along ``angle``."""
    theta = math.radians(angle)
    return half_extent / max(abs(math.cos(theta)), abs(math.sin(theta)))


def _disk_and_junction(
    disk_radius: float,
    ground_lead_end_radius: float,
    junction_angle: float,
    open_lead_angles: tuple[float, ...],
    overlap_radius: float,
    lead_span: float,
    lead_width: float,
    junction_width: float,
    junction_length: float,
    include_junction: bool,
    rounding_points: int,
    sampling: curves.CurveSampling,
) -> tuple[gf.Component, gf.Component, tuple[float, float]]:
    """Return the disk electrode with junction, the ground-side leads and the junction centre."""
    component = gf.Component()
    disk = curves.circle(radius=disk_radius, layer=QDRAW, sampling=sampling)
    authored = manhattan_style_junction(
        width=junction_width,
        length=junction_length,
        cross_center=_JUNCTION_CROSS_CENTER_UM,
        draw_layer=JJ_DRAW,
        sim_port_layer=LAYER.D1_BOTTOM_SIM_BOUNDARY,
        curve_sampling=sampling,
    )
    # The fabrication cross plus the straight simulation sheet; the arm ports
    # locate the two leads.
    junction_ref = component.add_ref(authored, name="Junction")
    junction_ref.dmove((overlap_radius, 0.0))

    disk_terminal = tuple(junction_ref.ports["o_arm1"].center)
    ground_terminal = tuple(junction_ref.ports["o_arm2"].center)
    # The simulation sheet runs from one contact to the other across both caps.
    dbu = component.kcl.dbu
    sheet_edges = [
        ((edge.p1.x * dbu, edge.p1.y * dbu), (edge.p2.x * dbu, edge.p2.y * dbu))
        for edge in component.get_region(LAYER.D1_BOTTOM_SIM_BOUNDARY).edges().each()
    ]
    # Each lead ends in a round cap of half its width on its contact, so the
    # caps would join the disk to ground once the width reaches the spacing.
    contact_spacing = math.dist(disk_terminal, ground_terminal)
    if lead_width >= contact_spacing:
        raise ValueError(
            f"junction_lead_width must be below the {contact_spacing:.3f} µm contact spacing"
        )
    # Each lead's cap meets its side, and its fan, at a corner half the lead's
    # width from its contact, which lies cos(alpha) of that across the sheet;
    # alpha is the angle between the sheet and the leads. A side of the sheet
    # passing that corner closer than SCGSim's shortest wall piece cuts off an
    # outline edge its meshing stage refuses, however the cap is drawn (#117).
    # manhattan_style_junction draws its sheet three junction widths wide.
    if include_junction:
        sheet_half_width = 3 * junction_width / 2
        cos_alpha = abs(ground_terminal[0] - disk_terminal[0]) / contact_spacing
        wall = _MIN_WALL_DBU * dbu
        if abs(lead_width / 2 * cos_alpha - sheet_half_width) < wall:
            low, high = (2 * (sheet_half_width + side * wall) / cos_alpha for side in (-1, 1))
            raise ValueError(
                f"junction_lead_width must lie outside {low:.4f} to {high:.4f} µm with a "
                f"{junction_width} µm junction: there a side of the junction's simulation sheet "
                f"passes within {_MIN_WALL_DBU} grid steps of the corner where a lead's cap "
                "meets its side, and SCGSim's meshing stage refuses the edge it leaves"
            )
    # The ground-side fan is centred on the radius through the qubit's centre,
    # the lead beside it. A fan that lands narrower than the lead's offset
    # from that radius crosses the lead's far edge, and the two part, leaving
    # an island of mask between them inside the clearance (#63).
    offset = abs(ground_terminal[1]) - lead_width / 2
    narrowest_span = 2 * math.degrees(math.asin(max(offset, 0.0) / ground_lead_end_radius))
    if 0 < lead_span < narrowest_span:
        raise ValueError(
            f"junction_lead_span must be 0 or at least {narrowest_span:.3f}° for a"
            f" {lead_width} µm lead: a narrower fan parts from the ground lead"
        )
    disk_edge_y = abs(disk_terminal[1]) + lead_width / 2
    disk_anchor_x = math.sqrt(disk_radius**2 - disk_edge_y**2) - lead_width / 2
    disk_lead = _rounded_lead(
        disk_terminal, (disk_anchor_x, disk_terminal[1]), lead_width, rounding_points, sheet_edges
    )
    if lead_span:
        disk_taper = _radial_taper(*disk_terminal, disk_radius, lead_span, lead_width, sampling)
        disk_lead = gf.boolean(disk_lead, disk_taper, operation="or", layer=QDRAW)
    disk_lead_holder = gf.Component()
    disk_lead_holder.add_ref(disk_lead)
    disk_electrode = gf.Component()
    disk_electrode.add_ref(gf.boolean(disk, disk_lead_holder, operation="or", layer=QDRAW)).drotate(
        junction_angle
    )
    disk_ref = component.add_ref(disk_electrode, name="Disk")

    ground_end = (
        math.sqrt(ground_lead_end_radius**2 - ground_terminal[1] ** 2),
        ground_terminal[1],
    )
    ground_lead = _rounded_lead(
        ground_terminal, ground_end, lead_width, rounding_points, sheet_edges
    )
    if lead_span:
        ground_taper = _radial_taper(
            *ground_terminal, ground_lead_end_radius, lead_span, lead_width, sampling
        )
        ground_lead = gf.boolean(ground_lead, ground_taper, operation="or", layer=QDRAW)
    ground_leads = gf.Component()
    ground_leads.add_ref(ground_lead).drotate(junction_angle)
    junction_ref.drotate(junction_angle)
    if include_junction:
        component.add_port(name="o_junction_lumped", port=junction_ref.ports["o_junction_lumped"])
    # The Manhattan cross overlaps at its local origin, at the overlap radius.
    junction_center = polar_point(overlap_radius, junction_angle)

    if len(open_lead_angles) == 3:
        # Snap the authored electrodes to the grid once before exact quarter-turn
        # copies, so every copy rounds its half-DBU vertices the same way.
        snapped_disk = merge_component_layers(
            [disk_electrode], layers=[QDRAW], include_unmerged_layers=False
        )
        snapped_ground = merge_component_layers(
            [ground_leads], layers=[QDRAW], include_unmerged_layers=False
        )
        disk_parts, ground_parts = gf.Component(), gf.Component()
        for quarter_turn in range(4):
            disk_parts.add_ref(snapped_disk).drotate(90 * quarter_turn)
            ground_parts.add_ref(snapped_ground).drotate(90 * quarter_turn)
        component.insts.remove(disk_ref)
        component.add_ref(
            merge_component_layers([disk_parts], layers=[QDRAW], include_unmerged_layers=False),
            name="Disk",
        )
        ground_leads = merge_component_layers(
            [ground_parts], layers=[QDRAW], include_unmerged_layers=False
        )
    elif open_lead_angles:
        disk_parts = gf.Component()
        disk_parts.add_ref(disk_electrode)
        for angle in open_lead_angles:
            disk_parts.add_ref(disk_lead_holder).drotate(angle)
            ground_leads.add_ref(ground_lead).drotate(angle)
        component.insts.remove(disk_ref)
        component.add_ref(
            merge_component_layers([disk_parts], layers=[QDRAW], include_unmerged_layers=False),
            name="Disk",
        )
    if not include_junction:
        component.insts.remove(junction_ref)
    return component, ground_leads, junction_center


def _rounded_lead(
    start: tuple[float, float],
    end: tuple[float, float],
    width: float,
    rounding_points: int,
    sheet_edges: list[tuple[tuple[float, float], tuple[float, float]]],
) -> gf.Component:
    """Straight lead with a round cap on the junction contact ``start``; ``end`` is square.

    The cap is a half circle of half the lead's width about the contact, with
    its vertices on the circle at most ``360 / rounding_points`` degrees apart.
    SCGSim builds the junction's simulation sheet into the leads and refuses a
    wall piece shorter than ``_MIN_WALL_DBU``, so wherever an edge of the sheet
    (``sheet_edges``, in µm) crosses the cap, the crossing lies halfway between
    two vertices, at least twice that from each. A vertex exactly on the
    crossing would not do: turning the junction rounds the sheet and the lead
    apart by up to 1 DBU. The square end lies inside the disk or beyond the
    clearance, where it draws nothing of its own.
    """
    radius = width / 2
    length = math.hypot(end[0] - start[0], end[1] - start[1])
    if length == 0:
        raise ValueError("junction lead start and end must differ")
    ux, uy = (end[0] - start[0]) / length, (end[1] - start[1]) / length
    nx, ny = -uy, ux

    # Cap angles from the +n side (90) through the back of the contact (0) to
    # the -n side (-90); a point is start + radius * (-u cos + n sin).
    crossings = []
    for (ax, ay), (bx, by) in sheet_edges:
        dx, dy = bx - ax, by - ay
        fx, fy = ax - start[0], ay - start[1]
        a, b, c = dx**2 + dy**2, 2 * (fx * dx + fy * dy), fx**2 + fy**2 - radius**2
        discriminant = b**2 - 4 * a * c
        if discriminant <= 0:
            continue
        for t in (
            (-b - math.sqrt(discriminant)) / (2 * a),
            (-b + math.sqrt(discriminant)) / (2 * a),
        ):
            px, py = fx + t * dx, fy + t * dy
            if 0 <= t <= 1 and px * ux + py * uy < 0:
                crossings.append(math.degrees(math.atan2(px * nx + py * ny, -(px * ux + py * uy))))
    # Each crossing lies halfway between two vertices, at least twice the
    # shortest wall piece from each, so rounding after the junction is turned
    # cannot bring a vertex close to it.
    step = 360 / rounding_points
    clear = math.degrees(2 * _MIN_WALL_DBU * gf.kcl.dbu / radius)
    margin = max(step / 2, clear)
    fixed = [-90.0, 90.0]
    for crossing in crossings:
        fixed += [
            angle
            for angle in (crossing - margin, crossing + margin)
            if all(abs(angle - side) >= clear for side in (-90.0, 90.0))
        ]
    fixed = sorted(angle for angle in fixed if -90 <= angle <= 90)
    angles = []
    for low, high in itertools.pairwise(fixed):
        # No vertex between the two that keep a crossing at their middle.
        straddled = any(low < crossing < high for crossing in crossings)
        count = 1 if straddled else max(1, math.ceil((high - low) / step))
        angles += [low + (high - low) * i / count for i in range(count)]
    angles.append(fixed[-1])
    cap = [
        (
            start[0]
            + radius * (-ux * math.cos(math.radians(angle)) + nx * math.sin(math.radians(angle))),
            start[1]
            + radius * (-uy * math.cos(math.radians(angle)) + ny * math.sin(math.radians(angle))),
        )
        for angle in reversed(angles)
    ]
    lead = gf.Component()
    lead.add_polygon(
        [
            (end[0] - radius * nx, end[1] - radius * ny),
            (end[0] + radius * nx, end[1] + radius * ny),
            *cap,
        ],
        layer=QDRAW,
    )
    return lead


def _radial_taper(
    neck_x: float,
    neck_y: float,
    landing_radius: float,
    landing_span: float,
    neck_width: float,
    sampling: curves.CurveSampling,
) -> gf.Component:
    """Taper a narrow lead neck to ``±landing_span / 2`` on a circle about the qubit centre.

    Landing outward, on ground metal, the taper ends on a sampled arc. Landing
    inward, on the disk, its straight sides cross the disk circle there and run
    on to where they come closest to the centre, so the union meets the disk's
    own outline instead of a second sampling of its circle. Where a side
    crosses the disk at one of its vertices, the side passes through that vertex.
    """
    taper = gf.Component()
    half = landing_span / 2
    if landing_radius >= math.hypot(neck_x, neck_y):
        segments = curves.arc_points(landing_radius, landing_span, sampling) - 1
        arc = [
            polar_point(landing_radius, -half + landing_span * i / segments)
            for i in range(segments + 1)
        ]
        taper.add_polygon(
            [(neck_x, neck_y - neck_width / 2), *arc, (neck_x, neck_y + neck_width / 2)],
            layer=QDRAW,
        )
        return taper
    steps = half * curves.circle_segments(landing_radius, sampling) / 360
    on_vertex = math.isclose(steps, round(steps), abs_tol=1e-9)
    sides = []
    for sign in (-1, 1):
        neck = (neck_x, neck_y + sign * neck_width / 2)
        landing = polar_point(landing_radius, sign * half)
        dx, dy = landing[0] - neck[0], landing[1] - neck[1]
        nearest = -(neck[0] * dx + neck[1] * dy) / (dx**2 + dy**2)
        inside = (neck[0] + nearest * dx, neck[1] + nearest * dy)
        sides.append([neck, landing, inside] if on_vertex else [neck, inside])
    lower, upper = sides
    taper.add_polygon([*lower, *reversed(upper)], layer=QDRAW)
    return taper


def _claw(
    center_radius: float,
    width: float,
    span: float,
    landing_span: float | None,
    taper_end_radius: float,
    handoff_radius: float,
    cpw_width: float,
    cpw_gap: float,
    extension: tuple[float, float, float, float] | None,
    clearance_radius: float,
    grounded: bool,
    corner_radius: float,
    rounding_points: int,
    sampling: curves.CurveSampling,
) -> tuple[gf.Component, gf.Component]:
    """One claw on local +x and its ground mask, each as a component.

    The claw is the arc, the optional taper, the lead or extension and, when
    grounded, the tail, with the ``out`` port at the handoff. The arc, the
    taper and the lead are drawn in this one frame and unioned into one
    outline, which is rounded once. The lead is drawn past its end and clipped
    back, so its end stays square.
    """
    inner, outer = center_radius - width / 2, center_radius + width / 2
    # The taper lands on vertices of the outer arc itself, so the two outlines
    # share them instead of meeting on two samplings of one circle. Both arcs
    # take their point count from the outer circle.
    landing = landing_span if landing_span is not None and landing_span < span else span
    angles = []
    for start, stop in itertools.pairwise(sorted({-span / 2, -landing / 2, landing / 2, span / 2})):
        count = curves.arc_points(outer, stop - start, sampling) - 1
        angles += [start + (stop - start) * i / count for i in range(count)]
    angles.append(span / 2)
    outer_arc = [polar_point(outer, angle) for angle in angles]
    count = curves.arc_points(outer, span, sampling) - 1
    inner_arc = [polar_point(inner, span * (0.5 - i / count)) for i in range(count + 1)]

    # The claw's own lead ends at the extension start, else at the handoff,
    # or, when grounded, in a tail of the lead width through the mask end that
    # overlaps the ground by one lead width.
    out_width = extension[1] if extension else cpw_width
    mask_end = handoff_radius + (extension[3] if extension else cpw_gap)
    tail_end = mask_end + out_width if grounded else handoff_radius
    lead_end = extension[0] if extension else tail_end
    overshoot = 2 * corner_radius + cpw_width

    # --- Claw metal: arc, taper and lead as one outline
    parts = gf.Component()
    parts.add_polygon(outer_arc + inner_arc, layer=QDRAW)
    lead = parts << gf.components.rectangle(
        size=(lead_end + overshoot - center_radius, cpw_width), layer=QDRAW
    )
    lead.dmove((center_radius, -cpw_width / 2))
    if landing_span is not None:
        if landing_span <= span:
            lower = outer_arc[angles.index(-landing / 2)]
            upper = outer_arc[angles.index(landing / 2)]
        else:
            upper = polar_point(outer, landing_span / 2)
            lower = (upper[0], -upper[1])
        parts.add_polygon(
            [
                (taper_end_radius, -cpw_width / 2),
                lower,
                upper,
                (taper_end_radius, cpw_width / 2),
            ],
            layer=QDRAW,
        )
    if corner_radius:
        parts = _force_round_corners(parts, QDRAW, corner_radius, rounding_points)
    kept = gf.components.rectangle(size=(lead_end + outer, 2 * outer), centered=True, layer=QDRAW)
    end_clip = gf.Component()
    end_clip.add_ref(kept).dmovex((lead_end - outer) / 2)
    metal = gf.boolean(parts, end_clip, operation="and", layer=QDRAW)

    # --- Ground mask around the lead and taper
    masks = gf.Component()
    cpw = coplanar_waveguide(
        width=cpw_width, gap=cpw_gap, draw_layer=QDRAW, ground_mask_layer=QMASK
    )
    mask_route = gf.path.straight(
        (extension[0] if extension else mask_end) - center_radius
    ).extrude(cross_section=cpw)
    (masks << mask_route.extract([QMASK])).dmovex(center_radius)
    if landing_span is not None and width / 2 > cpw_width / 2:
        mask_edge = cpw_width / 2 + cpw_gap
        side_dx = upper[0] - taper_end_radius
        side_dy = upper[1] - cpw_width / 2
        side_length = math.hypot(side_dx, side_dy)
        offset_x = cpw_gap * side_dy / side_length
        offset_y = -cpw_gap * side_dx / side_length
        for sign in (1, -1):
            masks.add_polygon(
                [
                    (taper_end_radius, sign * cpw_width / 2),
                    (upper[0], sign * upper[1]),
                    (upper[0] + offset_x, sign * (upper[1] + offset_y)),
                    (taper_end_radius + offset_x, sign * (cpw_width / 2 + offset_y)),
                    (taper_end_radius, sign * mask_edge),
                ],
                layer=QMASK,
            )

    # --- Optional extension: a wider CPW from the clearance edge to the handoff
    if extension:
        start, ext_width, ext_gap, _ = extension
        ext = gf.Component()
        ext.add_ref(metal)
        strip = ext << gf.components.rectangle(size=(tail_end - start, ext_width), layer=QDRAW)
        strip.dmove((start, -ext_width / 2))
        metal = merge_component_layers([ext], layers=[QDRAW], include_unmerged_layers=False)
        inner_edge = cpw_width / 2 + cpw_gap
        outer_edge = ext_width / 2 + ext_gap
        join = _circle_x_at_y(clearance_radius, outer_edge, QMASK, sampling)
        masks.add_polygon(
            [
                (center_radius, -inner_edge),
                (join, -inner_edge),
                (join, -outer_edge),
                (mask_end, -outer_edge),
                (mask_end, outer_edge),
                (join, outer_edge),
                (join, inner_edge),
                (center_radius, inner_edge),
            ],
            layer=QMASK,
        )

    claw = gf.Component()
    claw.add_ref(metal)
    # The handoff port is the end of the outgoing CPW, as a route would draw it.
    out_cpw = (
        coplanar_waveguide(
            width=extension[1], gap=extension[2], draw_layer=QDRAW, ground_mask_layer=QMASK
        )
        if extension
        else cpw
    )
    port_line = gf.Component()
    route = port_line << gf.path.straight(handoff_radius - center_radius).extrude(
        cross_section=out_cpw
    )
    route.dmovex(center_radius)
    claw.add_port(name="out", port=route.ports["o2"])
    return claw, merge_component_layers([masks], layers=[QMASK], include_unmerged_layers=False)


def _force_round_corners(component: gf.Component, layer: Layer, radius: float, points: int):
    """Round one layer to the full radius even next to sampled arcs."""
    flat = component.copy()
    flat.flatten()
    radius_dbu = round(radius / flat.kcl.dbu)
    rounded_region = gf.kdb.Region()
    for polygon in flat.get_region(layer, merge=True).each_merged():
        hull = _force_round_hull(list(polygon.each_point_hull()), radius_dbu, points)
        if len(hull) < 3:
            continue
        rounded = gf.kdb.Polygon(hull)
        for hole_index in range(polygon.holes()):
            hole = _force_round_hull(list(polygon.each_point_hole(hole_index)), radius_dbu, points)
            if len(hole) >= 3:
                rounded.insert_hole(hole)
        rounded_region.insert(rounded.round_corners(radius_dbu, radius_dbu, points))
    result = gf.Component()
    if not rounded_region.is_empty():
        rounded_region.merge()
        result.add_polygon(points=rounded_region, layer=layer)
    return result


def _force_round_hull(points: list, radius_dbu: int, n: int) -> list:
    """Drop vertices that would stop KLayout reaching the full rounding radius.

    GDSFactory has no forced-radius rounding. Short boundary segments next to a
    sampled arc limit KLayout's cut length, so this removes or intersects them
    first. Points stay in database units inside this helper only.
    """
    corner_max_cos = math.cos(3 * math.pi / n)
    index = 0
    while index < len(points):
        if len(points) < 3:
            return []
        previous_index = index % len(points)
        corner_index = (index + 1) % len(points)
        next_index = (index + 2) % len(points)
        following_index = (index + 3) % len(points)
        previous_point = points[previous_index]
        corner_point = points[corner_index]
        next_point = points[next_index]
        following_point = points[following_index]
        previous_vector = corner_point - previous_point
        corner_vector = next_point - corner_point
        next_vector = following_point - next_point
        previous_length = previous_vector.length()
        corner_length = corner_vector.length()
        next_length = next_vector.length()
        if previous_length == 0 or corner_length == 0 or next_length == 0:
            points = [point for i, point in enumerate(points) if i != corner_index]
            index -= int(corner_index < index)
            continue
        previous_cos = previous_vector.sprod(corner_vector) / (previous_length * corner_length)
        next_cos = corner_vector.sprod(next_vector) / (corner_length * next_length)
        if previous_cos > corner_max_cos or next_cos > corner_max_cos:
            previous_cut = radius_dbu * math.sqrt((1 - previous_cos) / (1 + previous_cos))
            next_cut = radius_dbu * math.sqrt((1 - next_cos) / (1 + next_cos))
            if previous_cut + next_cut > corner_length:
                denominator = previous_vector.vprod(next_vector)
                previous_intercept = next_vector.vprod(previous_point - following_point)
                next_intercept = previous_vector.vprod(previous_point - following_point)
                if (
                    denominator != 0
                    and next_intercept * denominator < 0 < previous_intercept * denominator
                ):
                    cross_point = (
                        previous_point + previous_intercept / denominator * previous_vector
                    )
                    if cross_point not in (previous_point, following_point):
                        points[corner_index] = cross_point
                        points = [point for i, point in enumerate(points) if i != next_index]
                        index -= 1 + int(next_index < index)
                        continue
                points = [
                    point for i, point in enumerate(points) if i not in (corner_index, next_index)
                ]
                index -= 1 + int(corner_index < index) + int(next_index < index)
                continue
        index += 1
    return points


def _circle_x_at_y(radius: float, y: float, layer: Layer, sampling: curves.CurveSampling):
    """Largest x where the sampled circle boundary crosses height ``y``."""
    circle = curves.circle(radius=radius, layer=layer, sampling=sampling)
    crossings = []
    for polygon in circle.get_polygons_points(by="tuple").get(tuple(layer), []):
        points = list(polygon)
        for i, start in enumerate(points):
            end = points[(i + 1) % len(points)]
            if start[1] == end[1] or not min(start[1], end[1]) <= y <= max(start[1], end[1]):
                continue
            crossings.append(start[0] + (y - start[1]) / (end[1] - start[1]) * (end[0] - start[0]))
    positive = [x for x in crossings if x > 0]
    if not positive:
        raise ValueError("the ground clearance circle does not reach the claw extension mask edge")
    return max(positive)


def _rounded_tip_line(
    tip_radius: float,
    lead_length: float,
    cpw_width: float,
    cpw_gap: float,
    sampling: curves.CurveSampling,
) -> tuple[gf.Component, gf.Component]:
    """Straight D0 CPW on local +x with a round inward tip at ``tip_radius``, and its mask.

    The line's metal is one merged outline with the ``out`` port; its mask
    runs one gap past the port so the line's end stays cleared.
    """
    c = gf.Component()
    cap_radius = cpw_width / 2
    cap_center = tip_radius + cap_radius
    (c << curves.circle(radius=cap_radius, layer=CDRAW, sampling=sampling)).dmovex(cap_center)
    mask_cap = c << curves.circle(radius=cap_radius + cpw_gap, layer=CMASK, sampling=sampling)
    mask_cap.dmovex(cap_center)
    cpw = coplanar_waveguide(
        width=cpw_width, gap=cpw_gap, draw_layer=CDRAW, ground_mask_layer=CMASK
    )
    lead = c << gf.path.straight(lead_length - cap_radius).extrude(cross_section=cpw)
    lead.dmovex(cap_center)
    line = gf.boolean(c, c, operation="or", layer=CDRAW)
    mask_route = gf.path.straight(lead_length - cap_radius + cpw_gap).extrude(cross_section=cpw)
    mask_lead = gf.Component()
    (mask_lead << mask_route.extract([CMASK])).dmovex(cap_center)
    line.add_port(name="out", port=lead.ports["o2"])
    return line, gf.boolean(mask_lead, mask_cap, operation="or", layer=CMASK)


def _share_crossings(
    curve: gf.kdb.Polygon, outlines: list[gf.kdb.Polygon]
) -> tuple[gf.kdb.Polygon, list[gf.kdb.Polygon]]:
    """Give a sampled curve and each outline crossing it one shared vertex per crossing.

    A merge computes where two edges cross and rounds the point to the grid.
    Next to a vertex, or where the true crossing lies halfway between grid
    points, the merged outline keeps two vertices 1 DBU apart (#63). Here each
    crossing is rounded once and added to both outlines. When it lands within
    ``_MIN_EDGE_DBU`` of a vertex either outline already has, that vertex is
    the crossing instead, so neither outline gains a short edge (R12). Points
    are in DBU; the outlines have no holes.
    """
    curve_points = list(curve.each_point_hull())
    # The vertices each chord of the curve gains, by the index of its start.
    gained = [[] for _ in curve_points]
    shared_outlines = []
    for outline in outlines:
        points = list(outline.each_point_hull())
        shared = []
        for index, start in enumerate(points):
            end = points[(index + 1) % len(points)]
            edge = gf.kdb.Edge(start, end)
            crossings = []
            for chord_index, vertex in enumerate(curve_points):
                chord = gf.kdb.Edge(vertex, curve_points[(chord_index + 1) % len(curve_points)])
                if not edge.intersects(chord) or edge.is_parallel(chord):
                    continue
                crossing = edge.intersection_point(chord)
                near_curve = [
                    point
                    for point in (chord.p1, chord.p2, *gained[chord_index])
                    if point.distance(crossing) < _MIN_EDGE_DBU
                ]
                near_outline = [
                    point for point in (start, end) if point.distance(crossing) < _MIN_EDGE_DBU
                ]
                crossing = (near_curve or near_outline or [crossing])[0]
                if crossing not in (chord.p1, chord.p2, *gained[chord_index]):
                    gained[chord_index].append(crossing)
                if crossing not in (start, end, *crossings):
                    crossings.append(crossing)
            shared += [start, *sorted(crossings, key=start.distance)]
        shared_outlines.append(gf.kdb.Polygon(shared))
    shared_curve = []
    for vertex, points in zip(curve_points, gained, strict=True):
        shared_curve += [vertex, *sorted(points, key=vertex.distance)]
    return gf.kdb.Polygon(shared_curve), shared_outlines


def _ground(half_extent: float, mask: gf.Component, draw: Layer, mask_layer: Layer, domain: Layer):
    """Ground metal (site square minus mask) plus the die domain it is derived from."""
    square = gf.components.rectangle(
        size=(2 * half_extent, 2 * half_extent), centered=True, layer=draw
    )
    ground = gf.Component()
    ground.add_ref(
        gf.boolean(square, mask, operation="not", layer=draw, layer1=draw, layer2=mask_layer)
    )
    ground.add_ref(
        gf.components.rectangle(
            size=(2 * half_extent, 2 * half_extent), centered=True, layer=domain
        )
    )
    return ground


__all__ = ["disk_flip_chip_qubit"]


if __name__ == "__main__":
    # Imported here so importing a cell module loads neither the preview nor the check.
    from orcapen_sc_pdk.checks import check_simulation_drc
    from orcapen_sc_pdk.pdk import activate
    from orcapen_sc_pdk.preview import show

    RUN_SIMULATION_DRC = False

    activate()
    # SCGSim takes the site's ground only from a parent's die-face ground planes.
    component = gf.container(
        disk_flip_chip_qubit(),
        function=author_common_flip_chip_ground_planes,
        copy_ports=False,
    )
    show(component)
    if RUN_SIMULATION_DRC:
        check_simulation_drc(component)
