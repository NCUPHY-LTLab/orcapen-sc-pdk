"""CPW cells: the T-junction, MTL sections, transitions and coupling sections, and the launcher.

A CPW (coplanar waveguide) is a centre conductor between two gaps in the ground
plane. An MTL (multi-conductor transmission line) runs several CPW traces side
by side, with a ground strip between neighbouring traces. Each cell draws the
conductor on DRAW, the gaps on ETCH and the cleared ground on GROUND_MASK. The
widths and layers come from the cross-sections in `orcapen_sc_pdk.tech`, which
this module does not define. None of these cells declares `component_semantics`;
a chip that places them, such as `small_airbridge_chip`, declares its own.
"""

from __future__ import annotations

from math import isfinite

import gdsfactory as gf
from gdsfactory.typings import CrossSectionSpec, Layer

import orcapen_sc_pdk.curve_sampling as curves
from orcapen_sc_pdk.helpers.layout import (
    add_etch_for_component,
    check_finite_positive,
    require_on_grid,
)
from orcapen_sc_pdk.ports import add_driven_lumped_port
from orcapen_sc_pdk.tech import (
    CPW_DRAW,
    CPW_ETCH_NEG,
    CPW_ETCH_POS,
    CPW_GROUND_MASK,
    LAYER,
)

# The sections every OrcaPen CPW cross-section has; the cells read their widths and layers.
_CPW_SECTIONS = (CPW_DRAW, CPW_ETCH_NEG, CPW_ETCH_POS, CPW_GROUND_MASK)
# The `info["layers"]` record: each key names the cross-section section whose layer it holds.
_INFO_LAYER_SECTIONS = {"draw": CPW_DRAW, "etch": CPW_ETCH_NEG, "ground_mask": CPW_GROUND_MASK}


@gf.cell(tags=["layout", "cpw"])
def cpw_t_junction(
    trunk_length: float = 200.0,
    branch_length: float = 100.0,
    cross_section: CrossSectionSpec = "coplanar_waveguide",
    curve_sampling: curves.CurveSampling = curves.FABRICATION,
) -> gf.Component:
    """Return a CPW T-junction: a straight trunk with a perpendicular branch from its centre.

    The trunk runs along x, centred on the origin. The branch starts on the
    trunk's centre line at the origin and runs along +y. Both are the CPW of
    ``cross_section``, so their conductors, gaps and ground masks overlap at the
    joint. The two derivations of the metal (R13) still agree there: the
    fabrication stack removes ``ETCH − DRAW``, so the trunk's gap does not cut
    the branch's conductor.

    Parameters
    ----------
    trunk_length
        Length of the trunk in µm; finite, at least 2 nm and on the 1 nm grid.
    branch_length
        Length of the branch in µm, from the trunk's centre line to its port;
        finite, at least 2 nm and on the 1 nm grid.
    cross_section
        An OrcaPen CPW cross-section, with the sections ``cpw_draw``,
        ``cpw_etch_neg``, ``cpw_etch_pos`` and ``cpw_ground_mask``. It sets the
        conductor width, the gaps and the layers.
    curve_sampling
        Recorded in ``info``; the junction has no curves.

    Returns
    -------
    gf.Component
        The junction. Ports ``o1`` and ``o2`` are the trunk's ends at
        x = ∓trunk_length / 2, facing 180° and 0°; ``o_branch`` is the
        branch's end at y = branch_length, facing 90°.

    Raises
    ------
    ValueError
        A length is not finite, under 2 nm or off the 1 nm grid, or ``cross_section`` lacks one of
        the four sections.
    """

    for name, value in (("trunk_length", trunk_length), ("branch_length", branch_length)):
        check_finite_positive(name, value, drawn=True)
        require_on_grid(name, value)
    xs = gf.get_cross_section(cross_section)
    section_names = {section.name for section in xs.sections}
    missing_sections = [name for name in _CPW_SECTIONS if name not in section_names]
    if missing_sections:
        raise ValueError(
            "cross_section must use OrcaPen CPW sections "
            f"{', '.join(_CPW_SECTIONS)}, missing {', '.join(missing_sections)}."
        )

    component = gf.Component()

    # Trunk, centred on the origin
    trunk = component << gf.path.extrude(gf.path.straight(trunk_length), cross_section=xs)
    trunk.dmovex(-trunk_length / 2)

    # Branch, drawn along +x from the origin; drotate turns it about the origin,
    # which is its start on the trunk's centre line (R7)
    branch = component << gf.path.extrude(gf.path.straight(branch_length), cross_section=xs)
    branch.drotate(90)

    # Ports
    component.add_port(name="o1", port=trunk.ports["o1"])
    component.add_port(name="o2", port=trunk.ports["o2"])
    component.add_port(name="o_branch", port=branch.ports["o2"])

    component.info["topology"] = "cpw_t_junction"
    component.info["trunk_length_um"] = float(trunk_length)
    component.info["branch_length_um"] = float(branch_length)
    component.info["junction_center_um"] = (0.0, 0.0)
    component.info["branch_bends"] = 0
    component.info["ordered_port_names"] = ("o1", "o2", "o_branch")
    component.info["cross_section_name"] = xs.name
    component.info["layers"] = {
        key: tuple(int(value) for value in gf.get_layer_tuple(xs[section].layer))
        for key, section in _INFO_LAYER_SECTIONS.items()
    }

    # The two extruded paths are unnamed cells, named in build order; flattening
    # leaves the T with only its own polygons.
    component.flatten(merge=False)

    curves.record_sampling(component, curve_sampling)
    return component


