"""A floating qubit drawn as an LC: two square pads joined by a junction sheet."""

import gdsfactory as gf

import orcapen_sc_pdk.curve_sampling as curves
from orcapen_sc_pdk.helpers.layout import check_finite_positive, conductor_region, require_on_grid
from orcapen_sc_pdk.ports import add_junction_lumped_port, add_net_ports
from orcapen_sc_pdk.tech import LAYER


@gf.cell(tags=["layout", "qubit", "floating", "junction"])
def floating_square_pad_qubit(
    pad_side_um: float = 200.0,
    pad_gap_um: float = 20.0,
    junction_width_um: float = 2.0,
    curve_sampling: curves.CurveSampling = curves.FABRICATION,
) -> gf.Component:
    """Return a floating square pad qubit: two square pads joined by a junction sheet.

    The pads sit side by side and the sheet spans the gap between them.

    The pads are ``PAD_A`` on the left and ``PAD_B`` on the right, both on
    ``D0_TOP_M1_DRAW`` and neither grounded; the qubit is centred on the origin.
    The junction sheet on ``D0_TOP_SIM_BOUNDARY`` spans the gap and runs 1 grid
    step into each pad, so it lands on both after the GDS round trip; its port
    ``o_junction_lumped`` sits at the origin and points from ``PAD_A`` to
    ``PAD_B``. The sheet is not metal, and its inductance belongs to the
    simulation that uses it. The cell draws no ground and no die: place it in
    a ground opening on a die, as ``floating_square_pad_qubit_coupon`` does.

    The defaults are SimplePad's (``grounded_square_pad_qubit_coupon``) pad and junction
    sheet, with the pad-to-ground gap of SimplePad as the gap between the pads.
    The pads and the sheet are centred on an axis, so each length is a whole
    even number of grid steps, at least 2 grid steps; the sheet is no wider
    than a pad. ``curve_sampling`` is recorded; the cell draws no curve.

    Args:
        pad_side_um: side of each square pad, in µm.
        pad_gap_um: distance between the two pads, which the sheet spans, in µm.
        junction_width_um: width of the junction sheet, across the gap, in µm.
        curve_sampling: recorded with the cell, as every PDK cell records it.
    """
    for name, value in (
        ("pad_side_um", pad_side_um),
        ("pad_gap_um", pad_gap_um),
        ("junction_width_um", junction_width_um),
    ):
        check_finite_positive(name, value, drawn=True)
        require_on_grid(name, value)
        # Centred on an axis, a length splits into two halves on the grid only when it is even.
        if gf.kcl.to_dbu(value) % 2:
            raise ValueError(
                f"{name} must be an even number of grid steps ({gf.kcl.dbu} um), got {value!r} um."
            )
    if junction_width_um > pad_side_um:
        raise ValueError(
            f"junction_width_um must be at most pad_side_um ({pad_side_um!r} um) to land on "
            f"the pad edge, got {junction_width_um!r} um."
        )

    c = gf.Component()
    pad_center_x = (pad_side_um + pad_gap_um) / 2

    # Pads, left (PAD_A) and right (PAD_B) of the gap
    for x in (-pad_center_x, pad_center_x):
        pad = c << gf.components.rectangle(
            size=(pad_side_um, pad_side_um), centered=True, layer=LAYER.D0_TOP_M1_DRAW
        )
        pad.dmove((x, 0.0))

    # Junction sheet across the gap, one grid step into each pad
    sheet_overlap_um = c.kcl.dbu
    c << gf.components.rectangle(
        size=(pad_gap_um + 2 * sheet_overlap_um, junction_width_um),
        centered=True,
        layer=LAYER.D0_TOP_SIM_BOUNDARY,
    )
    add_junction_lumped_port(
        c,
        name="o_junction_lumped",
        center=(0.0, 0.0),
        width=junction_width_um,
        orientation=0.0,
        layer=LAYER.D0_TOP_SIM_BOUNDARY,
    )

    c.info["component_semantics"] = {
        "schema_version": 2,
        "conductor_regions": [
            conductor_region("PAD_A", "D0_TOP_M1", LAYER.D0_TOP_M1_DRAW, (-pad_center_x, 0.0)),
            conductor_region("PAD_B", "D0_TOP_M1", LAYER.D0_TOP_M1_DRAW, (pad_center_x, 0.0)),
        ],
        "ports": [
            {
                "name": "o_junction_lumped",
                "layer": tuple(LAYER.D0_TOP_SIM_BOUNDARY),
                "target_layer": "D0_TOP_M1",
            }
        ],
    }
    add_net_ports(c)
    curves.record_sampling(c, curve_sampling)
    return c


__all__ = ["floating_square_pad_qubit"]


if __name__ == "__main__":
    # Imported here so importing a cell module loads neither the preview nor the check.
    from orcapen_sc_pdk.checks import check_simulation_drc
    from orcapen_sc_pdk.pdk import activate
    from orcapen_sc_pdk.preview import show

    RUN_SIMULATION_DRC = False

    activate()
    # The qubit draws no ground, so SCGSim models it only on a die: the single coupon places it.
    component = gf.get_component("floating_square_pad_qubit_coupon")
    show(component)
    if RUN_SIMULATION_DRC:
        check_simulation_drc(component)
