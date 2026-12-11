"""SCGSim's own check of small_airbridge_chip with both lumped ports (Issue #67).

``plan.prepare()`` binds each launcher sheet to the two conductors it lands
on, and ``EigenmodeSim.simulation_drc`` builds the model with every lumped
port cut and runs its geometry and meshing stages. SCGSim's Palace Driven
acceptance uses ``airbridge_count=0`` at two launcher spacings.
"""

import pytest

from orcapen_sc_pdk import get_material_records
from orcapen_sc_pdk.pdk import PDK
from orcapen_sc_pdk.samples.simulation_demos import small_airbridge_chip
from orcapen_sc_pdk.tech import get_single_die_layer_stack

# SCGSim is in the `palace-notebooks` group, which the package job does not install.
pytest.importorskip("scgsim", reason="needs the palace-notebooks dependency group")

from scgsim.geometry import GeometryPlan, LumpedPort  # noqa: E402
from scgsim.palace import EigenmodeSim  # noqa: E402

LUMPED_PORTS = ("o_lumped_left", "o_lumped_right")
BRIDGE_PARTS = ("DECK", "PIER_MINUS", "PIER_PLUS")


@pytest.mark.parametrize(
    ("airbridge_count", "launcher_spacing", "chip_width"),
    [
        (0, 900.0, 2200.0),  # the acceptance chip
        (0, 1800.0, 3100.0),  # its second launcher spacing, on the wider die
        (3, 900.0, 2200.0),  # the sample's bridges, registered by their names
    ],
)
def test_scgsim_binds_both_sheets_and_meshes_the_chip(
    airbridge_count: int, launcher_spacing: float, chip_width: float
) -> None:
    PDK.activate()
    chip = small_airbridge_chip(
        airbridge_count=airbridge_count,
        launcher_spacing=launcher_spacing,
        chip_width=chip_width,
    )
    bridges = chip.info["airbridge_instance_names"]
    assert len(bridges) == airbridge_count

    plan = GeometryPlan(
        component=chip,
        root_id="chip",
        layer_stack=get_single_die_layer_stack(include_airbridges=airbridge_count > 0),
        material_records=get_material_records(),
        coupon_padding_um=0.0,
    )
    for name in bridges:
        plan.register_instance(f"chip/{name}", chip.insts[name])
    bridge_parts = tuple(f"chip/{name}/{part}" for name in bridges for part in BRIDGE_PARTS)
    plan.set_nets({"signal": ("chip/SIGNAL",), "ground": ("chip/GROUND", *bridge_parts)})
    # The vacuum and the port impedance are inputs of this check, not PDK facts.
    plan.set_vacuum_region(padding=(0.0, 0.0, 1000.0))
    plan.set_lumped_elements(
        [
            LumpedPort(f"chip/{name}", reference_net="ground", impedance_ohm=50.0)
            for name in LUMPED_PORTS
        ]
    )

    elements = plan.prepare().lumped_elements
    assert [(item.start.source_entity_id, item.end.source_entity_id) for item in elements] == [
        ("chip/GROUND", "chip/SIGNAL"),
        ("chip/GROUND", "chip/SIGNAL"),
    ]
    report = EigenmodeSim.simulation_drc(plan)
    assert report.geometry.passed
    assert report.meshing.passed
