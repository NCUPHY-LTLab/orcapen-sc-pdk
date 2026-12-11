"""The cells of `cells/layout/cpw.py`: recorded shape, construction, companion layers, inputs.

`BUILDS` names each build the tests check: every cell at its defaults and at
representative parameter sets, at both curve samplings where the cell has
curves. `fixtures/cpw_cell_shapes.json` records, for each build, a SHA-256 of
each layer's merged polygons and the ports. It was recorded from `develop` at
2c334db, before the Issue #100 refactor of the module, so a refactor that
changes no shape passes `test_shape_matches_the_record`. After a change that
is meant to alter a shape, record it again by running this file as a script
(`uv run python tests/test_cpw_cells.py`) and say in the PR which builds
changed and why.
"""

import hashlib
import json
import math
from pathlib import Path

import gdsfactory as gf
import pytest
from geometry_checks import construction_report

from orcapen_sc_pdk import activate
from orcapen_sc_pdk.cells.layout import cpw

RECORD = Path(__file__).parent / "fixtures" / "cpw_cell_shapes.json"
TWO_TRACE_CELLS = (
    "n_trace_mtl_section",
    "mtl_bend_coupling_section",
    "mtl_straight_bend_coupling_section",
    "mtl_straight_bend_transition",
    "mtl_bend_bend_transition",
)
SMALL_MTL = {
    "coupled_length": 120.001,
    "inter_trace_ground_width": 5.0,
    "bend_radius": 30.0,
    "cross_section": "cpw_6_10_6",
}
BUILDS = {
    "cpw_t_junction-default": ("cpw_t_junction", {}),
    "cpw_t_junction-short-676": (
        "cpw_t_junction",
        {"trunk_length": 60.0, "branch_length": 25.0, "cross_section": "cpw_6_7_6"},
    ),
    "cpw_t_junction-odd-15515-sim": (
        "cpw_t_junction",
        {
            "trunk_length": 333.333,
            "branch_length": 10.001,
            "cross_section": "cpw_15_5_15",
            "curve_sampling": "simulation",
        },
    ),
    "n_trace_mtl_section-default": ("n_trace_mtl_section", {}),
    "n_trace_mtl_section-odd": ("n_trace_mtl_section", {"length": 123.457}),
    "n_trace_mtl_section-unit-sim": (
        "n_trace_mtl_section",
        {"length": 1.0, "curve_sampling": "simulation"},
    ),
    "mtl_bend_coupling_section-default": ("mtl_bend_coupling_section", {}),
    "mtl_bend_coupling_section-sim": (
        "mtl_bend_coupling_section",
        {"curve_sampling": "simulation"},
    ),
    "mtl_bend_coupling_section-small": ("mtl_bend_coupling_section", SMALL_MTL),
    "mtl_straight_bend_coupling_section-default": ("mtl_straight_bend_coupling_section", {}),
    "mtl_straight_bend_coupling_section-sim": (
        "mtl_straight_bend_coupling_section",
        {"curve_sampling": "simulation"},
    ),
    "mtl_straight_bend_coupling_section-small": ("mtl_straight_bend_coupling_section", SMALL_MTL),
    "mtl_straight_bend_transition-default": ("mtl_straight_bend_transition", {}),
    "mtl_straight_bend_transition-leads-sim": (
        "mtl_straight_bend_transition",
        {
            "straight_length": 80.0,
            "mtl_lead_length": 20.0,
            "single_trace_lead_length": 50.0,
            "curve_sampling": "simulation",
        },
    ),
    "mtl_straight_bend_transition-mtl-lead-only": (
        "mtl_straight_bend_transition",
        {"mtl_lead_length": 12.5, "inter_trace_ground_width": 4.0, "bend_radius": 45.0},
    ),
    "mtl_straight_bend_transition-outer-lead-only": (
        "mtl_straight_bend_transition",
        {"single_trace_lead_length": 75.0, "cross_section": "cpw_6_10_6"},
    ),
    "mtl_bend_bend_transition-default": ("mtl_bend_bend_transition", {}),
    "mtl_bend_bend_transition-leads-sim": (
        "mtl_bend_bend_transition",
        {"mtl_lead_length": 20.0, "single_trace_lead_length": 50.0, "curve_sampling": "simulation"},
    ),
    "mtl_bend_bend_transition-mtl-lead-only": (
        "mtl_bend_bend_transition",
        {"mtl_lead_length": 12.5, "inter_trace_ground_width": 4.0, "bend_radius": 45.0},
    ),
    "mtl_bend_bend_transition-outer-lead-only": (
        "mtl_bend_bend_transition",
        {"single_trace_lead_length": 75.0, "cross_section": "cpw_6_10_6"},
    ),
    "launcher-default": ("launcher", {}),
    "launcher-cpw676-sim": ("launcher", {"cpw_xs": "cpw_6_7_6", "curve_sampling": "simulation"}),
    "launcher-small": (
        "launcher",
        {
            "pad_width": 80.0,
            "pad_length": 60.0,
            "taper_length": 40.0,
            "side_gap_height": 30.0,
            "end_gap_width": 25.0,
            "cpw_xs": "cpw_6_10_6",
        },
    ),
    # A pad width must be an even number of nanometres: GDSFactory refuses an odd port width.
    "launcher-odd-nm": (
        "launcher",
        {
            "pad_width": 150.002,
            "pad_length": 150.003,
            "taper_length": 149.999,
            "side_gap_height": 85.001,
            "end_gap_width": 84.999,
        },
    ),
    "launcher-neck-wider-than-pad": ("launcher", {"cpw_xs": "launcher_cross_section_big"}),
    "launcher-bottom-layers": (
        "launcher",
        {
            "cpw_xs": "cpw_15_5_15",
            "draw_layer": "D1_BOTTOM_M1_DRAW",
            "etch_layer": "D1_BOTTOM_M1_ETCH",
            "ground_mask_layer": "D1_BOTTOM_GROUND_MASK",
            "sim_boundary_layer": "D1_BOTTOM_SIM_BOUNDARY",
        },
    ),
}


