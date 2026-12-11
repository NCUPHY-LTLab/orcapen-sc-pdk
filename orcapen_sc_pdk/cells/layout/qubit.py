"""Public flip-chip Xmon preview cell.

Independent parametric adaptation inspired by Kosen et al., *PRX Quantum* 5,
030350 (2024), https://doi.org/10.1103/PRXQuantum.5.030350, used under
CC BY 4.0, https://creativecommons.org/licenses/by/4.0/.
This is not an author-supplied mask. The simulation-informed public preview
dimensions below are not paper-mask authority. The 8 um metal-face gap is a
nominal public design value rather than a process validation limit; the paper's
8 um die gap and 25 um pre-compression indium diameter remain provenance.

The module owns the one cell, ``kosen2024_flip_chip_xmon_qubit``. Its body
draws the cross, the four coupling electrodes, the junction with its two arms,
the control-chip ground opening and the bump ring, in that order. None of them
is a cell of its own: each takes its size or position from the cross (rule H3).
"""

from __future__ import annotations

import gdsfactory as gf

import orcapen_sc_pdk.curve_sampling as curves
from orcapen_sc_pdk.cells.layout.indium import indium_bump
from orcapen_sc_pdk.cells.layout.junction import manhattan_style_junction

# The __main__ block checks the qubit in the assembly that gives it its ground planes.
from orcapen_sc_pdk.helpers.assembly import author_common_flip_chip_ground_planes
from orcapen_sc_pdk.helpers.layout import (
    add_etch_for_component,
    check_finite_positive,
    conductor_region,
    merge_component_layers,
    require_on_grid,
)
from orcapen_sc_pdk.helpers.layout.geometry import polar_point
from orcapen_sc_pdk.ports import add_net_ports
from orcapen_sc_pdk.tech import D0_D1_METAL_FACE_GAP_UM, LAYER, Layer


