"""Leaf cells of Issue #100 group A: shape, ports and semantics held, inputs checked.

`SHAPES` holds one fingerprint per case: a SHA-256 of the cell's merged polygons
per layer (in DBU), its ports and its `component_semantics`. The fingerprints
were produced by building the same cases from a checkout of `origin/develop`
before the refactor (merged polygons equal there means XOR 0 per layer), so a
passing test says the refactor drew the same shape. Regenerate them only for an
intended shape change: `uv run python tests/test_leaf_cells.py`.
"""

import hashlib
import json
import math
from pathlib import Path

import gdsfactory as gf
import pytest
from geometry_checks import construction_report

from orcapen_sc_pdk.cells.layout.airbridge import airbridge
from orcapen_sc_pdk.cells.layout.dicing import dicing_edge
from orcapen_sc_pdk.cells.layout.indium import indium_bump, indium_ground
from orcapen_sc_pdk.cells.layout.junction import manhattan_style_junction
from orcapen_sc_pdk.cells.layout.martinis import martinis2022_differential_ribbon_capacitor
from orcapen_sc_pdk.cells.layout.taper import taper
from orcapen_sc_pdk.pdk import activate
from orcapen_sc_pdk.tech import LAYER

activate()

SHAPES_FILE = Path(__file__).parent / "fixtures" / "leaf_cell_shapes.json"
FAR_KEEPOUT = gf.kdb.Region(gf.kdb.Box(10**9, 10**9, 10**9 + 10, 10**9 + 10))
FULL_KEEPOUT = gf.kdb.Region(gf.kdb.Box(-100000, -100000, 100000, 100000))

CASES = {
    "airbridge_default": (airbridge, {}),
    "airbridge_small": (airbridge, dict(bridge_span=60.0, bridge_width=8.0, via_size=10.0)),
    "airbridge_d1": (
        airbridge,
        dict(
            airbridge_draw_layer=LAYER.D1_BOTTOM_AB_DRAW,
            airbridge_via_layer=LAYER.D1_BOTTOM_AB_VIA,
        ),
    ),
    "airbridge_custom_layers": (
        airbridge,
        dict(airbridge_draw_layer=LAYER.D0_TOP_AB_DRAW, airbridge_via_layer=LAYER.D1_BOTTOM_AB_VIA),
    ),
    "dicing_default": (dicing_edge, {}),
    "dicing_small": (dicing_edge, dict(size=(2000.0, 1500.0), width=20.0)),
    "taper_default": (taper, {}),
    "taper_wide": (taper, dict(width1=20.0, width2=5.0, gap1=8.0, gap2=4.0, length=50.0)),
    "taper_equal": (taper, dict(width1=10.0, width2=10.0, gap1=6.0, gap2=6.0, length=30.0)),
    "martinis_default": (martinis2022_differential_ribbon_capacitor, {}),
    "martinis_small": (
        martinis2022_differential_ribbon_capacitor,
        dict(a_um=10.0, b_um=30.0, ell_r_um=200.0),
    ),
    "junction_default": (manhattan_style_junction, {}),
    "junction_right_bottom": (manhattan_style_junction, dict(open_side="right-bottom")),
    "junction_right_top": (
        manhattan_style_junction,
        dict(open_side="right-top", width=0.2, length=8.0, cross_center=(5.0, 3.0)),
    ),
    "junction_left_top": (
        manhattan_style_junction,
        dict(open_side="left-top", sim_anchor_start=(-6.0, 1.0), sim_anchor_end=(2.0, -7.0)),
    ),
    "junction_sim_only": (manhattan_style_junction, dict(with_fabrication_geometry=False)),
    "indium_bump_default": (indium_bump, {}),
    "indium_bump_no_under": (
        indium_bump,
        dict(indium_bump_size=12.0, under_bump_size=20.0, include_under_bump=False),
    ),
    "indium_ground_small": (indium_ground, dict(width=600.0, height=500.0)),
    "indium_ground_gap": (
        indium_ground,
        dict(width=800.0, height=700.0, bump_gap=33.3, margin=50.0, include_under_bump=False),
    ),
    "indium_ground_keepout": (
        indium_ground,
        dict(width=600.0, height=500.0, keepout_region=FULL_KEEPOUT),
    ),
    "indium_ground_default": (indium_ground, {}),
}


def fingerprint(component: gf.Component) -> str:
    """SHA-256 of the merged polygons per layer, the ports and the semantics."""
    flat = component.copy()
    flat.flatten()
    layers = {}
    for info in flat.kcl.layer_infos():
        region = flat.get_region((info.layer, info.datatype), merge=True)
        if not region.is_empty():
            layers[f"{info.layer}/{info.datatype}"] = sorted(
                [(point.x, point.y) for point in polygon.each_point_hull()]
                for polygon in region.each()
            )
    ports = sorted(
        (port.name, port.center, round(port.orientation, 6), port.width, str(port.layer))
        for port in component.ports
    )
    semantics = component.info.get("component_semantics")
    payload = json.dumps([layers, ports, semantics], sort_keys=True, default=str)
    return hashlib.sha256(payload.encode()).hexdigest()


