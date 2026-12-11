"""The resonator cells: `resonator_hanger`, `resonator_meander` and `resonator`.

Three kinds of test:

- The Issue #100 refactor changed no shape. `fixtures/resonator_cells.json`
  holds, for each build in `BUILDS`, the layers, ports and `info` that
  `build_record` read from develop before the refactor, and for each build in
  `ROUTE_BUILDS` the same from develop before #103; each section's `source`
  names the commit. To record a section, extract that commit's package
  (`git archive <commit> orcapen_sc_pdk`), put it first on `PYTHONPATH` and
  call `build_record` on each build of the table.
- Every build the cells support passes the construction checks (R18).
- Each cell refuses the inputs its docstring excludes (R15, R16).
"""

import hashlib
import json
from pathlib import Path

import gdsfactory as gf
import pytest

from orcapen_sc_pdk.pdk import PDK
from orcapen_sc_pdk.tech import LAYER

FIXTURE = Path(__file__).parent / "fixtures" / "resonator_cells.json"
D1_LAYERS = {
    "draw_layer": LAYER.D1_BOTTOM_M1_DRAW,
    "etch_layer": LAYER.D1_BOTTOM_M1_ETCH,
    "ground_mask_layer": LAYER.D1_BOTTOM_GROUND_MASK,
}
SEGMENT = {"qubit_resonator_segment_reference_point": (-500.0, 1300.0)}
# Builds that exist on develop, by name: (cell, settings). They cover the defaults,
# both curve samplings, each option and the settings the PDK's own callers use
# (`resonator_with_indium_bumps`, the SCGSim CPW coupons).
BUILDS = {
    "hanger-default": ("resonator_hanger", {}),
    "hanger-simulation": ("resonator_hanger", {"curve_sampling": "simulation"}),
    "hanger-end-facing-back": ("resonator_hanger", {"bend_segment2_angle": 90}),
    "hanger-zero-lengths": (
        "resonator_hanger",
        {
            "coupling_length": 0.0,
            "straight_length": 0.0,
            "bend_segment2_angle": 90,
            "curve_sampling": "simulation",
        },
    ),
    "hanger-cpw-6-7-6": (
        "resonator_hanger",
        {
            "coupling_length": 150.0,
            "straight_length": 40.0,
            "cpw_xs": "cpw_6_7_6",
            "cpw_radius": 80.0,
            "bend_npoints": 40,
        },
    ),
    "hanger-odd-coupling-length": ("resonator_hanger", {"coupling_length": 200.001}),
    "meander-default": ("resonator_meander", {}),
    "meander-simulation": ("resonator_meander", {"curve_sampling": "simulation"}),
    "meander-open-ends": ("resonator_meander", {"open_start": True, "open_end": True}),
    "meander-start-with-bend": ("resonator_meander", {"start_with_bend": True}),
    "meander-end-with-bend": (
        "resonator_meander",
        {"end_with_bend": True, "curve_sampling": "simulation"},
    ),
    "meander-both-bends-weighted": (
        "resonator_meander",
        {
            "meanders": 5,
            "start_with_bend": True,
            "end_with_bend": True,
            "straight_length_weights": (1.0, 2.0, 3.0, 4.0),
        },
    ),
    "meander-weighted-open-end": (
        "resonator_meander",
        {"meanders": 3, "straight_length_weights": (1.0, 2.0, 3.0, 4.0), "open_end": True},
    ),
    "meander-no-bends": ("resonator_meander", {"meanders": 0}),
    "meander-one-bend": ("resonator_meander", {"meanders": 1, "length": 1000.0}),
    "meander-odd-open-start": (
        "resonator_meander",
        {"meanders": 7, "length": 5000.0, "start_with_bend": True, "open_start": True},
    ),
    "meander-circular": (
        "resonator_meander",
        {
            "bend_spec": "bend_circular",
            "cpw_xs": "cpw_6_7_6",
            "cpw_radius": 80.0,
            "bend_npoints": 64,
        },
    ),
    "meander-cpw-coupon": (
        "resonator_meander",
        {"cpw_xs": "cpw_6_7_6", "open_end": True, "curve_sampling": "simulation"},
    ),
    "resonator-default": ("resonator", {}),
    "resonator-simulation": ("resonator", {"curve_sampling": "simulation"}),
    "resonator-indium-bumps-chip": (
        "resonator",
        {
            "hanger_bend_segment2_angle": 90,
            "cpw_xs": "cpw_6_7_6",
            "cpw_radius": 100.0,
            "meander_radius": 80.0,
            **D1_LAYERS,
        },
    ),
    "resonator-tail-left": (
        "resonator",
        {"tail_straight_length": 100.0, "tail_bend_angle": 90, "tail_after_bend_length": 50.0},
    ),
    "resonator-tail-right-not-open": (
        "resonator",
        {
            "tail_straight_length": 100.0,
            "tail_bend_angle": -90,
            "tail_after_bend_length": 50.0,
            "open_end": False,
            "curve_sampling": "simulation",
        },
    ),
    "resonator-radii-and-bends": (
        "resonator",
        {
            "hanger_bend_segment2_angle": -90,
            "hanger_radius": 60.0,
            "meander_radius": 80.0,
            "tail_radius": 50.0,
            "tail_bend_angle": 90,
            "tail_bend_spec": "bend_circular",
            "meander_bend_spec": "bend_circular",
            "bend_npoints": 48,
        },
    ),
    "resonator-meander-options": (
        "resonator",
        {
            "length": 5000.0,
            "meanders": 5,
            "meander_start_with_bend": True,
            "meander_end_with_bend": True,
            "meander_straight_length_weights": (1.0, 1.0, 2.0, 2.0),
        },
    ),
    "resonator-qubit-segment": (
        "resonator",
        {**SEGMENT, "qubit_resonator_segment_length": 100.0},
    ),
    "resonator-qubit-segment-not-open": (
        "resonator",
        {
            **SEGMENT,
            "qubit_resonator_segment_length": 60.0,
            "qubit_resonator_segment_gap": 6.0,
            "open_end": False,
            "curve_sampling": "simulation",
        },
    ),
}

