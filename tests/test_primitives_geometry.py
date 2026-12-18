"""The primitives draw the geometry they drew before the Issue #100 refactor.

`fixtures/primitives_geometry.json` holds, for each case below, the merged polygons
of every layer and the ports, built from origin/develop before the refactor
(commit 2c334db) with the same `snapshot` function and parameters. A case passes
when the XOR of each layer with the stored polygons is empty.
"""

import json
from pathlib import Path

import gdsfactory as gf
import pytest

import orcapen_sc_pdk.cells.layout.primitives as p
from orcapen_sc_pdk.pdk import activate
from orcapen_sc_pdk.tech import LAYER

activate()
FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "primitives_geometry.json").read_text())
MASK = LAYER.D0_TOP_GROUND_MASK
CASES = {
    "bend_circular_default": (p.bend_circular, {}),
    "bend_circular_180_simulation": (
        p.bend_circular,
        dict(radius=50.0, angle=180.0, curve_sampling="simulation"),
    ),
    "bend_euler_default": (p.bend_euler, {}),
    "bend_euler_45_simulation": (
        p.bend_euler,
        dict(radius=80.0, angle=45.0, p=0.3, curve_sampling="simulation"),
    ),
    "cpw_handoff_default": (p.cpw_handoff, {}),
    "cpw_handoff_no_taper": (
        p.cpw_handoff,
        dict(taper_length=0.0, route_width=10.0, route_gap=6.0),
    ),
    "cpw_handoff_all_taper": (
        p.cpw_handoff,
        dict(length=80.0, taper_length=80.0, route_width=4.0, route_gap=3.0),
    ),
    "cpw_handoff_simulation": (p.cpw_handoff, dict(curve_sampling="simulation")),
    "rounded_end_default": (p.rounded_end_metal_segment, {}),
    "rounded_end_simulation": (p.rounded_end_metal_segment, dict(curve_sampling="simulation")),
    "rounded_end_wide": (
        p.rounded_end_metal_segment,
        dict(length=80.0, width=20.0, ground_mask_margin=12.0),
    ),
    "rounded_end_half_disk": (p.rounded_end_metal_segment, dict(length=5.0, width=10.0)),
    "rounded_end_points": (
        p.rounded_end_metal_segment,
        dict(n_cap_points=5, ground_mask_margin=0.0),
    ),
    "rounded_rectangle_default": (p.rounded_rectangle, {}),
    "rounded_rectangle_mask": (p.rounded_rectangle, dict(ground_mask_layer=MASK)),
    "rounded_rectangle_mask_simulation": (
        p.rounded_rectangle,
        dict(ground_mask_layer=MASK, corner_radius=12.0, curve_sampling="simulation"),
    ),
    "rounded_rectangle_square": (
        p.rounded_rectangle,
        dict(corner_radius=0.0, ground_mask_layer=MASK),
    ),
    "rounded_rectangle_points": (
        p.rounded_rectangle,
        dict(n_corner_points=6, ground_mask_layer=MASK),
    ),
    "wire_corner_default": (p.wire_corner, {}),
}


def snapshot(c):
    layers = {}
    for li in c.kcl.layer_infos():
        r = gf.kdb.Region(c.begin_shapes_rec(c.kcl.layer(li))).merged()
        if not r.is_empty():
            layers[f"{li.layer}/{li.datatype}"] = sorted(poly.to_s() for poly in r.each())
    ports = sorted(
        (pt.name, pt.dcenter[0], pt.dcenter[1], pt.orientation, pt.dwidth) for pt in c.ports
    )
    return {"layers": layers, "ports": [list(x) for x in ports]}


def region_of(polygons: list[str]) -> gf.kdb.Region:
    region = gf.kdb.Region()
    for text in polygons:
        region.insert(gf.kdb.Polygon.from_s(text))
    return region


@pytest.mark.parametrize("name", sorted(CASES))
def test_geometry_and_ports_match_the_stored_build(name: str) -> None:
    function, parameters = CASES[name]
    built = snapshot(function(**parameters))
    stored = FIXTURE[name]

    assert built["layers"].keys() == stored["layers"].keys()
    for layer, polygons in stored["layers"].items():
        assert (region_of(built["layers"][layer]) ^ region_of(polygons)).is_empty(), layer
    # Port names exactly; centre, orientation and width to 1e-9 (a float of 45 degrees
    # differs by 1e-14 between platforms).
    assert [port[0] for port in built["ports"]] == [port[0] for port in stored["ports"]]
    assert [number for port in built["ports"] for number in port[1:]] == pytest.approx(
        [number for port in stored["ports"] for number in port[1:]], abs=1e-9
    )


def test_cpw_handoff_ports_face_outward_at_each_end() -> None:
    c = p.cpw_handoff(length=200.0, taper_length=50.0)

    assert [port.name for port in c.ports] == ["o1", "o2"]
    assert c.ports["o1"].dcenter == pytest.approx((0.0, 0.0))
    assert c.ports["o1"].orientation == 180
    assert c.ports["o2"].dcenter == pytest.approx((200.0, 0.0))
    assert c.ports["o2"].orientation == 0
    assert (c.ports["o1"].dwidth, c.ports["o2"].dwidth) == (10.0, 7.0)


@pytest.mark.parametrize(
    "parameters",
    [
        {"length": 0.0},
        {"length": float("nan")},
        {"taper_length": 300.0},
        {"route_width": 0.0},
        {"route_gap": -1.0},
        {"taper_length": 0.0, "route_width": 8.0},
    ],
)
def test_cpw_handoff_refuses_inputs_that_do_not_describe_a_handoff(parameters: dict) -> None:
    with pytest.raises(ValueError):
        p.cpw_handoff(**parameters)


@pytest.mark.parametrize("sampling", ["fabrication", "simulation"])
def test_rounded_end_etch_is_the_mask_ring_around_the_strip(sampling: str) -> None:
    c = p.rounded_end_metal_segment(curve_sampling=sampling)
    draw = c.get_region(LAYER.D0_TOP_M1_DRAW)
    mask = c.get_region(MASK)
    etch = c.get_region(LAYER.D0_TOP_M1_ETCH)

    assert (etch ^ (mask - draw)).is_empty()
    # One ring, as wide as the 6 um margin everywhere: shrinking it by almost half
    # the margin leaves a ring, and one polygon, with no sliver broken off.
    assert etch.merged().count() == 1
    assert etch.sized(-2900).merged().count() == 1


@pytest.mark.parametrize(
    "parameters",
    [
        {"width": 0.0},
        {"length": 4.0},
        {"ground_mask_margin": -1.0},
        {"n_cap_points": 1},
    ],
)
def test_rounded_end_refuses_inputs_that_do_not_fit(parameters: dict) -> None:
    with pytest.raises(ValueError):
        p.rounded_end_metal_segment(**parameters)


@pytest.mark.parametrize(
    "parameters",
    [
        {"corner_radius": 30.0},
        {"width": -1.0},
        {"n_corner_points": 1},
        {"ground_mask_layer": MASK, "ground_mask_margin": -1.0},
    ],
)
def test_rounded_rectangle_refuses_inputs_that_do_not_fit(parameters: dict) -> None:
    with pytest.raises(ValueError):
        p.rounded_rectangle(**parameters)