@gf.cell(tags=["layout", "cpw"])
def n_trace_mtl_section(
    length: float = 500.0,
    cross_section: CrossSectionSpec = "coupled_cpw_w7_s6_d3",
    curve_sampling: curves.CurveSampling = curves.FABRICATION,
) -> gf.Component:
    """Return a straight section of the MTL that ``cross_section`` describes.

    The section runs along +x from x = 0 to x = ``length``.

    Parameters
    ----------
    length
        Length in µm; finite, at least 2 nm and on the 1 nm grid.
    cross_section
        A multi-trace CPW cross-section, such as one from
        ``n_trace_coplanar_waveguide`` or ``coupled_cpw_w7_s6_d3``. It sets the
        traces, their widths and gaps, the ground strips between them, the
        layers and the trace names.
    curve_sampling
        Recorded in ``info``; the section has no curves.

    Returns
    -------
    gf.Component
        The section, with two ports per trace named by the cross-section:
        ``<trace>_o1`` at x = 0 facing 180° and ``<trace>_o2`` at x = ``length``
        facing 0°, for example ``t1_o1`` and ``t1_o2`` at the default
        cross-section.

    Raises
    ------
    ValueError
        ``length`` is not finite, under 2 nm or off the 1 nm grid.
    """

    check_finite_positive("length", length, drawn=True)
    require_on_grid("length", length)
    xs = gf.get_cross_section(cross_section)
    c = gf.path.extrude(gf.path.straight(length), cross_section=xs)
    curves.record_sampling(c, curve_sampling)
    return c


@gf.cell(tags=["layout", "cpw", "coupling_segment"])
def mtl_bend_coupling_section(
    coupled_length: float = 500.0,
    inter_trace_ground_width: float = 3.0,
    bend_radius: float = 100.0,
    cross_section: CrossSectionSpec = "cpw_6_7_6",
    curve_sampling: curves.CurveSampling = curves.FABRICATION,
) -> gf.Component:
    """Return two CPW traces coupled along a straight MTL section, each leaving through Euler bends.

    The coupled section runs along x, centred on the origin, with trace 1
    (``p``) below trace 2 (``r``). An ``mtl_bend_bend_transition`` at each end
    turns trace 1 down and trace 2 up through 90° Euler bends. Defaults are
    public GDSFactory+ preview settings, not design targets.

    Parameters
    ----------
    coupled_length
        Length of the coupled section in µm; finite, at least 2 nm and on the 1 nm grid.
    inter_trace_ground_width
        Width of the ground strip between the two traces in µm; finite and
        at least 2 nm and on the 1 nm grid.
    bend_radius
        Effective radius of each Euler bend in µm, so each port lies
        ``bend_radius`` beyond the coupled section's end and ``bend_radius``
        above or below its trace; finite, positive and on the 1 nm grid.
        Each bend is refused when it is too tight for ``cross_section``: its
        inner edge must keep chords of at least 2√2 nm (``curve_sampling.bend``),
        from 13.67 µm for ``cpw_6_7_6`` at the fabrication sampling and 14.972 µm
        at the simulation one.
    cross_section
        The single-trace OrcaPen CPW cross-section of each trace, with equal
        gaps on both sides and one etch layer. It sets the trace width, the
        gaps and the layers of both the traces and the coupled section.
    curve_sampling
        Point budget of the Euler bends.

    Returns
    -------
    gf.Component
        The coupling section. Ports ``o1`` (trace 1, facing 270°) and ``o2``
        (trace 2, facing 90°) are at the left end, ``o3`` (trace 2, facing
        90°) and ``o4`` (trace 1, facing 270°) at the right end.

    Raises
    ------
    ValueError
        A length is not finite, under 2 nm or off the 1 nm grid, or ``cross_section`` is not a
        symmetric OrcaPen CPW cross-section.
    """

    for name, value in (
        ("coupled_length", coupled_length),
        ("inter_trace_ground_width", inter_trace_ground_width),
    ):
        check_finite_positive(name, value, drawn=True)
        require_on_grid(name, value)
    check_finite_positive("bend_radius", bend_radius)
    require_on_grid("bend_radius", bend_radius)
    xs, mtl_xs = _coupled_mtl_cross_section(cross_section, inter_trace_ground_width)

    component = gf.Component()

    # Coupled section, centred on the origin
    coupled = component << n_trace_mtl_section(
        length=coupled_length,
        cross_section=mtl_xs,
        curve_sampling=curve_sampling,
    )
    coupled.dmovex(-coupled_length / 2)

    # Transitions. Each is drawn with its seam facing 180°, as the right end
    # needs. At the left end the mirror flips it across the vertical line
    # through the section's end, so trace 1 stays below trace 2 (R9).
    transition = mtl_bend_bend_transition(
        bend_radius=bend_radius,
        inter_trace_ground_width=inter_trace_ground_width,
        cross_section=cross_section,
        curve_sampling=curve_sampling,
    )
    left = component << transition
    left.connect("o1", coupled.ports["p_o1"], mirror=True)
    right = component << transition
    right.connect("o1", coupled.ports["p_o2"])

    # Ports
    component.add_port(name="o1", port=left.ports["o4"])
    component.add_port(name="o2", port=left.ports["o3"])
    component.add_port(name="o3", port=right.ports["o3"])
    component.add_port(name="o4", port=right.ports["o4"])

    component.info["topology"] = "mtl_bend_coupling_section"
    component.info["coupled_length_um"] = float(coupled_length)
    component.info["inter_trace_ground_width_um"] = float(inter_trace_ground_width)
    component.info["bend_radius_um"] = float(bend_radius)
    component.info["cross_section_name"] = xs.name
    component.info["trace_order_bottom_to_top"] = ("trace_1", "trace_2")
    component.info["ordered_port_names"] = ("o1", "o2", "o3", "o4")
    component.info["port_orientations_deg"] = {
        name: int(component.ports[name].orientation)
        for name in component.info["ordered_port_names"]
    }
    component.info["central_x_span_um"] = (-float(coupled_length) / 2, float(coupled_length) / 2)
    component.info["layers"] = {
        key: tuple(int(value) for value in gf.get_layer_tuple(xs[section].layer))
        for key, section in _INFO_LAYER_SECTIONS.items()
    }
    curves.record_sampling(component, curve_sampling)
    return component


