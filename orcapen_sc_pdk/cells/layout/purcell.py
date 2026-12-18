"""A readout resonator with its individual Purcell filter, coupled along one MTL section.

Both resonators are CPW (coplanar waveguide) lines. They run side by side
along one coupled MTL (multi-conductor transmission line) section; from its
ends four arms run through caller-given waypoints to caller-given anchors,
each tuned to its requested length. The filter reaches the feedline through an
interdigital capacitor (IDC). This module owns that cell only: the MTL
section, the IDC and the open end are shared cells and helpers.
"""

from __future__ import annotations

import math
from functools import partial

import gdsfactory as gf
from gdsfactory.typings import CrossSectionSpec, Layer

import orcapen_sc_pdk.curve_sampling as curves
from orcapen_sc_pdk.cells.layout.primitives import bend_circular
from orcapen_sc_pdk.helpers.layout import add_cpw_open_end, check_finite_positive, require_on_grid
from orcapen_sc_pdk.tech import CPW_ETCH_POS, CPW_GROUND_MASK, LAYER, route_bundle_cpw


@gf.cell(tags=["layout", "resonator", "intrinsic_purcell"])
def capacitive_coupling_intrinsic_individual_purcell_filter_readout_resonators(
    readout_open_length: float = 2539.512,
    shared_short_length: float = 2270.303,
    coupled_length: float = 311.257,
    filter_open_length: float = 2319.36,
    cpw_radius: float = 100.0,
    single_cpw_xs: CrossSectionSpec = "cpw_6_7_6",
    coupled_cpw_xs: CrossSectionSpec = "coupled_cpw_w7_s6_d3",
    # Layers
    draw_layer: Layer = LAYER.D0_TOP_M1_DRAW,
    etch_layer: Layer = LAYER.D0_TOP_M1_ETCH,
    ground_mask_layer: Layer = LAYER.D0_TOP_GROUND_MASK,
    idc_finger_length: float = 59.925,
    mtl_center: tuple[float, float] = (0.0, 0.0),
    mtl_orientation: float = 0.0,
    filter_open_anchor: tuple[float, float, float] = (-355.628, -1011.0, 270.0),
    filter_open_waypoints: tuple[tuple[float, float], ...] = (
        (-255.628, -11.0),
        (-355.628, -11.0),
        (-355.628, -411.0),
        (-1022.608, -411.0),
        (-1022.608, -811.0),
        (-355.628, -811.0),
        (-355.628, -911.0),
    ),
    readout_open_anchor: tuple[float, float, float] = (-355.628, 1011.0, 90.0),
    readout_open_waypoints: tuple[tuple[float, float], ...] = (
        (-255.628, 11.0),
        (-355.628, 11.0),
        (-355.628, 411.0),
        (-1132.684, 411.0),
        (-1132.684, 811.0),
        (-355.628, 811.0),
        (-355.628, 911.0),
    ),
    readout_short_anchor: tuple[float, float, float] = (2022.771, 500.0, 0.0),
    readout_short_waypoints: tuple[tuple[float, float], ...] = (
        (255.628, 11.0),
        (355.628, 11.0),
        (355.628, 500.0),
        (1922.771, 500.0),
    ),
    filter_short_anchor: tuple[float, float, float] = (2022.771, -500.0, 0.0),
    filter_short_waypoints: tuple[tuple[float, float], ...] = (
        (255.628, -11.0),
        (355.628, -11.0),
        (355.628, -500.0),
        (1922.771, -500.0),
    ),
    curve_sampling: curves.CurveSampling = curves.FABRICATION,
) -> gf.Component:
    """Return a readout resonator and its individual Purcell filter, coupled along one MTL section.

    Each resonator is a CPW line open at one end and shorted to ground at
    the other. Over ``coupled_length`` the two run side by side as the traces
    of one coupled MTL section, which couples them; at mtl_orientation 0 it
    runs along +x with the readout trace ``r`` above the filter trace ``p``.
    From the section's left (``o1``) ends the two open arms run to their
    anchors: the readout arm ends in an open end, the filter arm in an IDC
    whose far terminal is the feedline port. From the right (``o2``) ends the
    two short arms run to their anchors, where the CPW gap stops and the
    centre conductor meets the ground. The defaults are a public preview.

    Each arm is routed through its waypoints with bends of radius
    ``cpw_radius`` and must come within 1 nm (one grid step) of its length,
    counted as the sum of the nominal centreline lengths of its straights and
    bends. A route through the waypoints that is more than 1 nm too long
    raises ``ValueError``. One that is more than 1 nm too short gets one
    rectangular dogleg in the longest axis-aligned waypoint segment of at
    least ``6 * cpw_radius``, bulging away from the MTL section and leaving
    ``2 * cpw_radius`` of the segment straight at each end. A dogleg of height
    ``h`` adds ``2 * h - (8 - 2 * pi) * cpw_radius``, and ``h`` is at least
    ``2 * cpw_radius``, so the missing length must be at least
    ``(2 * pi - 4) * cpw_radius``, about 228 µm at the default radius.

    Supported range: every length is finite, positive and a whole number of
    grid steps (1 nm); every anchor and waypoint coordinate and
    ``mtl_center`` is on the grid; ``mtl_orientation`` and every anchor
    orientation is a multiple of 90°; each arm has at least one waypoint; no
    arm is more than 1 nm shorter than its route through its waypoints, and a
    longer one has room for the dogleg above. The cell does not check that the
    arms and doglegs keep clear of each other; a collision raises in the
    router.

    Parameters
    ----------
    readout_open_length
        Length of the readout resonator's open arm, from the MTL section's
        ``r_o1`` end to ``readout_open_anchor``, in µm.
    shared_short_length
        Length of each short arm, readout and filter alike, from the MTL
        section's ``o2`` end to its short anchor, in µm.
    coupled_length
        Length of the coupled MTL section, in µm. An odd number of grid steps
        cannot be centred on ``mtl_center``; the section then sits half a step
        towards its ``o1`` end.
    filter_open_length
        Length of the filter's open arm, from the MTL section's ``p_o1`` end
        to the IDC input at ``filter_open_anchor``, in µm.
    cpw_radius
        Bend radius of every arm, in µm.
    single_cpw_xs
        CPW cross-section of the arms, the IDC terminals and the open end. Its
        ETCH and GROUND_MASK sections must lie on ``etch_layer`` and
        ``ground_mask_layer``.
    coupled_cpw_xs
        Two-trace cross-section of the coupled MTL section; the cell names its
        traces ``p`` (filter) and ``r`` (readout).
    draw_layer, etch_layer, ground_mask_layer
        Layers of the metal, the etch and the ground mask.
    idc_finger_length
        Finger length of the IDC, in µm.
    mtl_center
        Centre ``(x, y)`` of the coupled MTL section, in µm.
    mtl_orientation
        Turn of the coupled MTL section about its centre, in degrees.
    filter_open_anchor, readout_open_anchor, readout_short_anchor, filter_short_anchor
        ``(x, y, orientation)`` of the end of each arm: the point in µm and the
        direction in degrees the arm points as it arrives. The readout open
        end and the IDC continue from their anchor in that direction.
    filter_open_waypoints, readout_open_waypoints, readout_short_waypoints, filter_short_waypoints
        ``(x, y)`` points in µm that each arm's centreline passes through, in
        order from the MTL section to the anchor.
    curve_sampling
        Sampling of the bends and the IDC: ``"fabrication"``,
        ``"simulation"`` or ``(points per circle, max sagitta in µm)``.

    Returns
    -------
    gf.Component
        The cell, with two ports:

        - ``o_readout_open``: the outer edge of the readout open end, facing
          along ``readout_open_anchor``, on the ETCH layer and as wide as the
          CPW centre plus both gaps.
        - ``o_feedline_coupling``: the IDC output terminal, facing along
          ``filter_open_anchor``, on the metal layer and as wide as the CPW
          centre. The feedline connects here.

        ``info`` holds the lengths, the layers and ``path_geometry``: the
        requested anchors and waypoints, the placed MTL section and, per arm,
        the requested and realized lengths, the routed waypoints and
        backbone, and the dogleg tuning.

    Raises
    ------
    ValueError
        An input outside the supported range, a cross-section whose layers
        differ from the layer arguments, or an arm that cannot be tuned to its
        length.
    """

    # Input checks
    for name, value in (
        ("readout_open_length", readout_open_length),
        ("shared_short_length", shared_short_length),
        ("coupled_length", coupled_length),
        ("filter_open_length", filter_open_length),
        ("idc_finger_length", idc_finger_length),
        ("cpw_radius", cpw_radius),
    ):
        check_finite_positive(name, value)
        require_on_grid(name, value)
    _check_placement(
        mtl_center,
        mtl_orientation,
        anchors={
            "filter_open_anchor": filter_open_anchor,
            "readout_open_anchor": readout_open_anchor,
            "readout_short_anchor": readout_short_anchor,
            "filter_short_anchor": filter_short_anchor,
        },
        waypoints={
            "filter_open_waypoints": filter_open_waypoints,
            "readout_open_waypoints": readout_open_waypoints,
            "readout_short_waypoints": readout_short_waypoints,
            "filter_short_waypoints": filter_short_waypoints,
        },
    )
    single_xs = gf.get_cross_section(
        single_cpw_xs,
        draw_layer=draw_layer,
        etch_layer=etch_layer,
        ground_mask_layer=ground_mask_layer,
        radius=cpw_radius,
    )
    coupled_xs = gf.get_cross_section(
        coupled_cpw_xs,
        trace_names=("p", "r"),
        draw_layer=draw_layer,
        etch_layer=etch_layer,
        ground_mask_layer=ground_mask_layer,
        radius=cpw_radius,
    )
    _require_cross_section_layers(single_xs, etch_layer, ground_mask_layer)

    # Orientations are compared and recorded in [0, 360).
    mtl_orientation %= 360
    filter_open_anchor, readout_open_anchor, readout_short_anchor, filter_short_anchor = (
        (x, y, orientation % 360)
        for x, y, orientation in (
            filter_open_anchor,
            readout_open_anchor,
            readout_short_anchor,
            filter_short_anchor,
        )
    )
    dbu = gf.kcl.dbu
    c = gf.Component()
    # A port at an anchor, as wide as the CPW centre. An arm arrives there
    # facing back along the anchor's direction; the termination of an open arm
    # leaves facing along it.
    anchor_port = partial(
        gf.Port, width=float(single_xs.width), layer=draw_layer, port_type="optical"
    )
    route_arm = partial(
        _route_arm_with_length,
        c,
        mtl_center=mtl_center,
        cpw_radius=cpw_radius,
        route_cross_section=single_xs,
        curve_sampling=curve_sampling,
    )

    # Coupled MTL section. Centred on the origin, it turns about its own
    # centre (R7) and then moves to mtl_center.
    coupled = c << gf.get_component(
        "n_trace_mtl_section",
        length=coupled_length,
        cross_section=coupled_xs,
        curve_sampling=curve_sampling,
    )
    coupled.dmovex(-((gf.kcl.to_dbu(coupled_length) + 1) // 2) * dbu)
    coupled.drotate(mtl_orientation)
    coupled.dmove(mtl_center)

    # Short arms, from the section's o2 ends
    readout_short_info = route_arm(
        start_port=coupled.ports["r_o2"],
        end_port=anchor_port(
            name="o_readout_short_target",
            center=readout_short_anchor[:2],
            orientation=(readout_short_anchor[2] + 180) % 360,
        ),
        requested_length_um=shared_short_length,
        supplied_waypoints=readout_short_waypoints,
    )
    filter_short_info = route_arm(
        start_port=coupled.ports["p_o2"],
        end_port=anchor_port(
            name="o_filter_short_target",
            center=filter_short_anchor[:2],
            orientation=(filter_short_anchor[2] + 180) % 360,
        ),
        requested_length_um=shared_short_length,
        supplied_waypoints=filter_short_waypoints,
    )

    # IDC at the filter's open anchor, its input facing back along the arm
    capacitor = c << gf.get_component(
        "interdigital_capacitor",
        finger_length=idc_finger_length,
        cpw_xs=single_cpw_xs,
        draw_layer=draw_layer,
        etch_layer=etch_layer,
        ground_mask_layer=ground_mask_layer,
        curve_sampling=curve_sampling,
    )
    capacitor.connect(
        "o_capacitor_in",
        anchor_port(
            name="o_filter_open_anchor",
            center=filter_open_anchor[:2],
            orientation=filter_open_anchor[2],
        ),
    )

    # Open arms, from the section's o1 ends
    filter_open_info = route_arm(
        start_port=coupled.ports["p_o1"],
        end_port=capacitor.ports["o_capacitor_in"],
        requested_length_um=filter_open_length,
        supplied_waypoints=filter_open_waypoints,
    )
    readout_open_info = route_arm(
        start_port=coupled.ports["r_o1"],
        end_port=anchor_port(
            name="o_readout_open_target",
            center=readout_open_anchor[:2],
            orientation=(readout_open_anchor[2] + 180) % 360,
        ),
        requested_length_um=readout_open_length,
        supplied_waypoints=readout_open_waypoints,
    )

    # Readout open end
    readout_open_end = add_cpw_open_end(
        c,
        anchor_port(
            name="o_readout_open_cap_anchor",
            center=readout_open_anchor[:2],
            orientation=readout_open_anchor[2],
        ),
        single_xs,
    )

    # Ports
    c.add_port(port=readout_open_end, name="o_readout_open")
    c.add_port(port=capacitor.ports["o_capacitor_out"], name="o_feedline_coupling")

    # Info
    c.info["topology"] = (
        "capacitive_coupling_intrinsic_individual_purcell_filter_readout_resonators"
    )
    c.info["readout_open_length_um"] = float(readout_open_length)
    c.info["shared_short_length_um"] = float(shared_short_length)
    c.info["coupled_length_um"] = float(coupled_length)
    c.info["filter_open_length_um"] = float(filter_open_length)
    c.info["idc_finger_length_um"] = float(idc_finger_length)
    c.info["cpw_radius_um"] = float(cpw_radius)
    c.info["ordered_port_names"] = ("o_readout_open", "o_feedline_coupling")
    c.info["draw_layer"] = tuple(int(value) for value in single_xs["cpw_draw"].layer)
    c.info["etch_layer"] = tuple(int(value) for value in single_xs[CPW_ETCH_POS].layer)
    c.info["ground_mask_layer"] = tuple(int(value) for value in single_xs[CPW_GROUND_MASK].layer)
    c.info["ground_mask_width"] = float(single_xs[CPW_GROUND_MASK].width)
    c.info["readout_trace"] = "r"
    c.info["filter_trace"] = "p"
    c.info["short_termination"] = "cpw_gap_stop"
    c.info["filter_capacitor_instance"] = "interdigital_capacitor"
    mtl_ports = {name: coupled.ports[name] for name in ("r_o1", "r_o2", "p_o1", "p_o2")}
    c.info["path_geometry"] = {
        "requested": {
            "anchors": {
                "mtl_center": tuple(mtl_center),
                "mtl_orientation": float(mtl_orientation),
                "filter_open_anchor": filter_open_anchor,
                "readout_open_anchor": readout_open_anchor,
                "readout_short_anchor": readout_short_anchor,
                "filter_short_anchor": filter_short_anchor,
            },
            "waypoints": {
                "filter_open_waypoints": filter_open_waypoints,
                "readout_open_waypoints": readout_open_waypoints,
                "readout_short_waypoints": readout_short_waypoints,
                "filter_short_waypoints": filter_short_waypoints,
            },
        },
        "mtl_instance": {
            "length_um": coupled_length,
            "orientation_deg": float(mtl_orientation),
            "requested_center_um": tuple(mtl_center),
            "actual_center_um": (
                0.25 * sum(float(port.x) for port in mtl_ports.values()),
                0.25 * sum(float(port.y) for port in mtl_ports.values()),
            ),
            "port_span_um": {
                f"{trace}_span_um": math.dist(
                    mtl_ports[f"{trace}_o1"].center, mtl_ports[f"{trace}_o2"].center
                )
                for trace in ("r", "p")
            },
            "ports": {
                name: {
                    "center_um": tuple(port.center),
                    "orientation_deg": float(port.orientation),
                }
                for name, port in mtl_ports.items()
            },
        },
        "readout_short": readout_short_info,
        "filter_short": filter_short_info,
        "readout_open": {
            **readout_open_info,
            "cap_outer_port": {
                "name": str(readout_open_end.name),
                "orientation": float(readout_open_end.orientation),
                "center_um": tuple(readout_open_end.center),
            },
        },
        "filter_open": filter_open_info,
        "idc_outer_port": {
            "name": "o_feedline_coupling",
            "orientation": float(capacitor.ports["o_capacitor_out"].orientation),
            "center_um": tuple(capacitor.ports["o_capacitor_out"].center),
        },
        "idc_input_port": {
            "name": str(capacitor.ports["o_capacitor_in"].name),
            "orientation": float(capacitor.ports["o_capacitor_in"].orientation),
            "center_um": tuple(capacitor.ports["o_capacitor_in"].center),
        },
    }
    pair_bbox = c.bbox()
    c.info["pair_bbox_um"] = {
        "width": float(pair_bbox.width()),
        "height": float(pair_bbox.height()),
    }
    curves.record_sampling(c, curve_sampling)
    return c


def _check_placement(
    mtl_center: tuple[float, float],
    mtl_orientation: float,
    anchors: dict[str, tuple[float, float, float]],
    waypoints: dict[str, tuple[tuple[float, float], ...]],
) -> None:
    """Refuse an off-grid point, a turn that is not a multiple of 90° or an arm without waypoints.

    Each error names the parameter, and for a point its index and coordinate
    (R16).
    """

    points = {"mtl_center": mtl_center}
    points.update({name: anchor[:2] for name, anchor in anchors.items()})
    for name, arm_waypoints in waypoints.items():
        if not arm_waypoints:
            raise ValueError(f"{name} must hold at least one (x, y) point.")
        points.update({f"{name}[{index}]": point for index, point in enumerate(arm_waypoints)})
    for name, (x, y) in points.items():
        require_on_grid(f"{name}[0]", x)
        require_on_grid(f"{name}[1]", y)

    orientations = {"mtl_orientation": mtl_orientation}
    orientations.update({f"{name}[2]": anchor[2] for name, anchor in anchors.items()})
    for name, orientation in orientations.items():
        if orientation % 90 != 0:
            raise ValueError(
                f"{name} must be a multiple of 90 degrees (0, 90, 180 or 270), got {orientation!r}."
            )


def _require_cross_section_layers(
    cross_section: gf.CrossSection,
    etch_layer: Layer,
    ground_mask_layer: Layer,
) -> None:
    """Refuse a cross-section whose ETCH or GROUND_MASK layer differs from the arguments.

    The CPW line follows the cross-section while the open-end termination follows
    its sections too, so a mismatch would split one cell over two layer sets.
    """

    for section_name, argument_name, argument_layer in (
        (CPW_ETCH_POS, "etch_layer", etch_layer),
        (CPW_GROUND_MASK, "ground_mask_layer", ground_mask_layer),
    ):
        section_layer = tuple(int(value) for value in cross_section[section_name].layer)
        if section_layer != tuple(int(value) for value in argument_layer):
            raise ValueError(
                f"single_cpw_xs section {section_name!r} is on layer {section_layer}, "
                f"but {argument_name} is {tuple(argument_layer)}; they must match."
            )


def _route_arm_with_length(
    component: gf.Component,
    start_port: gf.Port,
    end_port: gf.Port,
    requested_length_um: float,
    supplied_waypoints: tuple[tuple[float, float], ...],
    *,
    mtl_center: tuple[float, float],
    cpw_radius: float,
    route_cross_section: gf.CrossSection,
    curve_sampling: curves.CurveSampling,
) -> dict[str, object]:
    """Route one arm into ``component``, tuned to its length; return its ``path_geometry`` record.

    Trial routes go into scratch components, so only the final route is drawn.
    The tuning works along the chosen waypoint segment and across it, so one
    dogleg serves horizontal and vertical segments alike.
    """

    dbu = gf.kcl.dbu
    target_length_um = round(requested_length_um / dbu) * dbu
    target_dbu = round(target_length_um / dbu)
    route_through = partial(
        _route_once,
        start_port=start_port,
        end_port=end_port,
        route_cross_section=route_cross_section,
        cpw_radius=cpw_radius,
        curve_sampling=curve_sampling,
    )

    # Base route, through the supplied waypoints only
    base_length_um = _route_length_um(route_through(gf.Component(), supplied_waypoints))
    if round(base_length_um / dbu) > target_dbu + 1:
        raise ValueError(
            "Constrained base route exceeds target length. "
            f"base={base_length_um!r}um, target_grid={target_length_um!r}um."
        )
    routed_waypoints = supplied_waypoints
    extra_needed = target_length_um - base_length_um
    tuning = {
        "enabled": False,
        "requested_length_um": requested_length_um,
        "target_length_um": target_length_um,
        "base_length_um": base_length_um,
        "extra_needed_um": max(0.0, extra_needed),
        "dogleg": None,
        "solver_attempts": 0,
    }

    # Dogleg, when the base route is more than one grid step short. It is
    # worked out in (along, across) the segment; [::flip] swaps x and y for a
    # vertical segment, so it maps (x, y) to (along, across) and back.
    if target_dbu - round(base_length_um / dbu) > 1:
        index, axis, start, end = _pick_axis_aligned_candidate(
            supplied_waypoints, mtl_center, cpw_radius
        )
        flip = 1 if axis == "h" else -1
        (along_start, across), (along_end, _) = start[::flip], end[::flip]
        direction = 1.0 if along_end >= along_start else -1.0
        normal = 1.0 if across - mtl_center[::flip][1] >= 0 else -1.0
        lead = 2 * cpw_radius
        enter = along_start + direction * lead
        leave = along_end - direction * lead
        if abs(leave - enter) < 2 * cpw_radius:
            raise ValueError("Selected segment has insufficient span for dogleg lead clearance.")
        height = round(max(2 * cpw_radius, extra_needed / 2.0) / dbu) * dbu
        for attempt in (1, 2):
            dogleg = (
                (enter, across),
                (enter, across + normal * height),
                (leave, across + normal * height),
                (leave, across),
            )
            trial = (
                *supplied_waypoints[: index + 1],
                *(point[::flip] for point in dogleg),
                *supplied_waypoints[index + 1 :],
            )
            try:
                trial_route = route_through(gf.Component(), trial)
            except ValueError:
                if attempt == 2:
                    raise
                height += dbu
                continue
            trial_length = _route_length_um(trial_route)
            tuning["solver_attempts"] = attempt
            if abs(round(trial_length / dbu) - target_dbu) <= 1:
                routed_waypoints = trial
                tuning["enabled"] = True
                tuning["dogleg"] = {
                    "segment_axis": axis,
                    "segment_index": index,
                    "lead_um": float(lead),
                    "dogleg_height_um": float(height),
                    "normal_direction": normal,
                    "iterations": attempt,
                    "target_error_um": float(trial_length - target_length_um),
                    "anchor_outward_orientation": (float(end_port.orientation) + 180) % 360,
                }
                break
            if attempt == 2:
                raise ValueError(
                    "Unable to satisfy requested arm length with one rectangular dogleg tuning."
                )
            height += (target_length_um - trial_length) / 2.0
            height = round(max(height, 2 * cpw_radius) / dbu) * dbu

    # Final route, drawn into the component
    route = route_through(component, routed_waypoints)
    route_length_um = _route_length_um(route)
    if abs(round(route_length_um / dbu) - target_dbu) > 1:
        raise ValueError(
            "Final route for arm is outside 1-dbu tolerance. "
            f"target_grid={target_length_um!r}um, realized={route_length_um!r}um."
        )
    return {
        "requested_length_um": requested_length_um,
        "target_grid_length_um": target_length_um,
        "supplied_waypoints": supplied_waypoints,
        "routed_waypoints": routed_waypoints,
        "route_backbone": [
            (float(point.x) * dbu, float(point.y) * dbu) for point in route.backbone
        ],
        "base_length_um": base_length_um,
        "realized_length_um": route_length_um,
        "length_basis": "sum of nominal straight/bend centerline lengths on the existing DBU grid",
        "native_area_length_um": float(route.length) * dbu,
        "length_error_um": route_length_um - target_length_um,
        "tuning": tuning,
        **{
            key: {
                "x": float(port.x),
                "y": float(port.y),
                "orientation": float(port.orientation),
                "name": str(port.name),
            }
            for key, port in (("start_port", start_port), ("end_port", end_port))
        },
    }


def _route_once(
    component: gf.Component,
    waypoints: tuple[tuple[float, float], ...],
    *,
    start_port: gf.Port,
    end_port: gf.Port,
    route_cross_section: gf.CrossSection,
    cpw_radius: float,
    curve_sampling: curves.CurveSampling,
) -> object:
    """Draw one CPW route from ``start_port`` through ``waypoints`` to ``end_port``."""

    (route,) = route_bundle_cpw(
        component=component,
        ports1=[start_port],
        ports2=[end_port],
        waypoints=waypoints,
        cross_section=route_cross_section,
        radius=cpw_radius,
        # Route bends are PDK cells, so they take the sampling explicitly.
        bend=partial(bend_circular, curve_sampling=curve_sampling),
        straight=gf.components.straight,
        auto_taper=False,
        raise_on_error=True,
        on_collision="error",
        on_placer_error="error",
    )
    return route


def _route_length_um(route: object) -> float:
    """Nominal centerline length, independent of polygon/area sampling.

    KFactory's default route.length is obtained from polygon area. It varies
    with curve tessellation and must not drive a physical waypoint change.
    Every native straight and PDK bend used here declares its own length.
    """
    # Routes and targets are quantized to this existing DBU. Sum integer grid
    # lengths, rather than accumulating floating subtraction at the one-DBU
    # comparison boundary.
    dbu = gf.kcl.dbu
    return (
        sum(round(curves.design_length(instance.cell) / dbu) for instance in route.instances) * dbu
    )


def _pick_axis_aligned_candidate(
    waypoints: tuple[tuple[float, float], ...],
    mtl_center: tuple[float, float],
    cpw_radius: float,
) -> tuple[int, str, tuple[float, float], tuple[float, float]]:
    """The waypoint segment that takes the dogleg: index, axis ("h" or "v") and its two ends.

    A segment qualifies when it is axis-aligned and at least ``6 * cpw_radius``
    long, room for a lead of ``2 * cpw_radius`` at each end and a dogleg of
    ``2 * cpw_radius`` between them. The longest wins; of equal ones, the one
    farthest from the MTL section.
    """

    candidates: list[tuple[float, float, int, str, tuple[float, float], tuple[float, float]]] = []
    for index in range(len(waypoints) - 1):
        x0, y0 = waypoints[index]
        x1, y1 = waypoints[index + 1]
        if x0 == x1:
            segment_length = abs(y1 - y0)
            axis = "v"
            midpoint_x, midpoint_y = x0, (y0 + y1) / 2.0
        elif y0 == y1:
            segment_length = abs(x1 - x0)
            axis = "h"
            midpoint_x, midpoint_y = (x0 + x1) / 2.0, y0
        else:
            continue
        if segment_length < 6 * cpw_radius:
            continue
        dist2 = (midpoint_x - mtl_center[0]) ** 2 + (midpoint_y - mtl_center[1]) ** 2
        candidates.append((segment_length, dist2, index, axis, (x0, y0), (x1, y1)))

    if not candidates:
        raise ValueError(
            "No axis-aligned supplied-waypoint segment is suitable for dogleg insertion."
        )
    _segment_length, _dist2, index, axis, p0, p1 = max(
        candidates,
        key=lambda item: (item[0], item[1]),
    )
    return index, axis, p0, p1


__all__ = [
    "capacitive_coupling_intrinsic_individual_purcell_filter_readout_resonators",
]


if __name__ == "__main__":
    # Imported here so importing a cell module does not load the preview. The cell
    # declares no component_semantics, so there is nothing to check (H5).
    from orcapen_sc_pdk.pdk import activate
    from orcapen_sc_pdk.preview import show

    activate()
    component = capacitive_coupling_intrinsic_individual_purcell_filter_readout_resonators()
    show(component)
