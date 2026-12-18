"""A floating CPW coupling bus with a T-shaped end at each end."""

import gdsfactory as gf
from gdsfactory.typings import CrossSectionSpec

import orcapen_sc_pdk.curve_sampling as curves
from orcapen_sc_pdk.helpers.layout import (
    add_etch_for_component,
    check_finite_positive,
    conductor_region,
    merge_component_layers,
    require_on_grid,
)
from orcapen_sc_pdk.ports import add_net_ports
from orcapen_sc_pdk.tech import LAYER


@gf.cell(tags=["layout", "cpw", "coupling", "t_end"])
def cpw_t_end(
    crossbar_length_um: float = 200.0,
    crossbar_width_um: float = 10.0,
    clearance_um: float = 20.0,
    cross_section: CrossSectionSpec = "cpw",
    curve_sampling: curves.CurveSampling = curves.FABRICATION,
) -> gf.Component:
    """Return a T-shaped CPW end: a crossbar across the end of a line, cleared of ground.

    The crossbar on ``D0_TOP_M1_DRAW`` is ``crossbar_width_um`` deep along the
    line and ``crossbar_length_um`` across it, centred on the line's axis. Port
    ``o1`` on its back face faces -x, as wide as ``cross_section``: the line's
    centre conductor joins there. Port ``o2`` on its front face faces +x, as
    wide as the crossbar: the face that couples to what is in front of it. The
    ground mask clears ``clearance_um`` around the crossbar on every side and
    the etch is derived from the mask and the metal (R13). The cell draws no
    ground (R19) and declares no conductor: the crossbar belongs to the line it
    ends.

    The defaults are a crossbar as long as the pad side of
    ``grounded_square_pad_qubit_coupon``, as wide as the PDK ``cpw`` centre
    conductor, with that cell's 20 µm gap as its clearance.
    Each length is at least 2 grid steps and on the grid; the crossbar is
    centred on the axis, so its length is a whole even number of grid steps,
    and at least the width of the line it ends.

    Args:
        crossbar_length_um: length of the crossbar, across the line, in µm.
        crossbar_width_um: width of the crossbar, along the line, in µm.
        clearance_um: ground clearance around the crossbar on every side, in µm.
        cross_section: the CPW cross-section of the line the end joins.
        curve_sampling: recorded with the cell; nothing here is curved.
    """
    for name, value in (
        ("crossbar_length_um", crossbar_length_um),
        ("crossbar_width_um", crossbar_width_um),
        ("clearance_um", clearance_um),
    ):
        check_finite_positive(name, value, drawn=True)
        require_on_grid(name, value)
    # Centred on the axis, the crossbar splits into two halves on the grid only when even.
    if gf.kcl.to_dbu(crossbar_length_um) % 2:
        raise ValueError(
            f"crossbar_length_um must be an even number of grid steps ({gf.kcl.dbu} um), "
            f"got {crossbar_length_um!r} um."
        )
    xs = gf.get_cross_section(cross_section)
    if crossbar_length_um < xs.width:
        raise ValueError(
            f"crossbar_length_um must be at least the line's centre width, {xs.width!r} um, "
            f"for the line to land on the crossbar, got {crossbar_length_um!r} um."
        )

    c = gf.Component()
    half = crossbar_length_um / 2

    # Crossbar, its back face on the origin
    c.add_polygon(
        [(0.0, -half), (crossbar_width_um, -half), (crossbar_width_um, half), (0.0, half)],
        layer=LAYER.D0_TOP_M1_DRAW,
    )

    # Ground clearance around the crossbar
    reach = half + clearance_um
    c.add_polygon(
        [
            (-clearance_um, -reach),
            (crossbar_width_um + clearance_um, -reach),
            (crossbar_width_um + clearance_um, reach),
            (-clearance_um, reach),
        ],
        layer=LAYER.D0_TOP_GROUND_MASK,
    )

    c = add_etch_for_component(c)
    c.add_port("o1", center=(0.0, 0.0), orientation=180.0, cross_section=xs)
    c.add_port(
        "o2",
        center=(crossbar_width_um, 0.0),
        width=crossbar_length_um,
        orientation=0.0,
        layer=LAYER.D0_TOP_M1_DRAW,
        port_type=c.ports["o1"].port_type,
    )
    curves.record_sampling(c, curve_sampling)
    return c