@gf.cell(tags=["layout", "cpw", "coupling_segment"])
def mtl_straight_bend_coupling_section(
    coupled_length: float = 500.0,
    inter_trace_ground_width: float = 3.0,
    bend_radius: float = 100.0,
    cross_section: CrossSectionSpec = "cpw_6_7_6",
    curve_sampling: curves.CurveSampling = curves.FABRICATION,
) -> gf.Component:
    """Return two CPW traces coupled along a straight MTL section; trace 1 runs on, trace 2 bends.

    The coupled section runs along x, centred on the origin, with trace 1
    (``p``) below trace 2 (``r``). An ``mtl_straight_bend_transition`` at each
    end continues trace 1 straight for ``bend_radius`` and turns trace 2 up
    through a 90° Euler bend, so all four ports lie ``bend_radius`` beyond the
    coupled section's ends.

    Parameters
    ----------
    coupled_length
        Length of the coupled section in µm; finite, at least 2 nm and on the 1 nm grid.
    inter_trace_ground_width
        Width of the ground strip between the two traces in µm; finite and
        at least 2 nm and on the 1 nm grid.
    bend_radius
        Effective radius of each Euler bend in µm, which is also the length of
        each straight extension; finite, positive and on the 1 nm grid.
        Each bend is refused when it is too tight for ``cross_section``: its
        inner edge must keep chords of at least 2√2 nm (``curve_sampling.bend``),
        from 13.67 µm for ``cpw_6_7_6`` at the fabrication sampling and 14.972 µm
        at the simulation one.
    cross_section
        The single-trace OrcaPen CPW cross-section of each trace, with equal
        gaps on both sides and one etch layer. It sets the trace width, the
        gaps and the layers of both the traces and the coupled section.
    curve_sampling
        Point budget of the Euler bends.

    Returns
    -------
    gf.Component
        The coupling section. Ports ``o1`` (trace 1, facing 180°) and ``o2``
        (trace 2, facing 90°) are at the left end, ``o3`` (trace 2, facing
        90°) and ``o4`` (trace 1, facing 0°) at the right end.

    Raises
    ------
    ValueError
        A length is not finite, under 2 nm or off the 1 nm grid, or ``cross_section`` is not a
        symmetric OrcaPen CPW cross-section.
    """

    for name, value in (
        ("coupled_length", coupled_length),
        ("inter_trace_ground_width", inter_trace_ground_width),
    ):
        check_finite_positive(name, value, drawn=True)
        require_on_grid(name, value)
    check_finite_positive("bend_radius", bend_radius)
    require_on_grid("bend_radius", bend_radius)
    xs, mtl_xs = _coupled_mtl_cross_section(cross_section, inter_trace_ground_width)

    component = gf.Component()

    # Coupled section, centred on the origin
    coupled = component << n_trace_mtl_section(
        length=coupled_length,
        cross_section=mtl_xs,
        curve_sampling=curve_sampling,
    )
    coupled.dmovex(-coupled_length / 2)

    # Transitions. Each is drawn with its seam facing 180°, as the right end
    # needs. At the left end the mirror flips it across the vertical line
    # through the section's end, so trace 1 stays below trace 2 (R9).
    transition = mtl_straight_bend_transition(
        straight_length=bend_radius,
        bend_radius=bend_radius,
        inter_trace_ground_width=inter_trace_ground_width,
        cross_section=cross_section,
        curve_sampling=curve_sampling,
    )
    left = component << transition
    left.connect("o1", coupled.ports["p_o1"], mirror=True)
    right = component << transition
    right.connect("o1", coupled.ports["p_o2"])

    # Ports
    component.add_port(name="o1", port=left.ports["o4"])
    component.add_port(name="o2", port=left.ports["o3"])
    component.add_port(name="o3", port=right.ports["o3"])
    component.add_port(name="o4", port=right.ports["o4"])

    component.info["topology"] = "mtl_straight_bend_coupling_section"
    component.info["coupled_length_um"] = float(coupled_length)
    component.info["inter_trace_ground_width_um"] = float(inter_trace_ground_width)
    component.info["bend_radius_um"] = float(bend_radius)
    component.info["straight_extension_length_um"] = float(bend_radius)
    component.info["cross_section_name"] = xs.name
    component.info["trace_order_bottom_to_top"] = ("trace_1", "trace_2")
    component.info["terminal_paths"] = {
        "o1": "straight",
        "o4": "straight",
        "o2": "euler_90",
        "o3": "euler_90",
    }
    component.info["ordered_port_names"] = ("o1", "o2", "o3", "o4")
    component.info["port_orientations_deg"] = {
        name: int(component.ports[name].orientation)
        for name in component.info["ordered_port_names"]
    }
    component.info["central_x_span_um"] = (-float(coupled_length) / 2, float(coupled_length) / 2)
    component.info["layers"] = {
        key: tuple(int(value) for value in gf.get_layer_tuple(xs[section].layer))
        for key, section in _INFO_LAYER_SECTIONS.items()
    }
    curves.record_sampling(component, curve_sampling)
    return component


