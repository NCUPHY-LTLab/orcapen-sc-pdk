"""Public simulation components pass SCGSim's layout check as they are drawn.

Each case builds a component with `curve_sampling="simulation"` and runs
`check_simulation_drc` with the Nets its Palace notebooks bind, once per Palace
simulation. A pass means the geometry models; it does not certify that a
drawing defect is absent. Without given Nets, the check binds the declared
`metadata.physical_net`, or else one Net for every conductor.
"""

import gdsfactory as gf
import pytest

import orcapen_sc_pdk
from orcapen_sc_pdk.checks import check_simulation_drc
from orcapen_sc_pdk.tech import LAYER

# SCGSim is in the `palace-notebooks` group, which the package job does not install;
# the simulation-drc job does, and fails there if the install is broken.
pytest.importorskip("scgsim", reason="needs the palace-notebooks dependency group")

from scgsim.palace import EigenmodeSim, ElectrostaticSim  # noqa: E402

SIMULATIONS = (EigenmodeSim, ElectrostaticSim)
BUMP_NAMES = ("BUMP_MM", "BUMP_MP", "BUMP_PM", "BUMP_PP")

# Each cell with the Nets its simulations use, by Entity path below the cell.
CELL_NETS = {
    "square_pad_capacitor": {"pad": ("PAD",), "ground": ("GROUND",)},
    "circular_pad_capacitor": {"pad": ("PAD",), "ground": ("GROUND",)},
    "straight_to_circular_strip": {"trace": ("TRACE",)},
    "interpolation_spline_strip": {"trace": ("TRACE",)},
    "bspline_strip": {"trace": ("TRACE",)},
    "finite_ground_cpw_coupon": {
        "signal": ("SIGNAL",),
        "ground": ("GROUND_MINUS", "GROUND_PLUS"),
    },
    "cpw_airbridge_coupon": {
        "signal": ("SIGNAL",),
        "ground": (
            "GROUND_MINUS",
            "GROUND_PLUS",
            "AIRBRIDGE/DECK",
            "AIRBRIDGE/PIER_MINUS",
            "AIRBRIDGE/PIER_PLUS",
        ),
    },
    "flip_chip_pad_coupon": {
        "pad": ("LOWER_PAD_DIE/PAD",),
        "ground": (
            "LOWER_PAD_DIE/GROUND",
            "UPPER_GROUND",
            *(f"{name}/D0_D1_INDIUM_BUMP" for name in BUMP_NAMES),
        ),
    },
}


@pytest.mark.parametrize("simulation", SIMULATIONS, ids=lambda sim: sim.__name__)
@pytest.mark.parametrize("cell", CELL_NETS)
def test_simulation_component_passes_simulation_drc(cell: str, simulation) -> None:
    orcapen_sc_pdk.activate()
    component = gf.get_component(cell, curve_sampling="simulation")
    (report,) = check_simulation_drc(component, nets=CELL_NETS[cell], simulations=(simulation,))
    assert report.geometry.passed
    assert report.meshing.passed


@pytest.mark.parametrize("cell", ("bspline_strip", "interpolation_spline_strip"))
def test_spline_strips_declare_spline_curves_only_for_fabrication(cell: str) -> None:
    """SCGSim reads lines and arcs as curves, so the simulation strip is a polygon."""
    orcapen_sc_pdk.activate()
    simulation = gf.get_component(cell, curve_sampling="simulation")
    fabrication = gf.get_component(cell, curve_sampling="fabrication")
    assert "boundary_curves" not in simulation.info["component_semantics"]
    assert "boundary_curves" in fabrication.info["component_semantics"]


def pier_on_pad(pad_net: str | None, pier_net: str | None) -> gf.Component:
    """An airbridge pier standing on a pad, each with the physical_net given, if any."""
    c = gf.Component()
    c << gf.components.rectangle(size=(100.0, 100.0), centered=True, layer=LAYER.D0_TOP_M1_DRAW)
    c << gf.components.rectangle(size=(14.0, 14.0), centered=True, layer=LAYER.D0_TOP_AB_VIA)
    c << gf.components.rectangle(size=(400.0, 300.0), centered=True, layer=LAYER.D0_SUBSTRATE_AREA)
    regions = []
    for semantic_id, level, layer, net in (
        ("PAD", "D0_TOP_M1", LAYER.D0_TOP_M1_DRAW, pad_net),
        ("PIER", "D0_TOP_AIRBRIDGE_VIA", LAYER.D0_TOP_AB_VIA, pier_net),
    ):
        region = {
            "semantic_id": semantic_id,
            "level": level,
            "gds_layer": tuple(layer),
            "geometry": {"geometry_source": "gds_polygon", "selector_point_um": (0.0, 0.0)},
        }
        if net is not None:
            region["metadata"] = {"physical_net": net}
        regions.append(region)
    c.info["component_semantics"] = {"schema_version": 2, "conductor_regions": regions}
    return c


@pytest.mark.parametrize(
    ("pad_net", "pier_net", "binding"),
    [
        ("PAD", "PAD", "Nets from metadata.physical_net"),
        (None, None, "Nets from one Net for every conductor"),
    ],
)
def test_without_given_nets_the_check_binds_declared_or_one_net(
    pad_net, pier_net, binding, capsys
) -> None:
    orcapen_sc_pdk.activate()
    reports = check_simulation_drc(pier_on_pad(pad_net, pier_net))
    assert [report.passed for report in reports] == [True, True]
    assert capsys.readouterr().out.count(binding) == 2


def test_declared_physical_nets_that_touch_are_a_short() -> None:
    """The pier names another Net than its pad, so the declared Nets, not one Net, are bound."""
    orcapen_sc_pdk.activate()
    with pytest.raises(Exception, match="different-Net contact"):
        check_simulation_drc(pier_on_pad("PAD", "PIER"))
