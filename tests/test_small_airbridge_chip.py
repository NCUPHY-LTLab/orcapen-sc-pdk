"""small_airbridge_chip as SCGSim's Palace Driven acceptance case (Issue #67).

The chip forwards both launcher lumped-port sheets as its own ports and
declares component_semantics v2 for its signal, ground and sheets. Each sheet
lands one database unit (1 nm) on the pad and on the ground and stays 1 µm
inside the pad's sides. SCGSim's own check of the same chip is in
``test_small_airbridge_chip_simulation_drc.py``.
"""

import gdsfactory as gf
import pytest

from orcapen_sc_pdk.cells.layout.cpw import launcher
from orcapen_sc_pdk.pdk import PDK
from orcapen_sc_pdk.port_metadata import SimulationPortType
from orcapen_sc_pdk.samples.simulation_demos import small_airbridge_chip
from orcapen_sc_pdk.tech import LAYER

LUMPED_PORTS = ("o_lumped_left", "o_lumped_right")


def test_chip_forwards_both_launcher_sheets_as_lumped_ports() -> None:
    PDK.activate()
    chip = small_airbridge_chip(airbridge_count=0)

    for name in LUMPED_PORTS:
        port = chip.ports[name]
        assert port.port_type == SimulationPortType.PALACE_LUMPED.value
        assert gf.get_layer_tuple(port.layer) == tuple(LAYER.D0_TOP_SIM_BOUNDARY)
    # Each sheet's middle: launcher neck at 450 µm, pad end 300 µm further, half the 85 µm gap.
    assert chip.ports["o_lumped_left"].center == (-792.5, 0.0)
    assert chip.ports["o_lumped_right"].center == (792.5, 0.0)
    semantics = chip.info["component_semantics"]
    assert semantics["schema_version"] == 2
    assert [entry["name"] for entry in semantics["ports"]] == list(LUMPED_PORTS)


def test_launcher_sheet_lands_one_dbu_on_pad_and_ground_inside_the_pad_sides() -> None:
    PDK.activate()
    component = launcher()
    dbu = component.kcl.dbu
    sheet = component.dbbox(gf.get_layer(LAYER.D0_TOP_SIM_BOUNDARY))
    pad = component.dbbox(gf.get_layer(LAYER.D0_TOP_M1_DRAW))
    # The ground starts where the ground mask ends, beyond the end gap.
    mask = component.dbbox(gf.get_layer(LAYER.D0_TOP_GROUND_MASK))

    assert sheet.right - pad.left == pytest.approx(dbu)
    assert mask.left - sheet.left == pytest.approx(dbu)
    assert pad.top - sheet.top == pytest.approx(1.0)
    assert sheet.bottom - pad.bottom == pytest.approx(1.0)


def test_launcher_rejects_a_pad_too_narrow_for_its_sheet() -> None:
    PDK.activate()
    with pytest.raises(ValueError, match="pad_width must exceed 2.0 um"):
        launcher(pad_width=2.0)


def test_chip_on_other_layers_declares_no_semantics() -> None:
    PDK.activate()
    chip = small_airbridge_chip(airbridge_count=0, sim_boundary_layer=LAYER.D1_BOTTOM_SIM_BOUNDARY)

    assert "component_semantics" not in chip.info