@gf.cell(tags=["layout", "cpw"])
def mtl_straight_bend_transition(
    straight_length: float = 100.0,
    inter_trace_ground_width: float = 3.0,
    bend_radius: float = 100.0,
    mtl_lead_length: float = 0.0,
    single_trace_lead_length: float = 0.0,
    cross_section: CrossSectionSpec = "cpw_6_7_6",
    curve_sampling: curves.CurveSampling = curves.FABRICATION,
) -> gf.Component:
    """Return a four-port transition from a two-trace MTL seam to a straight trace and a bend.

    The seam is where the coupled MTL ends and the two traces part: the line
    x = 0, facing 180°, with trace 1 (``p``) below trace 2 (``r``) at the
    trace positions of the MTL that ``cross_section`` and
    ``inter_trace_ground_width`` give. From the seam, trace 1 runs straight
    along +x and trace 2 turns up through a 90° Euler bend.

    Two optional leads extend the transition while the seam stays at x = 0: an
    MTL lead of ``mtl_lead_length`` before the seam and a straight single-trace
    lead of ``single_trace_lead_length`` after each trace's outer end. At ``0.0``, the
    default that the coupling sections use, there is no lead. EM coupon
    simulations should use ``single_trace_lead_length >= 50.0`` for test
    fidelity.

    Parameters
    ----------
    straight_length
        Length of trace 1's straight in µm; finite, at least 2 nm and on the 1 nm grid.
    inter_trace_ground_width
        Width of the MTL's ground strip between the traces in µm; finite and
        at least 2 nm and on the 1 nm grid.
    bend_radius
        Effective radius of trace 2's Euler bend in µm; finite, positive and on the
        1 nm grid.
        Each bend is refused when it is too tight for ``cross_section``: its
        inner edge must keep chords of at least 2√2 nm (``curve_sampling.bend``),
        from 13.67 µm for ``cpw_6_7_6`` at the fabrication sampling and 14.972 µm
        at the simulation one.
    mtl_lead_length
        Length of the MTL lead before the seam in µm; 0 or at least 2 nm, on the 1 nm grid.
    single_trace_lead_length
        Length of each single-trace lead in µm; 0 or at least 2 nm, on the 1 nm grid.
    cross_section
        The single-trace OrcaPen CPW cross-section of each trace, with equal
        gaps on both sides and one etch layer.
    curve_sampling
        Point budget of the Euler bend.

    Returns
    -------
    gf.Component
        The transition. Ports ``o1`` (trace 1) and ``o2`` (trace 2) are at the
        MTL end, facing 180°; ``o3`` is at trace 2's outer end, facing 90°, and
        ``o4`` at trace 1's outer end, facing 0°.

    Raises
    ------
    ValueError
        A length is out of its range, or ``cross_section`` is not a symmetric
        OrcaPen CPW cross-section.
    """

    for name, value in (
        ("straight_length", straight_length),
        ("inter_trace_ground_width", inter_trace_ground_width),
    ):
        check_finite_positive(name, value, drawn=True)
        require_on_grid(name, value)
    check_finite_positive("bend_radius", bend_radius)
    require_on_grid("bend_radius", bend_radius)
    for name, value in (
        ("mtl_lead_length", mtl_lead_length),
        ("single_trace_lead_length", single_trace_lead_length),
    ):
        if not isfinite(value) or value < 0:
            raise ValueError(
                f"{name} must be finite and greater than or equal to 0, got {value!r}."
            )
        require_on_grid(name, value)
        if value:
            check_finite_positive(name, value, drawn=True)
    xs, mtl_xs = _coupled_mtl_cross_section(cross_section, inter_trace_ground_width)
    # A unit MTL section, not placed: its ports give the traces' positions at the seam.
    seam = n_trace_mtl_section(length=1.0, cross_section=mtl_xs, curve_sampling=curve_sampling)

    component = gf.Component()

    # Traces from the seam: trace 1 straight, trace 2 a 90° Euler bend
    trace_1 = component << gf.path.extrude(gf.path.straight(straight_length), cross_section=xs)
    trace_2 = component << curves.bend_euler(
        radius=bend_radius, angle=90, cross_section=xs, sampling=curve_sampling
    )
    trace_1.dmovey(seam.ports["p_o1"].center[1])
    trace_2.dmovey(seam.ports["r_o1"].center[1])
    mtl_ports = {"o1": trace_1.ports["o1"], "o2": trace_2.ports["o1"]}
    outer_ports = {"o3": trace_2.ports["o2"], "o4": trace_1.ports["o2"]}

    # MTL lead before the seam
    if mtl_lead_length > 0:
        mtl_lead = component << n_trace_mtl_section(
            length=mtl_lead_length,
            cross_section=mtl_xs,
            curve_sampling=curve_sampling,
        )
        mtl_lead.connect("p_o2", mtl_ports["o1"])
        mtl_ports = {"o1": mtl_lead.ports["p_o1"], "o2": mtl_lead.ports["r_o1"]}

    # Single-trace leads after both outer ends
    if single_trace_lead_length > 0:
        for name, port in outer_ports.items():
            lead = component << gf.path.extrude(
                gf.path.straight(single_trace_lead_length),
                cross_section=xs,
            )
            lead.connect("o1", port)
            outer_ports[name] = lead.ports["o2"]

    # Ports
    for name, port in (mtl_ports | outer_ports).items():
        component.add_port(name=name, port=port)

    component.info["topology"] = "mtl_straight_bend_transition"
    component.info["mtl_lead_length_um"] = float(mtl_lead_length)
    component.info["single_trace_lead_length_um"] = float(single_trace_lead_length)
    component.info["cross_section_name"] = xs.name
    component.info["trace_order_bottom_to_top"] = ("trace_1", "trace_2")
    component.info["transition_seam_facing_deg"] = 180.0
    component.info["discontinuity_seam_centers_um"] = {
        "trace_1": tuple(float(value) for value in seam.ports["p_o1"].center),
        "trace_2": tuple(float(value) for value in seam.ports["r_o1"].center),
    }
    component.info["ordered_port_names"] = ("o1", "o2", "o3", "o4")
    component.info["ordered_orientation_deg"] = {
        name: int(component.ports[name].orientation)
        for name in component.info["ordered_port_names"]
    }
    curves.record_sampling(component, curve_sampling)
    return component


