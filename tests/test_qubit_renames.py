"""The pre-#143 cell names are gone; the qubit names replace them one for one."""

import pytest

import orcapen_sc_pdk.cells as pdk_cells
from orcapen_sc_pdk.pdk import PDK

RENAMES = {
    "square_pad_capacitor": "grounded_square_pad_qubit_coupon",
    "circular_pad_capacitor": "grounded_circular_pad_qubit_coupon",
    "floating_square_pad_pair": "floating_square_pad_qubit",
    "floating_pad_coupon": "floating_square_pad_qubit_coupon",
    "direct_coupled_floating_pads_coupon": "bus_coupled_floating_qubits_coupon",
}


@pytest.mark.parametrize(("old", "new"), RENAMES.items())
def test_old_name_is_removed_and_new_name_is_registered(old: str, new: str) -> None:
    assert old not in PDK.cells
    assert not hasattr(pdk_cells, old)
    assert old not in pdk_cells.__all__
    assert new in PDK.cells
    assert new in pdk_cells.__all__