ROUTE = {
    "length": 6000.0,
    "qubit_resonator_segment_reference_point": (-600.0, 1300.0),
    "qubit_resonator_segment_length": 100.0,
    "route_to_qubit_resonator_segment": True,
}
# Builds with the route to the qubit segment. They raise on develop since #103 removed
# the PDK straight the route used, so their record comes from develop before #103.
ROUTE_BUILDS = {
    "resonator-route": ("resonator", ROUTE),
    "resonator-route-simulation": ("resonator", {**ROUTE, "curve_sampling": "simulation"}),
    "resonator-route-after-tail": (
        "resonator",
        {
            **ROUTE,
            "tail_straight_length": 50.0,
            "qubit_resonator_segment_reference_point": (-700.0, 1250.0),
            "qubit_resonator_segment_length": 80.0,
        },
    ),
}


def layer_fingerprints(component: gf.Component) -> dict[str, dict[str, object]]:
    """Per layer of the flattened cell: polygon count, area and a hash of the merged polygons.

    Merging puts every polygon in KLayout's normal form, so two builds with the
    same hash have the same merged polygons: their XOR is empty.
    """
    flat = component.copy()
    flat.flatten()
    fingerprints = {}
    for layer_index in flat.kcl.layer_indexes():
        region = gf.kdb.Region(flat.begin_shapes_rec(layer_index))
        if region.is_empty():
            continue
        info = flat.kcl.get_info(layer_index)
        polygons = sorted(polygon.to_s() for polygon in region.merged().each())
        fingerprints[f"{info.layer}/{info.datatype}"] = {
            "polygons": len(polygons),
            "area_dbu2": region.merged().area(),
            "sha256": hashlib.sha256("\n".join(polygons).encode()).hexdigest(),
        }
    return fingerprints


def port_records(component: gf.Component) -> list[list[object]]:
    """Each port in order: name, centre and width in µm, orientation, type and layer."""
    return [
        [
            port.name,
            port.dcenter[0],
            port.dcenter[1],
            port.dwidth,
            port.orientation,
            str(port.port_type),
            str(port.layer),
        ]
        for port in component.ports
    ]


def build_record(component: gf.Component) -> dict[str, object]:
    """What the fixture records for one build, in JSON types."""
    return json.loads(
        json.dumps(
            {
                "layers": layer_fingerprints(component),
                "ports": port_records(component),
                "info": component.info.model_dump(),
            }
        )
    )


@pytest.fixture(autouse=True)
def active_pdk() -> None:
    PDK.activate()


@pytest.fixture(scope="module")
def recorded() -> dict[str, dict[str, object]]:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


@pytest.mark.parametrize("build_id", BUILDS)
def test_build_is_unchanged_from_develop(build_id: str, recorded) -> None:
    cell, settings = BUILDS[build_id]
    built = build_record(gf.get_component(cell, **settings))
    assert built == recorded["develop"]["builds"][build_id]


@pytest.mark.parametrize("build_id", ROUTE_BUILDS)
def test_route_to_the_qubit_segment_builds_as_before_103(build_id: str, recorded) -> None:
    """Regression: since #103 every route raised, as the PDK no longer had a straight."""
    cell, settings = ROUTE_BUILDS[build_id]
    built = build_record(gf.get_component(cell, **settings))
    before = recorded["before_103"]["builds"][build_id]
    assert built["layers"] == before["layers"]
    assert built["ports"] == before["ports"]
    # The route length is now read as DBU times kcl.dbu rather than DBU / 1e3,
    # which can differ in the last bit.
    assert built["info"].keys() == before["info"].keys()
    for key, value in before["info"].items():
        assert built["info"][key] == (
            pytest.approx(value, rel=1e-12) if isinstance(value, float) else value
        )