@gf.cell(tags=["layout", "cpw"])
def mtl_bend_bend_transition(
    bend_radius: float = 100.0,
    inter_trace_ground_width: float = 3.0,
    mtl_lead_length: float = 0.0,
    single_trace_lead_length: float = 0.0,
    cross_section: CrossSectionSpec = "cpw_6_7_6",
    curve_sampling: curves.CurveSampling = curves.FABRICATION,
) -> gf.Component:
    """Return a four-port transition from a two-trace MTL seam to two opposing bends.

    The seam is where the coupled MTL ends and the two traces part: the line
    x = 0, facing 180°, with trace 1 (``p``) below trace 2 (``r``) at the
    trace positions of the MTL that ``cross_section`` and
    ``inter_trace_ground_width`` give. From the seam, trace 1 turns down and
    trace 2 turns up, each through a 90° Euler bend.

    The optional leads are those of ``mtl_straight_bend_transition``: an MTL
    lead of ``mtl_lead_length`` before the seam and a straight single-trace
    lead of ``single_trace_lead_length`` after each bend. At ``0.0``, the
    default that the coupling sections use, there is no lead.

    Parameters
    ----------
    bend_radius
        Effective radius of both Euler bends in µm; finite, positive and on the 1 nm
        grid.
        Each bend is refused when it is too tight for ``cross_section``: its
        inner edge must keep chords of at least 2√2 nm (``curve_sampling.bend``),
        from 13.67 µm for ``cpw_6_7_6`` at the fabrication sampling and 14.972 µm
        at the simulation one.
    inter_trace_ground_width
        Width of the MTL's ground strip between the traces in µm; finite and
        at least 2 nm and on the 1 nm grid.
    mtl_lead_length
        Length of the MTL lead before the seam in µm; 0 or at least 2 nm, on the 1 nm grid.
    single_trace_lead_length
        Length of each single-trace lead in µm; 0 or at least 2 nm, on the 1 nm grid.
    cross_section
        The single-trace OrcaPen CPW cross-section of each trace, with equal
        gaps on both sides and one etch layer.
    curve_sampling
        Point budget of the Euler bends.

    Returns
    -------
    gf.Component
        The transition. Ports ``o1`` (trace 1) and ``o2`` (trace 2) are at the
        MTL end, facing 180°; ``o3`` is at trace 2's outer end, facing 90°, and
        ``o4`` at trace 1's outer end, facing 270°.

    Raises
    ------
    ValueError
        A length is out of its range, or ``cross_section`` is not a symmetric
        OrcaPen CPW cross-section.
    """

    check_finite_positive("bend_radius", bend_radius)
    require_on_grid("bend_radius", bend_radius)
    check_finite_positive("inter_trace_ground_width", inter_trace_ground_width, drawn=True)
    require_on_grid("inter_trace_ground_width", inter_trace_ground_width)
    for name, value in (
        ("mtl_lead_length", mtl_lead_length),
        ("single_trace_lead_length", single_trace_lead_length),
    ):
        if not isfinite(value) or value < 0:
            raise ValueError(
                f"{name} must be finite and greater than or equal to 0, got {value!r}."
            )
        require_on_grid(name, value)
        if value:
            check_finite_positive(name, value, drawn=True)
    xs, mtl_xs = _coupled_mtl_cross_section(cross_section, inter_trace_ground_width)
    # A unit MTL section, not placed: its ports give the traces' positions at the seam.
    seam = n_trace_mtl_section(length=1.0, cross_section=mtl_xs, curve_sampling=curve_sampling)

    component = gf.Component()

    # Traces from the seam: trace 1 bends down, trace 2 bends up
    trace_1 = component << curves.bend_euler(
        radius=bend_radius, angle=-90, cross_section=xs, sampling=curve_sampling
    )
    trace_2 = component << curves.bend_euler(
        radius=bend_radius, angle=90, cross_section=xs, sampling=curve_sampling
    )
    trace_1.dmovey(seam.ports["p_o1"].center[1])
    trace_2.dmovey(seam.ports["r_o1"].center[1])
    mtl_ports = {"o1": trace_1.ports["o1"], "o2": trace_2.ports["o1"]}
    outer_ports = {"o3": trace_2.ports["o2"], "o4": trace_1.ports["o2"]}

    # MTL lead before the seam
    if mtl_lead_length > 0:
        mtl_lead = component << n_trace_mtl_section(
            length=mtl_lead_length,
            cross_section=mtl_xs,
            curve_sampling=curve_sampling,
        )
        mtl_lead.connect("p_o2", mtl_ports["o1"])
        mtl_ports = {"o1": mtl_lead.ports["p_o1"], "o2": mtl_lead.ports["r_o1"]}

    # Single-trace leads after both outer ends
    if single_trace_lead_length > 0:
        for name, port in outer_ports.items():
            lead = component << gf.path.extrude(
                gf.path.straight(single_trace_lead_length),
                cross_section=xs,
            )
            lead.connect("o1", port)
            outer_ports[name] = lead.ports["o2"]

    # Ports
    for name, port in (mtl_ports | outer_ports).items():
        component.add_port(name=name, port=port)

    component.info["topology"] = "mtl_bend_bend_transition"
    component.info["mtl_lead_length_um"] = float(mtl_lead_length)
    component.info["single_trace_lead_length_um"] = float(single_trace_lead_length)
    component.info["cross_section_name"] = xs.name
    component.info["trace_order_bottom_to_top"] = ("trace_1", "trace_2")
    component.info["transition_seam_facing_deg"] = 180.0
    component.info["discontinuity_seam_centers_um"] = {
        "trace_1": tuple(float(value) for value in seam.ports["p_o1"].center),
        "trace_2": tuple(float(value) for value in seam.ports["r_o1"].center),
    }
    component.info["ordered_port_names"] = ("o1", "o2", "o3", "o4")
    component.info["ordered_orientation_deg"] = {
        name: int(component.ports[name].orientation)
        for name in component.info["ordered_port_names"]
    }
    curves.record_sampling(component, curve_sampling)
    return component


