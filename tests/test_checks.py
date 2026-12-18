"""check_simulation_drc says why it cannot check, before SCGSim is needed for the check itself."""

import sys

import gdsfactory as gf
import pytest

from orcapen_sc_pdk.checks import check_simulation_drc
from orcapen_sc_pdk.pdk import PDK
from orcapen_sc_pdk.tech import LAYER


def test_a_component_without_semantics_is_refused_with_the_reason() -> None:
    PDK.activate()
    layout_only = gf.components.rectangle(size=(10.0, 10.0), layer=LAYER.D0_TOP_M1_DRAW)
    with pytest.raises(ValueError, match="declares no component_semantics"):
        check_simulation_drc(layout_only)


def test_a_missing_scgsim_names_the_dependency_group(monkeypatch) -> None:
    PDK.activate()
    # A None entry fails the import as an environment without SCGSim does.
    monkeypatch.setitem(sys.modules, "scgsim.geometry", None)
    with pytest.raises(ModuleNotFoundError, match="palace-notebooks"):
        check_simulation_drc(PDK.get_component("grounded_square_pad_qubit_coupon"))