@pytest.mark.parametrize("case", CASES)
def test_leaf_cell_shape_is_the_one_before_the_refactor(case: str) -> None:
    cell, settings = CASES[case]
    shapes = json.loads(SHAPES_FILE.read_text())
    assert fingerprint(cell(**settings)) == shapes[case]


@pytest.mark.parametrize(
    "settings", [{}, dict(width=800.0, height=700.0, bump_gap=33.3, margin=50.0)]
)
def test_indium_ground_array_and_placement_paths_draw_the_same_sites(settings: dict) -> None:
    """No keepout builds one array; a keepout that touches nothing builds the placement loop."""
    array = indium_ground(**settings)
    placed = indium_ground(keepout_region=FAR_KEEPOUT, **settings)
    assert fingerprint(array) == fingerprint(placed)


def test_airbridge_declares_deck_and_piers_on_stack_levels() -> None:
    regions = airbridge().info["component_semantics"]["conductor_regions"]
    assert [(r["semantic_id"], r["level"]) for r in regions] == [
        ("DECK", "D0_TOP_AIRBRIDGE"),
        ("PIER_MINUS", "D0_TOP_AIRBRIDGE_VIA"),
        ("PIER_PLUS", "D0_TOP_AIRBRIDGE_VIA"),
    ]
    mixed = airbridge(airbridge_via_layer=LAYER.D1_BOTTOM_AB_VIA)
    assert "component_semantics" not in mixed.info


def test_taper_etch_is_the_clearance_minus_the_conductor() -> None:
    component = taper()
    draw = component.get_region(LAYER.D0_TOP_M1_DRAW, merge=True)
    mask = component.get_region(LAYER.D0_TOP_GROUND_MASK, merge=True)
    etch = component.get_region(LAYER.D0_TOP_M1_ETCH, merge=True)
    assert ((mask - draw) ^ etch).is_empty()
    assert [port.name for port in component.ports] == ["o_taper_in", "o_taper_out"]


@pytest.mark.parametrize(
    "cell, settings, holes",
    [
        (airbridge, {}, 0),
        (dicing_edge, {}, 1),  # the ring's opening
        (taper, {}, 0),
        (martinis2022_differential_ribbon_capacitor, {}, 0),
        (manhattan_style_junction, {}, 0),
        (indium_bump, {}, 0),
        (indium_ground, dict(width=600.0, height=500.0), 0),
    ],
    ids=lambda value: getattr(value, "__name__", ""),
)
def test_default_builds_pass_the_construction_checks(cell, settings, holes: int) -> None:
    for layer, report in construction_report(cell(**settings)).items():
        assert not report.defects, (layer, report.defects)
        assert report.holes.count() == holes, layer


BAD_VALUES = (0.0, -1.0, math.nan, math.inf)
BAD_INPUTS = (
    [(airbridge, name) for name in ("bridge_span", "bridge_width", "via_size")]
    + [(taper, name) for name in ("width1", "width2", "gap1", "gap2", "length")]
    + [(martinis2022_differential_ribbon_capacitor, name) for name in ("a_um", "b_um", "ell_r_um")]
    + [(manhattan_style_junction, name) for name in ("width", "length")]
    + [(indium_bump, name) for name in ("indium_bump_size", "under_bump_size")]
    + [
        (indium_ground, name)
        for name in ("width", "height", "bump_gap", "indium_bump_size", "under_bump_size")
    ]
)


@pytest.mark.parametrize("value", BAD_VALUES)
@pytest.mark.parametrize(
    "cell, name", BAD_INPUTS, ids=lambda value: getattr(value, "__name__", value)
)
def test_a_length_that_is_not_finite_and_positive_is_refused(cell, name: str, value: float) -> None:
    with pytest.raises(ValueError, match=name):
        cell(**{name: value})


@pytest.mark.parametrize("value", BAD_VALUES)
@pytest.mark.parametrize("name", ["size_x", "size_y", "width"])
def test_dicing_edge_refuses_a_size_or_width_that_is_not_finite_and_positive(
    name: str, value: float
) -> None:
    settings = {
        "size_x": dict(size=(value, 10.0)),
        "size_y": dict(size=(10.0, value)),
        "width": dict(width=value),
    }[name]
    with pytest.raises(ValueError):
        dicing_edge(**settings)


def test_the_remaining_rules_each_have_an_error() -> None:
    with pytest.raises(ValueError, match="via_size must be no larger"):
        airbridge(bridge_span=10.0, via_size=14.0)
    with pytest.raises(ValueError, match="b_um must be greater"):
        martinis2022_differential_ribbon_capacitor(a_um=60.0, b_um=60.0)
    with pytest.raises(ValueError, match="anchors must not coincide"):
        manhattan_style_junction(sim_anchor_start=(1.0, 1.0), sim_anchor_end=(1.0, 1.0))
    with pytest.raises(ValueError, match="margin must be finite"):
        indium_ground(margin=math.nan)
    with pytest.raises(ValueError, match="room for at least one"):
        indium_ground(width=100.0, height=100.0)


if __name__ == "__main__":
    SHAPES_FILE.write_text(
        json.dumps({name: fingerprint(cell(**kw)) for name, (cell, kw) in CASES.items()}, indent=1)
        + "\n"
    )