def _coupled_mtl_cross_section(
    cross_section: CrossSectionSpec,
    inter_trace_ground_width: float,
) -> tuple:
    """Return the single-trace CPW cross-section and the two-trace MTL built from it.

    The MTL has two copies of the CPW, named ``p`` and ``r``, with a ground
    strip of ``inter_trace_ground_width`` µm between them, on the CPW's layers.
    """
    xs = gf.get_cross_section(cross_section)
    section_names = {section.name for section in xs.sections}
    missing_sections = [name for name in _CPW_SECTIONS if name not in section_names]
    if missing_sections:
        raise ValueError(
            "cross_section must use OrcaPen CPW sections "
            f"{', '.join(_CPW_SECTIONS)}, missing {', '.join(missing_sections)}."
        )

    draw_section = xs[CPW_DRAW]
    etch_neg_section = xs[CPW_ETCH_NEG]
    etch_pos_section = xs[CPW_ETCH_POS]
    ground_mask_section = xs[CPW_GROUND_MASK]

    cpw_width = float(draw_section.width)
    neg_gap = float(etch_neg_section.width)
    pos_gap = float(etch_pos_section.width)
    if not all(isfinite(value) and value > 0 for value in (cpw_width, neg_gap, pos_gap)):
        raise ValueError(
            "cross_section CPW draw width and etch gap widths must be finite and positive."
        )
    if neg_gap != pos_gap:
        raise ValueError(
            f"cross_section must have symmetric CPW etch gaps, got {neg_gap!r} and {pos_gap!r}."
        )

    etch_neg_layer = gf.get_layer_tuple(etch_neg_section.layer)
    etch_pos_layer = gf.get_layer_tuple(etch_pos_section.layer)
    if etch_neg_layer != etch_pos_layer:
        raise ValueError(
            "cross_section CPW etch sections must share one layer, "
            f"got {etch_neg_layer!r} and {etch_pos_layer!r}."
        )

    mtl_xs = gf.get_cross_section(
        "n_trace_coplanar_waveguide",
        trace_widths=(cpw_width, cpw_width),
        trace_gaps=(neg_gap, neg_gap),
        inter_trace_ground_widths=(float(inter_trace_ground_width),),
        trace_names=("p", "r"),
        draw_layer=draw_section.layer,
        etch_layer=etch_neg_section.layer,
        ground_mask_layer=ground_mask_section.layer,
    )
    return xs, mtl_xs


