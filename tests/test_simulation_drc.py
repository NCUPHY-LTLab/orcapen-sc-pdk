"""Public simulation components pass SCGSim's layout check as they are drawn.

Each case builds a component with `curve_sampling="simulation"` and runs
`check_simulation_drc` with the Nets its Palace notebooks bind, once per Palace
simulation. A pass means the geometry models; it does not certify that a
drawing defect is absent. Without given Nets, the check binds the declared
`metadata.physical_net`, with one more Net for the conductors that declare none,
or else one Net for every conductor.
"""

import gdsfactory as gf
import pytest

import orcapen_sc_pdk
from orcapen_sc_pdk.cells.layout.disk_qubit import disk_flip_chip_qubit
from orcapen_sc_pdk.cells.layout.qubit import kosen2024_flip_chip_xmon_qubit
from orcapen_sc_pdk.checks import check_simulation_drc
from orcapen_sc_pdk.helpers.assembly import author_common_flip_chip_ground_planes
from orcapen_sc_pdk.tech import LAYER

# SCGSim is in the `palace-notebooks` group, which the package job does not install;
# the simulation-drc job does, and fails there if the install is broken.
pytest.importorskip("scgsim", reason="needs the palace-notebooks dependency group")

from scgsim.palace import EigenmodeSim, ElectrostaticSim  # noqa: E402

SIMULATIONS = (EigenmodeSim, ElectrostaticSim)
BUMP_NAMES = ("BUMP_MM", "BUMP_MP", "BUMP_PM", "BUMP_PP")