@gf.cell(tags=["layout", "qubit", "kosen2024", "flip_chip"])
def kosen2024_flip_chip_xmon_qubit(
    qubit_pad_length: float = 309.5,
    qubit_pad_width: float = 24.65,
    qubit_gap: float = 20.0,
    coupling_electrode_to_qubit_distance: float = 20.0,
    coupling_electrode_gap: float = 10.0,
    coupling_electrode_insertion_length: float = 60.0,
    coupling_electrode_width: float = 16.0,
    coupling_electrode_port_length: float = 80.0,
    junction_width: float = 0.09,
    junction_length: float = 5.0,
    junction_arm_width: float = 2.0,
    bump_ring_offset: float = 60.0,
    bump_ring_count_per_side: int = 4,
    indium_bump_size: float = 20.0,
    under_bump_size: float = 40.0,
    include_under_bump: bool = True,
    # Layers
    q_chip_draw_layer: Layer = LAYER.D1_BOTTOM_M1_DRAW,
    q_chip_etch_layer: Layer = LAYER.D1_BOTTOM_M1_ETCH,
    q_chip_ground_mask_layer: Layer = LAYER.D1_BOTTOM_GROUND_MASK,
    junction_draw_layer: Layer = LAYER.D1_BOTTOM_JJ_DRAW,
    junction_sim_port_layer: Layer = LAYER.D1_BOTTOM_SIM_BOUNDARY,
    indium_bump_layer: Layer = LAYER.D0_D1_INDIUM_BUMP,
    under_bump_layer: Layer = LAYER.D0_D1_UNDER_BUMP,
    c_chip_ground_mask_layer: Layer = LAYER.D0_TOP_GROUND_MASK,
    curve_sampling: curves.CurveSampling = curves.FABRICATION,
) -> gf.Component:
    """Return a public-preview, four-port flip-chip Xmon coupling topology.

    Qubit chip (Q-chip, ``D1_BOTTOM``): an Xmon cross of two equal bars
    crossed at the origin inside a ground clearance, and four independent
    coupling electrodes. Each electrode is a U around the end of one bar with
    a straight lead to its port. One Manhattan junction in the lower-left
    gap joins the cross to ground through two short M1 arms: the pad arm runs
    up into the horizontal bar, the ground arm down past the gap into the
    ground. The cell draws no ground metal; the ground is the plane a parent
    draws outside the ground mask, as ``author_common_flip_chip_ground_planes``
    does.

    Control chip (C-chip, ``D0_TOP``): a square ground opening centred on the
    cross, as wide as the square the four ports sit on; routing attached to
    those ports owns its continuation. XY drive and readout geometry belong to
    the C-chip and are not drawn. Indium bumps on a square ring join the two
    chips' grounds.

    Args:
        qubit_pad_length: length of each bar of the cross, in µm; an even
            number of grid steps, longer than ``qubit_pad_width``.
        qubit_pad_width: width of each bar of the cross, in µm; an even number
            of grid steps.
        qubit_gap: clearance from the cross to the ground on every side, in
            µm; at least the junction's 4 µm contact span, so each arm starts
            in the gap.
        coupling_electrode_to_qubit_distance: distance from the cross to each
            electrode's inner edge, in µm. Below ``qubit_gap`` the electrode
            lies in the cross's clearance; above it a ground strip of the
            difference lies between them.
        coupling_electrode_gap: clearance around the outside of each electrode
            and along its lead, in µm. The cross's clearance owns the opening
            of the U.
        coupling_electrode_insertion_length: how far each electrode's legs
            reach back along the bar from its end, in µm; below
            ``(qubit_pad_length - qubit_pad_width) / 2 -
            coupling_electrode_to_qubit_distance - coupling_electrode_width``,
            so neighbouring electrodes stay apart at the corners of the cross.
            From ``2 * coupling_electrode_gap`` below that limit their
            clearances meet and enclose a ground island at each corner; the
            junction's ground arm would end on one, so that is refused too.
        coupling_electrode_width: width of each electrode's bar, legs and
            lead, in µm; an even number of grid steps.
        coupling_electrode_port_length: length of each electrode's lead from
            the U to its port, in µm.
        junction_width: width of the junction's fingers, in µm.
        junction_length: length of the junction's fingers, in µm.
        junction_arm_width: width of the two M1 arms, in µm. Each arm has a
            round head on its junction contact and runs this far into its
            metal.
        bump_ring_offset: clearance from the port square to the bumps'
            footprints, in µm. A footprint is the larger square of a bump,
            or its indium square without the under-bump pad.
        bump_ring_count_per_side: bumps on each side of the ring: 0 (no ring)
            or an even number, at least 2, spread evenly along the side. The
            ring's half side, from the origin to the bump centres, divided by
            this count must exceed the footprint, so the bumps stay apart,
            also around the corners.
        indium_bump_size: side of each square indium bump, in µm.
        under_bump_size: side of each square under-bump pad, in µm.
        include_under_bump: draw the under-bump pads.
        q_chip_draw_layer, q_chip_etch_layer, q_chip_ground_mask_layer: layers
            of the Q-chip metal, the derived etch (ground mask minus metal) and
            the ground mask.
        junction_draw_layer, junction_sim_port_layer: layers of the junction's
            fingers and of its simulation sheet.
        indium_bump_layer, under_bump_layer: layers of the bumps.
        c_chip_ground_mask_layer: layer of the C-chip ground opening.
        curve_sampling: how the arm heads and bumps are sampled,
            ``"fabrication"``, ``"simulation"`` or ``(points per circle, max
            sagitta in µm)``.

    Supported range: every length is finite, at least 2 grid steps (2 nm, the
    smallest drawn size) and a whole number of grid steps (1 nm), with the
    limits above, and a ground strip beside the electrodes
    (``coupling_electrode_to_qubit_distance - qubit_gap``, when positive) is at
    least 2 nm too. The junction is not placed by a
    parameter: its lumped port sits at the middle of the lower gap, midway
    between the west electrode's legs and the vertical bar. Settings that
    leave it no room there, so that an arm touches an electrode or the ground
    arm ends in a gap or on an enclosed ground island, are refused. Anything
    else raises ``ValueError``. The arm heads keep chords of at least 2√2 nm,
    so a ``junction_arm_width`` below about 0.23 µm draws them with fewer than
    256 points per circle (#117).

    Returns:
        The qubit. Ports: ``o1`` (north, facing 90°), ``o2`` (east, 0°),
        ``o3`` (south, 270°) and ``o4`` (west, 180°) on the ends of the
        electrodes' leads, as wide as an electrode; ``o_junction_lumped`` on
        the junction's simulation sheet; one Net port per declared conductor.
        Instances: ``bump_000`` onward, one per bump.

    Raises:
        ValueError: a setting outside the supported range above.

    Source: S. Kosen et al., "Signal Crosstalk in a Flip-Chip Quantum
    Processor," PRX Quantum 5, 030350 (2024),
    https://doi.org/10.1103/PRXQuantum.5.030350. The published work is available
    under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/), which
    requires attribution and identification of changes. This cell is an
    independent parametric adaptation, not an author-supplied mask or an
    endorsed implementation. Its defaults are public simulation-informed
    preview values, not paper-mask dimensions.
    """

    # --- Supported scope: the inputs the construction can draw
    for name, value in (
        ("qubit_pad_length", qubit_pad_length),
        ("qubit_pad_width", qubit_pad_width),
        ("qubit_gap", qubit_gap),
        ("coupling_electrode_to_qubit_distance", coupling_electrode_to_qubit_distance),
        ("coupling_electrode_gap", coupling_electrode_gap),
        ("coupling_electrode_insertion_length", coupling_electrode_insertion_length),
        ("coupling_electrode_width", coupling_electrode_width),
        ("coupling_electrode_port_length", coupling_electrode_port_length),
        ("junction_width", junction_width),
        ("junction_length", junction_length),
        ("junction_arm_width", junction_arm_width),
        ("bump_ring_offset", bump_ring_offset),
        ("indium_bump_size", indium_bump_size),
        ("under_bump_size", under_bump_size),
    ):
        check_finite_positive(name, value, drawn=True)
        require_on_grid(name, value)
    # The cross and each lead are centred on an axis, so their widths split
    # into two halves on the grid only when they are even.
    for name, value in (
        ("qubit_pad_length", qubit_pad_length),
        ("qubit_pad_width", qubit_pad_width),
        ("coupling_electrode_width", coupling_electrode_width),
    ):
        if gf.kcl.to_dbu(value) % 2:
            raise ValueError(
                f"{name} must be an even number of grid steps ({gf.kcl.dbu} um), got {value!r} um."
            )
    if isinstance(bump_ring_count_per_side, bool) or not isinstance(bump_ring_count_per_side, int):
        raise ValueError("bump_ring_count_per_side must be an integer.")
    if bump_ring_count_per_side < 0:
        raise ValueError("bump_ring_count_per_side must be non-negative.")
    if bump_ring_count_per_side % 2:
        raise ValueError("bump_ring_count_per_side must be 0 or an even integer of at least two.")
    if qubit_pad_length <= qubit_pad_width:
        raise ValueError("qubit_pad_length must exceed qubit_pad_width.")
    # Past qubit_gap, a ground strip as wide as the difference lies between the
    # cross's clearance and each electrode's; it is a drawn width as well.
    ground_strip_width = round(coupling_electrode_to_qubit_distance - qubit_gap, 9)
    if ground_strip_width > 0:
        check_finite_positive(
            "coupling_electrode_to_qubit_distance - qubit_gap", ground_strip_width, drawn=True
        )
    if coupling_electrode_insertion_length >= (
        (qubit_pad_length - qubit_pad_width) / 2
        - coupling_electrode_to_qubit_distance
        - coupling_electrode_width
    ):
        raise ValueError(
            "coupling_electrode_insertion_length leaves insufficient corner clearance."
        )
    # Half the side of the square the four ports sit on.
    outer_edge = (
        qubit_pad_length / 2
        + coupling_electrode_to_qubit_distance
        + coupling_electrode_width
        + coupling_electrode_port_length
    )
    bump_footprint_size = (
        max(indium_bump_size, under_bump_size) if include_under_bump else indium_bump_size
    )
    bump_center_offset = outer_edge + bump_ring_offset + bump_footprint_size / 2
    if (
        bump_ring_count_per_side
        and bump_center_offset / bump_ring_count_per_side <= bump_footprint_size
    ):
        raise ValueError("bump ring is too dense for its offset and bump footprint.")

    c = gf.Component()

    # --- Xmon cross: two equal bars crossed at the origin, and their clearance
    half_pad_length = qubit_pad_length / 2
    half_pad_width = qubit_pad_width / 2
    for size in ((qubit_pad_length, qubit_pad_width), (qubit_pad_width, qubit_pad_length)):
        c << gf.components.rectangle(size=size, layer=q_chip_draw_layer, centered=True)
    for size in (
        (qubit_pad_length + 2 * qubit_gap, qubit_pad_width + 2 * qubit_gap),
        (qubit_pad_width + 2 * qubit_gap, qubit_pad_length + 2 * qubit_gap),
    ):
        c << gf.components.rectangle(size=size, layer=q_chip_ground_mask_layer, centered=True)

    # --- Coupling electrodes. One is drawn facing north in its own frame, a U
    # around the end of the vertical bar with a lead up to its port, and merged
    # there (R4); a quarter turn about the origin puts it on each side. Each
    # part is a box from its corners, so every edge lies where these lengths
    # put it.
    inner_x = half_pad_width + coupling_electrode_to_qubit_distance
    outer_x = inner_x + coupling_electrode_width
    bar_y = half_pad_length + coupling_electrode_to_qubit_distance
    bar_top = bar_y + coupling_electrode_width
    leg_y = half_pad_length - coupling_electrode_insertion_length
    half_lead = coupling_electrode_width / 2
    gap = coupling_electrode_gap
    electrode_parts = gf.Component()
    # Metal, as (left, bottom, right, top): the bar, the two legs and the lead.
    for box in (
        (-outer_x, bar_y, outer_x, bar_top),
        (-outer_x, leg_y, -inner_x, bar_top),
        (inner_x, leg_y, outer_x, bar_top),
        (-half_lead, bar_top, half_lead, outer_edge),
    ):
        electrode_parts.add_polygon(gf.kdb.DPolygon(gf.kdb.DBox(*box)), layer=q_chip_draw_layer)
    # Mask: only the outside of the U and the lead's sides. The cross's
    # clearance owns the opening of the U.
    for box in (
        (-outer_x - gap, bar_y, outer_x + gap, bar_top + gap),
        (-outer_x - gap, leg_y - gap, -inner_x, bar_top + gap),
        (inner_x, leg_y - gap, outer_x + gap, bar_top + gap),
        (-half_lead - gap, bar_top, half_lead + gap, outer_edge),
    ):
        electrode_parts.add_polygon(
            gf.kdb.DPolygon(gf.kdb.DBox(*box)), layer=q_chip_ground_mask_layer
        )
    electrode = merge_component_layers(
        [electrode_parts], layers=(q_chip_draw_layer, q_chip_ground_mask_layer)
    )
    electrode.add_port(
        name="o1",
        center=(0, outer_edge),
        width=coupling_electrode_width,
        orientation=90,
        layer=q_chip_draw_layer,
        port_type="electrical",
    )
    for name, angle in (("o1", 0), ("o2", -90), ("o3", 180), ("o4", 90)):
        electrode_ref = c << electrode
        electrode_ref.rotate(angle)
        c.add_port(name=name, port=electrode_ref.ports["o1"])

    # --- Junction, in the lower gap of the horizontal bar, midway between the
    # west electrode's legs and the vertical bar
    left_inner_segment_start = -half_pad_length + coupling_electrode_insertion_length
    central_cross_edge = -half_pad_width
    pad_lower_edge = -half_pad_width
    outer_gap_lower_edge = pad_lower_edge - qubit_gap
    junction_lumped_center = (
        (left_inner_segment_start + central_cross_edge) / 2,
        (pad_lower_edge + outer_gap_lower_edge) / 2,
    )
    junction = manhattan_style_junction(
        width=junction_width,
        length=junction_length,
        open_side="left-bottom",
        draw_layer=junction_draw_layer,
        sim_port_layer=junction_sim_port_layer,
        curve_sampling=curve_sampling,
    )
    # Each arm starts on one of the junction's contacts, so both contacts must
    # lie in the gap.
    contact_span = abs(junction.ports["o_arm2"].dcenter[1] - junction.ports["o_arm1"].dcenter[1])
    if qubit_gap < contact_span:
        raise ValueError(
            f"qubit_gap must be at least the junction's {contact_span:g} um contact span, "
            "so each arm starts in the gap."
        )
    junction_ref = c << junction
    # The junction cell has its pad contact o_arm2 below and right of its
    # centre. Mirrored across the x axis (y = 0) it lies above and right,
    # toward the pad, and o_arm1 below and left, toward the ground; the move
    # then puts the lumped port at the junction's centre.
    junction_ref.dmirror_y(0)
    junction_ref.dmove(
        (
            junction_lumped_center[0] - junction_ref.ports["o_junction_lumped"].center[0],
            junction_lumped_center[1] - junction_ref.ports["o_junction_lumped"].center[1],
        )
    )
    c.add_port(name="o_junction_lumped", port=junction_ref.ports["o_junction_lumped"])

    # --- Junction arms: the pad arm up into the horizontal bar, the ground arm
    # down past the gap into the ground. Each has a round head on its contact;
    # the circle's vertices at 0° and 180° are the arm's corners there.
    up_arm_start = junction_ref.ports["o_arm2"].center
    up_arm_head = c << curves.circle(
        radius=junction_arm_width / 2,
        layer=q_chip_draw_layer,
        sampling=curve_sampling,
    )
    up_arm_head.dmove(up_arm_start)
    up_arm_end = pad_lower_edge + junction_arm_width
    c.add_polygon(
        [
            (up_arm_start[0] - junction_arm_width / 2, up_arm_start[1]),
            (up_arm_start[0] + junction_arm_width / 2, up_arm_start[1]),
            (up_arm_start[0] + junction_arm_width / 2, up_arm_end),
            (up_arm_start[0] - junction_arm_width / 2, up_arm_end),
        ],
        layer=q_chip_draw_layer,
    )
    lower_arm_start = junction_ref.ports["o_arm1"].center
    lower_arm_head = c << curves.circle(
        radius=junction_arm_width / 2,
        layer=q_chip_draw_layer,
        sampling=curve_sampling,
    )
    lower_arm_head.dmove(lower_arm_start)
    lower_arm_end = outer_gap_lower_edge - junction_arm_width
    c.add_polygon(
        [
            (lower_arm_start[0] - junction_arm_width / 2, lower_arm_end),
            (lower_arm_start[0] + junction_arm_width / 2, lower_arm_end),
            (lower_arm_start[0] + junction_arm_width / 2, lower_arm_start[1]),
            (lower_arm_start[0] - junction_arm_width / 2, lower_arm_start[1]),
        ],
        layer=q_chip_draw_layer,
    )
    # The cross with its pad arm, the four electrodes and the ground arm are
    # six conductors, and the ground arm ends on the ground outside every
    # clearance, not on an island the clearances enclose (their hulls).
    # Otherwise the junction is shorted or open.
    ground_arm_end = gf.kdb.Region(
        gf.kdb.DBox(
            lower_arm_start[0] - junction_arm_width / 2,
            lower_arm_end,
            lower_arm_start[0] + junction_arm_width / 2,
            outer_gap_lower_edge,
        ).to_itype(gf.kcl.dbu)
    )
    if (
        c.get_region(q_chip_draw_layer, merge=True).count() != 6
        or not (
            ground_arm_end & c.get_region(q_chip_ground_mask_layer, merge=True).hulls()
        ).is_empty()
    ):
        raise ValueError(
            "the junction's arms must reach the pad and the ground without touching an "
            "electrode or ending in a gap or on an enclosed ground island; these settings "
            "leave the junction no room between the west electrode's legs and the vertical bar."
        )

    # --- Q-chip etch: the ground mask minus the metal
    c = add_etch_for_component(
        component=c,
        draw_layer=q_chip_draw_layer,
        mask_layer=q_chip_ground_mask_layer,
        etch_layer=q_chip_etch_layer,
    )

    # --- C-chip ground opening over the port square
    d0_ground_opening_side = 2 * outer_edge
    c << gf.components.rectangle(
        size=(d0_ground_opening_side, d0_ground_opening_side),
        layer=c_chip_ground_mask_layer,
        centered=True,
    )

    # --- Indium bump ring: the same count on each side, spread evenly
    bump_instance_names: list[str] = []
    if bump_ring_count_per_side:
        bump = indium_bump(
            indium_bump_size=indium_bump_size,
            under_bump_size=under_bump_size,
            indium_bump_layer=indium_bump_layer,
            under_bump_layer=under_bump_layer,
            include_under_bump=include_under_bump,
            curve_sampling=curve_sampling,
        )
        side_positions = tuple(
            bump_center_offset * (-1 + (2 * index + 1) / bump_ring_count_per_side)
            for index in range(bump_ring_count_per_side)
        )
        for coordinate in side_positions:
            for center in (
                (coordinate, bump_center_offset),
                (bump_center_offset, coordinate),
                (coordinate, -bump_center_offset),
                (-bump_center_offset, coordinate),
            ):
                bump_ref = c << bump
                bump_ref.dmove(center)
                bump_ref.name = f"bump_{len(bump_instance_names):03d}"
                bump_instance_names.append(bump_ref.name)

    # --- Annotation: what the drawing is. The paper provenance is kept on the
    # exported component as well as in the docstring, so downstream
    # GDSFactory consumers do not lose the attribution.
    topology_suffix = "and bump ring" if bump_ring_count_per_side else "without a bump ring"
    c.info["topology"] = (
        "D1 Xmon cross with four independent D1 qubit-coupling electrodes, "
        f"one Manhattan junction, {topology_suffix}"
    )
    c.info["source_doi"] = "10.1103/PRXQuantum.5.030350"
    c.info["source_license"] = "CC BY 4.0"
    c.info["source_license_url"] = "https://creativecommons.org/licenses/by/4.0/"
    c.info["source_attribution"] = (
        "Independent parametric adaptation from Kosen et al.; "
        "not an author-supplied mask or endorsed implementation."
    )
    c.info["preview_default_provenance"] = (
        "Public simulation-informed preview defaults; not paper mask authority."
    )
    c.info["d0_top_ground_opening_side_um"] = float(d0_ground_opening_side)
    c.info["paper_reported_die_gap_um"] = 8.0
    c.info["pdk_nominal_d0_d1_metal_face_gap_um"] = float(D0_D1_METAL_FACE_GAP_UM)
    c.info["paper_reported_indium_precompression_diameter_um"] = 25.0
    c.info["instantiated_indium_bump_size_um"] = float(indium_bump_size)
    c.info["instantiated_under_bump_size_um"] = float(under_bump_size)
    c.info["bump_count"] = 4 * bump_ring_count_per_side
    c.info["bump_instance_names"] = tuple(bump_instance_names)
    c.info["junction_topology"] = "single fixed-frequency lower-left Manhattan junction"
    c.info["junction_lumped_center_um"] = tuple(float(value) for value in junction_lumped_center)
    c.info["junction_width_um"] = float(junction_width)
    c.info["junction_length_um"] = float(junction_length)
    c.info["junction_arm_width_um"] = float(junction_arm_width)
    c.info["junction_lumped_port_name"] = "o_junction_lumped"
    c.info["projected_q_chip_ground_between_pad_and_electrode_um"] = max(
        coupling_electrode_to_qubit_distance - qubit_gap, 0.0
    )
    c.info["ordered_port_names"] = ("o1", "o2", "o3", "o4", "o_junction_lumped")
    c.info["port_orientations_deg"] = {
        "o1": 90,
        "o2": 0,
        "o3": 270,
        "o4": 180,
        "o_junction_lumped": float(c.ports["o_junction_lumped"].orientation),
    }
    c.info["layers"] = {
        "q_chip_draw": tuple(int(value) for value in q_chip_draw_layer),
        "q_chip_etch": tuple(int(value) for value in q_chip_etch_layer),
        "q_chip_ground_mask": tuple(int(value) for value in q_chip_ground_mask_layer),
        "c_chip_ground_mask": tuple(int(value) for value in c_chip_ground_mask_layer),
        "junction_draw": tuple(int(value) for value in junction_draw_layer),
        "junction_sim_port": tuple(int(value) for value in junction_sim_port_layer),
    }

    # SCGSim selects the connected metal at each selector point: the cross at
    # the origin, each electrode half a port width back from its port into its
    # lead, and the ground arm halfway along its length. Local Entity
    # identities and the junction source stay independent of final Nets;
    # material, host-volume and 3D-integration facts stay in the PDK stack.
    coupler_selectors = [
        (
            f"D1_COUPLER_{index}",
            polar_point(
                -float(c.ports[port_name].width) / 2,
                float(c.ports[port_name].orientation),
                (float(c.ports[port_name].center[0]), float(c.ports[port_name].center[1])),
            ),
            f"authored component port {port_name}",
        )
        for index, port_name in enumerate(("o1", "o2", "o3", "o4"), 1)
    ]
    c.info["component_semantics"] = {
        "schema_version": 2,
        "conductor_regions": [
            conductor_region(
                semantic_id,
                "D1_BOTTOM_M1",
                q_chip_draw_layer,
                point,
                metadata={"source_selector": source},
            )
            for semantic_id, point, source in [
                ("D1_XMON_PAD", (0.0, 0.0), "public topology anchor (0, 0)"),
                *coupler_selectors,
            ]
        ],
        "ground_plane_contributions": [
            {
                "local_id": "D1_JUNCTION_GROUND_ARM",
                "plane_id": "D1_BOTTOM_GROUND_PLANE",
                "level": "D1_BOTTOM_M1",
                "layer": tuple(int(value) for value in q_chip_draw_layer),
                "selector_point_um": (
                    float(lower_arm_start[0]),
                    float((lower_arm_start[1] + lower_arm_end) / 2),
                ),
            }
        ],
        "ports": [
            {
                "name": "o_junction_lumped",
                "layer": tuple(int(value) for value in junction_sim_port_layer),
                "target_layer": "D1_BOTTOM_M1",
            }
        ],
        "metadata": {
            "component_contract": "kosen2024_flip_chip_xmon_qubit public zero-argument cell",
        },
    }
    add_net_ports(c)
    curves.record_sampling(c, curve_sampling)
    return c


__all__ = ["kosen2024_flip_chip_xmon_qubit"]


if __name__ == "__main__":
    # Imported here so importing a cell module loads neither the preview nor the check.
    from orcapen_sc_pdk.checks import check_simulation_drc
    from orcapen_sc_pdk.pdk import activate
    from orcapen_sc_pdk.preview import show

    RUN_SIMULATION_DRC = False

    activate()
    # SCGSim takes the junction's ground arm only into a parent's die-face ground planes.
    component = gf.container(
        kosen2024_flip_chip_xmon_qubit(),
        function=author_common_flip_chip_ground_planes,
        copy_ports=False,
    )
    show(component)
    if RUN_SIMULATION_DRC:
        check_simulation_drc(component)
