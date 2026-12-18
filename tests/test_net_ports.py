"""Net ports: every declared selector point is labelled, and parents never copy the labels."""

import gdsfactory as gf
import pytest

from orcapen_sc_pdk.cells.layout.qubit import kosen2024_flip_chip_xmon_qubit
from orcapen_sc_pdk.cells.simulation.scgsim.tsv import (
    get_tsv_source_records,
    tsv_grounded_square_pad_qubit,
)
from orcapen_sc_pdk.helpers.assembly import place_flip_chip_ground_short_bumps
from orcapen_sc_pdk.pdk import PDK
from orcapen_sc_pdk.ports import NON_SIMULATION_PORT_TYPES, add_net_ports
from orcapen_sc_pdk.samples.simulation_demos import small_airbridge_chip
from orcapen_sc_pdk.tech import LAYER

# Settings that change which conductors a registered cell declares.
VARIANTS = [
    ("disk_flip_chip_qubit", {"include_ground": False}),
    ("disk_flip_chip_qubit", {"tc_grounded_sides": ()}),
    ("disk_flip_chip_qubit", {"include_tc": False}),
    ("grounded_circular_pad_qubit_coupon", {"inner_radius_um": 80.0}),
    (
        "airbridge",
        {
            "airbridge_draw_layer": LAYER.D1_BOTTOM_AB_DRAW,
            "airbridge_via_layer": LAYER.D1_BOTTOM_AB_VIA,
        },
    ),
    ("airbridge", {"airbridge_via_layer": LAYER.D1_BOTTOM_AB_VIA}),
    ("indium_bump", {"indium_bump_layer": LAYER.D1_D2_INDIUM_BUMP}),
]
# Sample chips that declare conductors but are not registered cells.
SAMPLES = [(small_airbridge_chip, {})]
BUILDS = [(name, {}) for name in sorted(PDK.cells)] + VARIANTS + SAMPLES


def _declared_selector_points(semantics) -> list[tuple[str, tuple[float, float], tuple]]:
    """Each selector point in declaration order, as (net, point, layer)."""
    points = []
    for region in semantics.get("conductor_regions", ()):
        geometry = region.get("geometry", {})
        if "selector_point_um" in geometry:
            points.append(
                (region["semantic_id"], geometry["selector_point_um"], region["gds_layer"])
            )
        for point in geometry.get("include_selector_points_um", ()):
            points.append((region["semantic_id"], point, geometry["include_layer"]))
    for contribution in semantics.get("ground_plane_contributions", ()):
        if "selector_point_um" in contribution:
            points.append(
                (contribution["plane_id"], contribution["selector_point_um"], contribution["layer"])
            )
    return points


def _net_ports(component) -> list[gf.Port]:
    return [port for port in component.ports if port.port_type == "net_label"]


@pytest.mark.parametrize(
    ("name", "settings"), BUILDS, ids=lambda value: getattr(value, "__name__", str(value))
)
def test_every_declared_selector_point_has_its_net_port(name, settings) -> None:
    PDK.activate()
    component = PDK.get_component(name, **settings)
    declared = _declared_selector_points(component.info.get("component_semantics", {}))
    ports = _net_ports(component)

    # @gf.cell snaps returned ports to the database grid, so a centre is the
    # selector point rounded to the nearest database unit.
    on_grid = component.kcl.dbu / 2
    assert len(ports) == len(declared)
    assert len({port.name for port in ports}) == len(ports)
    for port, (net, point, layer) in zip(ports, declared, strict=True):
        assert port.name.split("#")[0] == f"net:{net}"
        assert tuple(port.dcenter) == pytest.approx(
            tuple(float(value) for value in point), abs=on_grid
        )
        assert gf.get_layer_tuple(port.layer) == tuple(layer)
        assert port.dwidth == pytest.approx(1.0)


def test_cells_with_selector_points_are_labelled() -> None:
    # Guards the sweep above against passing because nothing declares a point.
    PDK.activate()
    labelled = {name for name in PDK.cells if _net_ports(PDK.get_component(name))}
    assert labelled == {
        "airbridge",
        "bspline_strip",
        "grounded_circular_pad_qubit_coupon",
        "cpw_airbridge_coupon",
        "cpw_coupling_bus",
        "disk_flip_chip_qubit",
        "finite_ground_cpw_coupon",
        "floating_square_pad_qubit",
        "indium_bump",
        "interpolation_spline_strip",
        "kosen2024_flip_chip_xmon_qubit",
        "grounded_square_pad_qubit_coupon",
        "straight_to_circular_strip",
    }