# Each cell with the Nets its simulations use, by Entity path below the cell.
CELL_NETS = {
    "grounded_square_pad_qubit_coupon": {"pad": ("PAD",), "ground": ("GROUND",)},
    "grounded_circular_pad_qubit_coupon": {"pad": ("PAD",), "ground": ("GROUND",)},
    "straight_to_circular_strip": {"trace": ("TRACE",)},
    "interpolation_spline_strip": {"trace": ("TRACE",)},
    "bspline_strip": {"trace": ("TRACE",)},
    "finite_ground_cpw_coupon": {"signal": ("SIGNAL",), "ground": ("GROUND",)},
    "cpw_airbridge_coupon": {
        "signal": ("SIGNAL",),
        "ground": (
            "GROUND",
            "AIRBRIDGE/DECK",
            "AIRBRIDGE/PIER_MINUS",
            "AIRBRIDGE/PIER_PLUS",
        ),
    },
    "floating_square_pad_qubit_coupon": {
        "pad_a": ("QUBIT/PAD_A",),
        "pad_b": ("QUBIT/PAD_B",),
        "ground": ("GROUND",),
    },
    "bus_coupled_floating_qubits_coupon": {
        "q1_pad_a": ("Q1/PAD_A",),
        "q1_pad_b": ("Q1/PAD_B",),
        "bus": ("BUS/CENTER",),
        "q2_pad_a": ("Q2/PAD_A",),
        "q2_pad_b": ("Q2/PAD_B",),
        "ground": ("GROUND",),
    },
    "flip_chip_pad_coupon": {
        "pad": ("LOWER_PAD_DIE/PAD",),
        "ground": (
            "LOWER_PAD_DIE/GROUND",
            "GROUND",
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


# The disk qubit's settings that #63 found with 1 DBU edges, beside its defaults.
DISK_QUBIT_SETTINGS = {
    "defaults": {},
    "tc_landing_span=30": {"tc_landing_span": 30.0},
    "tc_span=tc_landing_span=50": {"tc_span": 50.0, "tc_landing_span": 50.0},
    "tc_width=90, floating": {"tc_width": 90.0, "tc_grounded_sides": ()},
    "17.3° lead, 1 µm": {"include_tc": False, "junction_angle": 17.3, "junction_lead_width": 1.0},
    "17.3° thin lead, 0.5 µm": {
        "include_tc": False,
        "junction_angle": 17.3,
        "junction_lead_width": 0.5,
    },
}
# Lead widths from thin to wide, with the two just outside the band the cell
# refuses (below): 0.353 and 0.411 µm at the default junction width.
LEAD_WIDTHS = [0.3, 0.353, 0.411, 0.5, 0.6, 0.7, 1.0, 1.5, 2.0]
# From 0.354 to 0.410 µm a side of the junction's simulation sheet, 0.27 µm wide,
# passes within 10 grid steps of the corner where each lead's cap meets its side
# and its fan; SCGSim's meshing stage refuses the edge it leaves there (class A,
# measured: every width from 0.354 to 0.405 µm, at 315° or 17.3°). The cell
# refuses the band (#117).
LEAD_WIDTHS_IN_THE_SHEET_BAND = [0.354, 0.38, 0.4, 0.41]


def disk_qubit_assembly(**settings) -> gf.Component:
    """The site at the simulation sampling inside the common ground-plane assembly."""
    orcapen_sc_pdk.activate()
    return gf.container(
        disk_flip_chip_qubit(curve_sampling="simulation", **settings),
        function=author_common_flip_chip_ground_planes,
        copy_ports=False,
    )


@pytest.mark.parametrize("width", LEAD_WIDTHS)
@pytest.mark.parametrize("junction_angle", [315.0, 17.3])
def test_disk_qubit_lead_widths_pass_simulation_drc(width, junction_angle) -> None:
    """Each lead cap keeps a vertex at least 20 nm from where the sheet crosses it."""
    settings = {"junction_lead_width": width, "junction_angle": junction_angle}
    if junction_angle % 90 != 45:
        settings["include_tc"] = False
    reports = check_simulation_drc(disk_qubit_assembly(**settings))
    assert [report.passed for report in reports] == [True, True]


@pytest.mark.parametrize("width", LEAD_WIDTHS_IN_THE_SHEET_BAND)
@pytest.mark.parametrize("junction_angle", [315.0, 17.3])
def test_a_lead_width_in_the_sheet_band_is_refused(width, junction_angle) -> None:
    settings = {"junction_lead_width": width, "junction_angle": junction_angle}
    if junction_angle % 90 != 45:
        settings["include_tc"] = False
    message = "junction_lead_width must lie outside 0.3536 to 0.4101"
    with pytest.raises(ValueError, match=message):
        disk_qubit_assembly(**settings)


@pytest.mark.parametrize("settings", DISK_QUBIT_SETTINGS.values(), ids=DISK_QUBIT_SETTINGS)
def test_disk_qubit_passes_simulation_drc_in_the_ground_plane_assembly(settings) -> None:
    """SCGSim takes the site's ground only from a parent's die-face ground planes.

    The bumps inside the placed site are registered under it, and with the
    ground planes they declare no Net, so they share one.
    """
    reports = check_simulation_drc(disk_qubit_assembly(**settings))
    assert [report.passed for report in reports] == [True, True]


def test_kosen_xmon_qubit_passes_simulation_drc_in_the_ground_plane_assembly() -> None:
    """The Nets of the Kosen notebooks: the cross alone, everything else one ground.

    SCGSim takes the junction's ground arm only into a parent's die-face ground
    planes; the qubit is placed as "device", so its Entities lie below that name.
    """
    orcapen_sc_pdk.activate()
    parent = gf.Component()
    qubit = kosen2024_flip_chip_xmon_qubit(curve_sampling="simulation")
    parent.add_ref(qubit, name="device")
    nets = {
        "xmon_pad": ("device/D1_XMON_PAD",),
        "ground": (
            "D0_TOP_GROUND_PLANE",
            "D1_BOTTOM_GROUND_PLANE",
            *(f"device/D1_COUPLER_{index}" for index in range(1, 5)),
            *(f"device/{name}/D0_D1_INDIUM_BUMP" for name in qubit.info["bump_instance_names"]),
        ),
    }
    reports = check_simulation_drc(author_common_flip_chip_ground_planes(parent), nets=nets)
    assert [report.passed for report in reports] == [True, True]


def test_a_declared_net_named_like_the_fallback_keeps_its_members() -> None:
    """Regression: the conductors that name no Net replaced a declared Net called "undeclared"."""
    orcapen_sc_pdk.activate()
    c = pier_on_pad("undeclared", "undeclared")
    island = c << gf.components.rectangle(size=(20.0, 20.0), layer=LAYER.D0_TOP_M1_DRAW)
    island.dmove((150.0, 0.0))
    c.info["component_semantics"]["conductor_regions"].append(
        {
            "semantic_id": "ISLAND",
            "level": "D0_TOP_M1",
            "gds_layer": tuple(LAYER.D0_TOP_M1_DRAW),
            "geometry": {"geometry_source": "gds_polygon", "selector_point_um": (160.0, 10.0)},
        }
    )
    reports = check_simulation_drc(c)
    assert [report.passed for report in reports] == [True, True]