# How far the launcher's lumped-port sheet stays inside each side of the pad.
# The Issue #67 comment measured a 148 µm sheet on the 150 µm pad passing
# SCGSim's checks; the limit is 10 grid steps (10 nm), so 1 µm leaves margin.
_LAUNCHER_SHEET_INSET_UM = 1.0


@gf.cell(tags=["layout", "cpw"])
def launcher(
    pad_width: float = 150.0,
    pad_length: float = 150.0,
    taper_length: float = 150.0,
    side_gap_height: float = 85.0,
    end_gap_width: float = 85.0,
    cpw_xs: CrossSectionSpec = "coplanar_waveguide",
    draw_layer: Layer = LAYER.D0_TOP_M1_DRAW,
    etch_layer: Layer = LAYER.D0_TOP_M1_ETCH,
    ground_mask_layer: Layer = LAYER.D0_TOP_GROUND_MASK,
    sim_boundary_layer: Layer = LAYER.D0_TOP_SIM_BOUNDARY,
    curve_sampling: curves.CurveSampling = curves.FABRICATION,
) -> gf.Component:
    """Return a CPW launcher: a rectangular pad that tapers to a CPW neck, in its ground clearance.

    The pad's back edge lies on x = 0 and the launcher is centred on y = 0.
    The pad runs to x = ``pad_length``; the taper then narrows to the neck at
    x = ``pad_length + taper_length``, where the conductor is as wide as the
    CPW of ``cpw_xs``. The ground mask clears ``end_gap_width`` behind the pad
    and ``side_gap_height`` beside it, then narrows along the taper to the
    CPW's gap at the neck. The etch is the ground mask minus the conductor.

    ``o_lumped`` locates a lumped-port sheet across the end gap. The sheet
    lands one database unit on the pad and on the ground beyond the gap, and
    is 1 µm narrower than the pad on each side.

    Parameters
    ----------
    pad_width
        Pad size across the line in µm; finite and more than 2 µm, so the
        lumped-port sheet fits inside the pad, on the 1 nm grid and a whole even number
        of nanometres, since GDSFactory refuses an odd port width for ``o_pad``.
    pad_length
        Pad size along the line in µm; finite, at least 2 nm and on the 1 nm grid.
    taper_length
        Length of the taper from pad to neck in µm; finite, at least 2 nm and on the 1 nm grid.
    side_gap_height
        Ground clearance beside the pad in µm; finite, at least 2 nm and on the 1 nm grid.
    end_gap_width
        Ground clearance behind the pad in µm, which the lumped-port sheet
        spans; finite, at least 2 nm and on the 1 nm grid.
    cpw_xs
        The CPW at the neck, an OrcaPen CPW cross-section whose ``cpw_draw``
        and ``cpw_etch_pos`` sections give the neck's width and gap.
    draw_layer
        Layer of the conductor.
    etch_layer
        Layer of the etch.
    ground_mask_layer
        Layer of the ground clearance.
    sim_boundary_layer
        Layer of the lumped-port sheet.
    curve_sampling
        Recorded in ``info``; the launcher has no curves.

    Returns
    -------
    gf.Component
        The launcher. Port ``o_neck`` is at the neck, facing 0° and as wide as
        the CPW conductor, where a CPW route starts; ``o_pad`` is at the pad's
        back edge, facing 180° and as wide as the pad; ``o_lumped`` is the
        driven lumped port in the middle of the end gap, on
        ``sim_boundary_layer``.

    Raises
    ------
    ValueError
        A size is out of its range.
    """

    if pad_width <= 2 * _LAUNCHER_SHEET_INSET_UM:
        raise ValueError(
            f"pad_width must exceed {2 * _LAUNCHER_SHEET_INSET_UM} um so the lumped-port "
            f"sheet fits inside the pad, got {pad_width!r}."
        )
    for name, value in (
        ("pad_width", pad_width),
        ("pad_length", pad_length),
        ("taper_length", taper_length),
        ("side_gap_height", side_gap_height),
        ("end_gap_width", end_gap_width),
    ):
        check_finite_positive(name, value, drawn=True)
        require_on_grid(name, value)
    xs = gf.get_cross_section(cpw_xs)

    # Anchors, from the pad's back edge on x = 0 and the centre line y = 0
    pad_half = pad_width / 2
    neck_half = xs[CPW_DRAW].width / 2
    neck_gap = xs[CPW_ETCH_POS].width
    x_pad_end = pad_length
    x_neck = pad_length + taper_length
    # The conductor's half-height: the pad's, or the neck's when the CPW is wider than the pad.
    conductor_half = max(pad_half, neck_half)

    component = gf.Component()

    # Conductor: the pad, then the taper to the neck
    component.add_polygon(
        [
            (0, pad_half),
            (x_pad_end, pad_half),
            (x_neck, neck_half),
            (x_neck, -neck_half),
            (x_pad_end, -pad_half),
            (0, -pad_half),
        ],
        layer=draw_layer,
    )

    # Ground clearance around the conductor
    mask_half = conductor_half + side_gap_height
    component.add_polygon(
        [
            (-end_gap_width, mask_half),
            (x_pad_end, mask_half),
            (x_neck, neck_half + neck_gap),
            (x_neck, -(neck_half + neck_gap)),
            (x_pad_end, -mask_half),
            (-end_gap_width, -mask_half),
        ],
        layer=ground_mask_layer,
    )

    # The lumped-port sheet spans the end gap and lands one database unit on
    # the ground and on the pad, as the grounded_square_pad_qubit_coupon sheet does, so it
    # touches exactly the two conductors it joins. It stops short of the pad's
    # sides: a sheet as wide as the pad leaves edges as short as its landing on
    # the pad's side walls, which SCGSim's meshing check refuses below 10 grid
    # steps (#67).
    landing = component.kcl.dbu
    sheet_half = pad_half - _LAUNCHER_SHEET_INSET_UM
    component.add_polygon(
        [
            (-end_gap_width - landing, sheet_half),
            (landing, sheet_half),
            (landing, -sheet_half),
            (-end_gap_width - landing, -sheet_half),
        ],
        layer=sim_boundary_layer,
    )

    # Etch: the ground clearance minus the conductor (R13)
    component = add_etch_for_component(
        component=component,
        draw_layer=draw_layer,
        mask_layer=ground_mask_layer,
        etch_layer=etch_layer,
    )

    # Ports
    component.add_port(
        name="o_neck",
        center=(x_neck, 0),
        width=xs[CPW_DRAW].width,
        orientation=0,
        layer=draw_layer,
    )
    component.add_port(
        name="o_pad",
        center=(0, 0),
        width=pad_width,
        orientation=180,
        layer=draw_layer,
    )
    add_driven_lumped_port(
        component,
        name="o_lumped",
        center=(-end_gap_width / 2, 0),
        width=1,
        orientation=0,
        layer=sim_boundary_layer,
    )

    curves.record_sampling(component, curve_sampling)
    return component


if __name__ == "__main__":
    # Imported here so importing a cell module does not load the preview. The
    # launcher declares no component_semantics, so there is nothing to check (H5).
    from orcapen_sc_pdk.pdk import activate
    from orcapen_sc_pdk.preview import show

    activate()
    component = launcher()
    show(component)