def test_repeated_nets_are_numbered_in_declaration_order() -> None:
    PDK.activate()
    component = PDK.get_component("disk_flip_chip_qubit", include_ground=False)
    assert [port.name for port in _net_ports(component)] == [
        "net:Disk",
        "net:RO",
        "net:XY",
        "net:D1_BOTTOM_GROUND_PLANE",
        "net:D1_BOTTOM_GROUND_PLANE#2",
        "net:D1_BOTTOM_GROUND_PLANE#3",
        "net:D1_BOTTOM_GROUND_PLANE#4",
    ]


def test_net_ports_follow_every_selector_form() -> None:
    PDK.activate()
    draw = tuple(LAYER.D0_TOP_M1_DRAW)
    mask = tuple(LAYER.D0_TOP_GROUND_MASK)
    component = gf.Component()
    component.info["component_semantics"] = {
        "schema_version": 2,
        "conductor_regions": [
            {
                "semantic_id": "PAD",
                "level": "D0_TOP_M1",
                "gds_layer": draw,
                "geometry": {"geometry_source": "gds_polygon", "selector_point_um": (1.5, -2.25)},
            },
            {
                "semantic_id": "GROUND",
                "level": "D0_TOP_M1",
                "gds_layer": mask,
                "geometry": {
                    "include_layer": draw,
                    "include_selector_points_um": [(100.0, 0.0), (-100.0, 0.0)],
                },
            },
            {"semantic_id": "UNSELECTED", "level": "D0_TOP_M1", "gds_layer": draw},
        ],
        "ground_plane_contributions": [
            {
                "local_id": "STUB",
                "plane_id": "GROUND",
                "level": "D0_TOP_M1",
                "layer": draw,
                "selector_point_um": (0.0, 50.0),
            }
        ],
    }

    ports = add_net_ports(component)

    assert [
        (port.name, port.port_type, tuple(port.dcenter), gf.get_layer_tuple(port.layer))
        for port in ports
    ] == [
        ("net:PAD", "net_label", (1.5, -2.25), draw),
        ("net:GROUND", "net_label", (100.0, 0.0), draw),
        ("net:GROUND#2", "net_label", (-100.0, 0.0), draw),
        ("net:GROUND#3", "net_label", (0.0, 50.0), draw),
    ]
    assert [port.name for port in component.ports] == [port.name for port in ports]


def test_net_label_is_registered_and_ignored_for_simulation() -> None:
    PDK.activate()
    assert NON_SIMULATION_PORT_TYPES == ("net_label",)
    assert "net_label" in gf.CONF.port_types


def test_ground_short_coupon_carries_no_child_net_ports() -> None:
    PDK.activate()
    device = kosen2024_flip_chip_xmon_qubit(bump_ring_count_per_side=0)
    coupon = place_flip_chip_ground_short_bumps(device, coupon_padding_um=150.0)

    assert _net_ports(device)
    assert _net_ports(coupon.component) == []
    assert [port.name for port in coupon.component.ports] == [
        port.name for port in device.ports if port.port_type not in NON_SIMULATION_PORT_TYPES
    ]


def test_tsv_source_records_skip_net_ports() -> None:
    PDK.activate()
    component = tsv_grounded_square_pad_qubit().copy()
    component.add_port(
        name="net:PAD",
        center=(0.0, 0.0),
        width=1.0,
        orientation=0.0,
        layer=LAYER.D0_TOP_M1_DRAW,
        port_type="net_label",
    )
    host = {
        "semantic_id": "HOST",
        "role": "solution_region",
        "material_id": "vacuum",
        "material_kind": "dielectric",
        "priority": 0,
        "geometry_kind": "domain",
        "geometry": {},
    }

    records = get_tsv_source_records(component, host_solution_region=host)

    source_ports = records["geometry_input"]["metadata"]["source_ports"]
    assert [record["name"] for record in source_ports] == ["o_junction_lumped"]