def build(build_id: str) -> gf.Component:
    cell_name, kwargs = BUILDS[build_id]
    return getattr(cpw, cell_name)(**kwargs)


def merged_layers(component: gf.Component) -> dict[str, gf.kdb.Region]:
    """Each layer of the flattened component, merged, keyed `"layer/datatype"`."""
    flat = component.copy()
    flat.flatten()
    layers = {}
    for index in flat.kcl.layer_indexes():
        region = gf.kdb.Region(flat.begin_shapes_rec(index)).merged()
        if not region.is_empty():
            info = flat.kcl.get_info(index)
            layers[f"{info.layer}/{info.datatype}"] = region
    return layers


def shape_record(component: gf.Component) -> dict:
    """The layer hashes and ports the fixture holds for one build.

    A merged region's polygons are normalized by KLayout, so the same shape
    gives the same sorted list of polygon strings however it was drawn.
    """
    layers = {}
    for layer, region in sorted(merged_layers(component).items()):
        polygons = sorted(str(polygon) for polygon in region.each())
        layers[layer] = {
            "sha256": hashlib.sha256("\n".join(polygons).encode()).hexdigest(),
            "polygons": len(polygons),
        }
    ports = [
        {
            "name": port.name,
            "center_um": [round(float(value), 6) for value in port.dcenter],
            "width_um": round(float(port.dwidth), 6),
            "orientation_deg": round(float(port.orientation), 6),
            "layer": list(gf.get_layer_tuple(port.layer)),
        }
        for port in component.ports
    ]
    return {"layers": layers, "ports": ports}


@pytest.fixture(scope="module", autouse=True)
def active_pdk() -> None:
    activate()


@pytest.mark.parametrize("build_id", BUILDS)
def test_shape_matches_the_record(build_id: str) -> None:
    recorded = json.loads(RECORD.read_text(encoding="utf-8"))[build_id]
    assert shape_record(build(build_id)) == recorded


@pytest.mark.parametrize("build_id", BUILDS)
def test_every_polygon_is_drawn_as_meant(build_id: str) -> None:
    component = build(build_id)
    # Every port of these cells but the launcher's lumped port sits on the conductor layer.
    draw_layer = tuple(gf.get_layer_tuple(component.ports[0].layer))
    traces = 2 if BUILDS[build_id][0] in TWO_TRACE_CELLS else 1
    report = construction_report(component, conductors={draw_layer: traces})
    for layer, layer_report in report.items():
        assert layer_report.defects == (), (layer, layer_report.defects)
        assert layer_report.holes.is_empty(), layer


@pytest.mark.parametrize("build_id", BUILDS)
def test_etch_and_mask_give_the_same_metal(build_id: str) -> None:
    """R13: the fabrication stack's metal, domain − (ETCH − DRAW), is SCGSim's, plane − MASK + DRAW.

    At the T-junction's joint each extruded path's gap overlaps the other's
    conductor on ETCH; the metal still agrees because the stack removes only
    ETCH − DRAW.
    """
    component = build(build_id)
    flat = component.copy()
    flat.flatten()
    # Each build draws on one face, so one layer name ends in each suffix.
    regions = {}
    for index in flat.kcl.layer_indexes():
        name = flat.kcl.get_info(index).name or ""
        for suffix in ("M1_DRAW", "M1_ETCH", "GROUND_MASK"):
            if name.endswith(suffix) and not flat.shapes(index).is_empty():
                regions[suffix] = gf.kdb.Region(flat.begin_shapes_rec(index)).merged()
    draw, etch, mask = regions["M1_DRAW"], regions["M1_ETCH"], regions["GROUND_MASK"]
    plane = gf.kdb.Region(component.dbbox().to_itype(component.kcl.dbu))
    metal_from_etch = plane - (etch - draw)
    metal_from_mask = (plane - mask) + draw
    assert (metal_from_etch ^ metal_from_mask).is_empty()