@gf.cell(tags=["layout", "cpw", "coupling", "bus"])
def cpw_coupling_bus(
    length_um: float = 46.0,
    crossbar_length_um: float = 200.0,
    crossbar_width_um: float = 10.0,
    clearance_um: float = 20.0,
    cross_section: CrossSectionSpec = "cpw",
    curve_sampling: curves.CurveSampling = curves.FABRICATION,
) -> gf.Component:
    """Return a straight CPW line with a ``cpw_t_end`` at each end: a floating coupling bus.

    The line of ``cross_section`` (the PDK ``cpw``: a 10 µm centre conductor in
    6 µm gaps) runs ``length_um`` along x between the back faces of the two
    crossbars, centred on the origin. The line and both crossbars are one
    polygon on ``D0_TOP_M1_DRAW``, declared as ``CENTER``; it touches nothing,
    so the caller decides its Net. Port ``o1`` is the front face of the left
    crossbar, facing -x, and ``o2`` that of the right one, facing +x. The
    ground mask is the line's and each end's clearance; the etch is derived
    from the mask and the metal (R13). The cell draws no ground (R19).

    ``length_um`` is at least 2 grid steps and on the grid, and the line is
    centred on the origin, so it is a whole even number of grid steps. The end
    parameters go to ``cpw_t_end``, which checks them.

    Args:
        length_um: length of the line between the two crossbars, in µm.
        crossbar_length_um: length of each crossbar, across the line, in µm.
        crossbar_width_um: width of each crossbar, along the line, in µm.
        clearance_um: ground clearance around each crossbar, in µm.
        cross_section: the CPW cross-section of the line.
        curve_sampling: passed to the ends and recorded; nothing here is curved.
    """
    check_finite_positive("length_um", length_um, drawn=True)
    require_on_grid("length_um", length_um)
    # Centred on the origin, the line splits into two halves on the grid only when even.
    if gf.kcl.to_dbu(length_um) % 2:
        raise ValueError(
            f"length_um must be an even number of grid steps ({gf.kcl.dbu} um), "
            f"got {length_um!r} um."
        )
    end = cpw_t_end(
        crossbar_length_um=crossbar_length_um,
        crossbar_width_um=crossbar_width_um,
        clearance_um=clearance_um,
        cross_section=cross_section,
        curve_sampling=curve_sampling,
    )

    parts = gf.Component()

    # Line, centred on the origin
    line = parts << gf.components.straight(length=length_um, cross_section=cross_section)
    line.dmove((-length_um / 2, 0.0))

    # T ends, joined at the line's two ends
    for port_name in ("o1", "o2"):
        (parts << end).connect("o1", line.ports[port_name])

    # One centre conductor and one mask, then the etch from them (R13)
    c = add_etch_for_component(
        merge_component_layers([parts], layers=[LAYER.D0_TOP_M1_DRAW, LAYER.D0_TOP_GROUND_MASK])
    )
    front = length_um / 2 + crossbar_width_um
    for port_name, x, orientation in (("o1", -front, 180.0), ("o2", front, 0.0)):
        c.add_port(
            port_name,
            center=(x, 0.0),
            width=crossbar_length_um,
            orientation=orientation,
            layer=LAYER.D0_TOP_M1_DRAW,
            port_type=end.ports["o2"].port_type,
        )

    c.info["component_semantics"] = {
        "schema_version": 2,
        "conductor_regions": [
            conductor_region("CENTER", "D0_TOP_M1", LAYER.D0_TOP_M1_DRAW, (0.0, 0.0)),
        ],
    }
    add_net_ports(c)
    curves.record_sampling(c, curve_sampling)
    return c


__all__ = ["cpw_coupling_bus", "cpw_t_end"]


if __name__ == "__main__":
    # Imported here so importing a cell module loads neither the preview nor the check.
    from orcapen_sc_pdk.checks import check_simulation_drc
    from orcapen_sc_pdk.pdk import activate
    from orcapen_sc_pdk.preview import show

    RUN_SIMULATION_DRC = False

    activate()
    # The bus draws no ground, so SCGSim models it only on a die: the 2Q coupon places it.
    component = gf.get_component("bus_coupled_floating_qubits_coupon")
    show(component)
    if RUN_SIMULATION_DRC:
        check_simulation_drc(component)
