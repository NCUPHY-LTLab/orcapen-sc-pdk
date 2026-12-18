"""Public source inspection coupons composed from canonical OrcaPen children.

Activate the bound OrcaPen PDK before calling these zero-argument GF factories.
CONVERGING source geometry candidate; no native simulation behavior is implied.
Children retain local Entities; callers, not these cells, assign final Nets.
"""

import gdsfactory as gf

import orcapen_sc_pdk.curve_sampling as curves
from orcapen_sc_pdk.cells.layout.airbridge import airbridge
from orcapen_sc_pdk.cells.layout.indium import indium_bump
from orcapen_sc_pdk.cells.simulation.scgsim.grounded_pad_qubit_coupon import (
    grounded_square_pad_qubit_coupon,
)
from orcapen_sc_pdk.helpers.layout import conductor_region
from orcapen_sc_pdk.ports import add_net_ports
from orcapen_sc_pdk.tech import LAYER


@gf.cell(tags=["simulation", "chip", "grounded", "qubit", "flip_chip", "bump"])
def flip_chip_pad_coupon(
    curve_sampling: curves.CurveSampling = curves.FABRICATION,
) -> gf.Component:
    """Compose the default lower pad, the upper die's ground and four Ground bump sites.

    The upper ground is not drawn: the PDK recipe makes it the D1 die minus
    the D1 bottom-face ground mask, and with no mask drawn it is the whole
    face. Its outward normal is -Z. The lower child locator remains present
    but is unused in this coupon. The four bump children preserve their
    existing UBM source footprints.
    """
    c = gf.Component()
    lower = c << grounded_square_pad_qubit_coupon(curve_sampling=curve_sampling)
    lower.name = "LOWER_PAD_DIE"
    upper_substrate = c << gf.components.rectangle(
        size=(1000.0, 1000.0), centered=True, layer=LAYER.D1_SUBSTRATE_AREA
    )
    upper_substrate.name = "UPPER_SUBSTRATE"
    for x, y, name in (
        (-250.0, -250.0, "BUMP_MM"),
        (-250.0, 250.0, "BUMP_MP"),
        (250.0, -250.0, "BUMP_PM"),
        (250.0, 250.0, "BUMP_PP"),
    ):
        bump = c << indium_bump(curve_sampling=curve_sampling)
        bump.name = name
        bump.move((x, y))
    c.info["component_semantics"] = {
        "schema_version": 2,
        "conductor_regions": [
            {
                "semantic_id": "GROUND",
                "level": "D1_BOTTOM_M1",
                "gds_layer": tuple(LAYER.D1_BOTTOM_GROUND_MASK),
            }
        ],
    }
    add_net_ports(c)
    c.info["inspection_source_intent"] = {
        "contact_intent": "Ground-to-Ground only; no bump near central PAD",
        "unused_locator": "LOWER_PAD_DIE/o_junction_lumped; not forwarded or excited",
        "stack_selection": "get_two_die_flip_chip_layer_stack()",
        "final_electrical_nets": "caller-owned, not assigned",
        "upper_face": "D1_BOTTOM; outward -Z",
    }
    curves.record_sampling(c, curve_sampling)
    return c


@gf.cell(tags=["simulation", "cpw", "single_die", "airbridge"])
def cpw_airbridge_coupon(
    curve_sampling: curves.CurveSampling = curves.FABRICATION,
) -> gf.Component:
    """Compose a finite-ground Al CPW with the unchanged canonical bridge.

    The ground is not drawn: the PDK recipe makes it the die minus the mask
    over the signal and both 6 um gaps, one Entity ``GROUND`` that the piers
    land on. Preserve the existing partial 12 x 7 um deck/pier overlap, rather
    than extending the deck or modifying the nominal rectangular-prism process.
    """
    c = gf.Component()
    signal = c << gf.components.rectangle(
        size=(500.0, 10.0), centered=True, layer=LAYER.D0_TOP_M1_DRAW
    )
    signal.name = "SIGNAL"
    mask = c << gf.components.rectangle(
        size=(500.0, 22.0), centered=True, layer=LAYER.D0_TOP_GROUND_MASK
    )
    mask.name = "GROUND_MASK"
    substrate = c << gf.components.rectangle(
        size=(500.0, 182.0), centered=True, layer=LAYER.D0_SUBSTRATE_AREA
    )
    substrate.name = "SUBSTRATE"
    bridge = c << airbridge(curve_sampling=curve_sampling)
    bridge.name = "AIRBRIDGE"
    c.info["component_semantics"] = {
        "schema_version": 2,
        "conductor_regions": [
            conductor_region("SIGNAL", "D0_TOP_M1", LAYER.D0_TOP_M1_DRAW, (0.0, 0.0)),
            {
                "semantic_id": "GROUND",
                "level": "D0_TOP_M1",
                "gds_layer": tuple(LAYER.D0_TOP_GROUND_MASK),
            },
        ],
    }
    add_net_ports(c)
    c.info["inspection_source_intent"] = {
        "stack_selection": "get_single_die_layer_stack(include_airbridges=True)",
        "final_electrical_nets": "caller-owned, not assigned",
        "ports": (
            "no simulation or native port invented; the only ports are net_label "
            "annotation ports from add_net_ports"
        ),
    }
    curves.record_sampling(c, curve_sampling)
    return c


if __name__ == "__main__":
    # Imported here so importing a cell module loads neither the preview nor the check.
    from orcapen_sc_pdk.checks import check_simulation_drc
    from orcapen_sc_pdk.pdk import activate
    from orcapen_sc_pdk.preview import show

    RUN_SIMULATION_DRC = False

    activate()
    component = cpw_airbridge_coupon()
    show(component)
    if RUN_SIMULATION_DRC:
        check_simulation_drc(component)