@pytest.mark.parametrize(
    ("cell_name", "trace_1_left"),
    [
        # The left transition is mirrored (R9): trace 1 must still leave below
        # the coupled section, 11 µm below its centre (half of 3 + 2 × 6 + 2 × 7 µm
        # at the defaults) and, through the bend, a further 100 µm down.
        ("mtl_bend_coupling_section", ((-350.0, -111.0), 270.0)),
        ("mtl_straight_bend_coupling_section", ((-350.0, -11.0), 180.0)),
    ],
)
def test_mirrored_transition_keeps_trace_1_below(cell_name, trace_1_left) -> None:
    component = getattr(cpw, cell_name)()
    port = component.ports["o1"]
    assert tuple(port.dcenter) == pytest.approx(trace_1_left[0])
    assert port.orientation == pytest.approx(trace_1_left[1])
    assert component.ports["o2"].dcenter[1] == pytest.approx(111.0)


NOT_POSITIVE = (0.0, -1.0, math.nan, math.inf)


@pytest.mark.parametrize(
    ("cell_name", "parameter"),
    [
        ("cpw_t_junction", "trunk_length"),
        ("cpw_t_junction", "branch_length"),
        ("n_trace_mtl_section", "length"),
        ("mtl_bend_coupling_section", "coupled_length"),
        ("mtl_bend_coupling_section", "inter_trace_ground_width"),
        ("mtl_bend_coupling_section", "bend_radius"),
        ("mtl_straight_bend_coupling_section", "coupled_length"),
        ("mtl_straight_bend_coupling_section", "inter_trace_ground_width"),
        ("mtl_straight_bend_coupling_section", "bend_radius"),
        ("mtl_straight_bend_transition", "straight_length"),
        ("mtl_straight_bend_transition", "inter_trace_ground_width"),
        ("mtl_straight_bend_transition", "bend_radius"),
        ("mtl_bend_bend_transition", "bend_radius"),
        ("mtl_bend_bend_transition", "inter_trace_ground_width"),
        ("launcher", "pad_length"),
        ("launcher", "taper_length"),
        ("launcher", "side_gap_height"),
        ("launcher", "end_gap_width"),
    ],
)
@pytest.mark.parametrize("value", NOT_POSITIVE)
def test_a_length_must_be_finite_and_positive(cell_name, parameter, value) -> None:
    with pytest.raises(ValueError, match=f"^{parameter} must be finite and positive"):
        getattr(cpw, cell_name)(**{parameter: value})


@pytest.mark.parametrize("cell_name", ["mtl_straight_bend_transition", "mtl_bend_bend_transition"])
@pytest.mark.parametrize("parameter", ["mtl_lead_length", "single_trace_lead_length"])
@pytest.mark.parametrize("value", (-1.0, math.nan, math.inf))
def test_a_lead_length_must_be_finite_and_not_negative(cell_name, parameter, value) -> None:
    with pytest.raises(ValueError, match=f"^{parameter} must be finite and greater than or equal"):
        getattr(cpw, cell_name)(**{parameter: value})


@pytest.mark.parametrize("value", (math.nan, math.inf))
def test_launcher_pad_width_must_be_finite(value) -> None:
    with pytest.raises(ValueError, match="^pad_width must be finite and positive"):
        cpw.launcher(pad_width=value)


@pytest.mark.parametrize(
    "cell_name",
    [
        "cpw_t_junction",
        "mtl_bend_coupling_section",
        "mtl_straight_bend_coupling_section",
        "mtl_straight_bend_transition",
        "mtl_bend_bend_transition",
    ],
)
def test_cross_section_must_be_an_orcapen_cpw(cell_name) -> None:
    with pytest.raises(ValueError, match="^cross_section must use OrcaPen CPW sections"):
        getattr(cpw, cell_name)(cross_section="coupled_cpw_w7_s6_d3")


if __name__ == "__main__":
    # Records the fixture from the checkout on the import path; see the module docstring.
    activate()
    RECORD.write_text(
        json.dumps({build_id: shape_record(build(build_id)) for build_id in BUILDS}, indent=1)
        + "\n",
        encoding="utf-8",
    )
    print(f"recorded {len(BUILDS)} builds from {Path(cpw.__file__).parent}")
