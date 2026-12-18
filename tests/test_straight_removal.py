"""The PDK's own `straight` cell is gone; routes keep their geometry without it."""

import inspect
import warnings
from functools import partial

import gdsfactory as gf
import pytest
from geometry_checks import flat_layers

import orcapen_sc_pdk.cells as pdk_cells
from orcapen_sc_pdk.pdk import PDK
from orcapen_sc_pdk.tech import route_astar, route_bundle_cpw, routing_strategies

CPW = "cpw_6_7_6"
ETCH_OBSTACLE = "D0_TOP_M1_ETCH"
ERROR_PATH = gf.CONF.layer_error_path


@gf.cell
def removed_pdk_straight(
    length: float = 10.0,
    npoints: int = 2,
    cross_section: gf.typings.CrossSectionSpec = CPW,
    width: float | None = None,
) -> gf.Component:
    """The geometry of the removed PDK cell: GDSFactory's straight, CPW by default."""
    return gf.components.straight(
        length=length, npoints=npoints, cross_section=cross_section, width=width
    ).copy()


def test_pdk_no_longer_defines_straight() -> None:
    assert "straight" not in PDK.cells
    assert not hasattr(pdk_cells, "straight")
    assert "straight" not in pdk_cells.__all__


def _bundle_cpw(straight) -> gf.Component:
    PDK.activate()
    c = gf.Component()
    start = c << gf.components.straight(length=50, cross_section=CPW)
    end = c << gf.components.straight(length=50, cross_section=CPW)
    end.drotate(180)
    end.dmove((900, 300))
    route_bundle_cpw(
        component=c,
        ports1=[start.ports["o2"]],
        ports2=[end.ports["o2"]],
        waypoints=((400, 0), (400, 300)),
        cross_section=CPW,
        radius=100,
        bend="bend_circular",
        straight=straight,
        auto_taper=False,
        raise_on_error=True,
        on_collision="error",
    )
    return c


def _xor_area_by_layer(before: gf.Component, after: gf.Component) -> dict[tuple, float]:
    """Area (um^2) that only one of the two components draws, per layer."""
    drawn_before, drawn_after = flat_layers(before), flat_layers(after)
    assert drawn_before, "the before-route drew nothing"
    areas = {}
    for layer in drawn_before.keys() | drawn_after.keys():
        region_before, region_after = gf.kdb.Region(), gf.kdb.Region()
        for polygon in drawn_before.get(layer, []):
            region_before.insert(polygon)
        for polygon in drawn_after.get(layer, []):
            region_after.insert(polygon)
        areas[layer] = (region_before ^ region_after).area() * before.kcl.dbu**2
    return areas


# route_astar hands doroutes only a length, so the straights of its routes are
# exactly this factory called with a length. doroutes itself needs a GDSFactory+
# API key that CI does not have, so the proof compares the straights directly.
ROUTE_ASTAR_LENGTHS = [0.5, 1.0, 201.0, 333.333, 1500.0]


def _single(component: gf.Component) -> gf.Component:
    holder = gf.Component()
    holder << component
    return holder


@pytest.mark.parametrize("length", ROUTE_ASTAR_LENGTHS)
def test_route_astar_straight_geometry_is_unchanged(length: float) -> None:
    PDK.activate()
    before = _single(removed_pdk_straight(length=length))
    after = _single(route_astar.keywords["straight"](length=length))

    assert set(_xor_area_by_layer(before, after).values()) == {0.0}


@pytest.mark.parametrize("length", ROUTE_ASTAR_LENGTHS)
def test_straight_xor_detects_a_missing_cpw_cross_section(length: float) -> None:
    PDK.activate()
    before = _single(removed_pdk_straight(length=length))
    without_cpw = _single(gf.components.straight(length=length))

    assert any(_xor_area_by_layer(before, without_cpw).values())


def test_route_astar_default_straight_is_gdsfactory_with_cpw() -> None:
    straight = route_astar.keywords["straight"]

    assert isinstance(straight, partial)
    assert straight.func is gf.components.straight
    assert straight.keywords == {"cross_section": CPW}


def test_route_bundle_cpw_geometry_is_unchanged() -> None:
    before = _bundle_cpw(removed_pdk_straight)
    after = _bundle_cpw(gf.components.straight)

    assert set(_xor_area_by_layer(before, after).values()) == {0.0}


def _route_facing_ports(strategy, **kwargs) -> gf.Component:
    """Route two default-CPW ports that face each other 600 um apart, 300 um offset."""
    PDK.activate()
    c = gf.Component()
    start = c << gf.components.straight(length=50, cross_section="coplanar_waveguide")
    end = c << gf.components.straight(length=50, cross_section="coplanar_waveguide")
    end.drotate(180)
    end.dmove((600, 300))
    if "port1" in inspect.signature(strategy).parameters:
        strategy(c, start.ports["o2"], end.ports["o2"], **kwargs)
    else:
        strategy(c, [start.ports["o2"]], [end.ports["o2"]], **kwargs)
    return c


# These strategies already failed the same way at v2.0.0, before the straight
# was removed; #166 leaves them as they are.
FAILED_AT_V2_0_0 = {
    "route_single_sbend": "the PDK has no 'bend_s' cell",
    "route_bundle_sbend": "the PDK has no 'bend_s' cell",
    "route_bundle_sbend_cpw": "the PDK has no 'bend_s' cell",
    "route_bundle_all_angle": "the PDK has no 'straight_all_angle' cell",
    "route_bundle_all_angle_cpw": "the PDK has no 'straight_all_angle' cell",
}
NEEDS_DOROUTES = {"route_astar", "route_astar_cpw"}


def _strategy_case(name: str):
    if name in NEEDS_DOROUTES:
        reason = "doroutes needs a GDSFactory+ API key and an external service"
        return pytest.param(name, marks=pytest.mark.skip(reason=reason))
    if name in FAILED_AT_V2_0_0:
        reason = f"already failed at v2.0.0: {FAILED_AT_V2_0_0[name]}"
        return pytest.param(
            name, marks=pytest.mark.xfail(raises=ValueError, strict=True, reason=reason)
        )
    return pytest.param(name)


@pytest.mark.parametrize("name", [_strategy_case(name) for name in routing_strategies])
def test_routing_strategy_routes_with_its_defaults(name: str) -> None:
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        routed = _route_facing_ports(routing_strategies[name])

    assert not [w for w in caught if "Routing failed" in str(w.message)]
    assert ERROR_PATH not in flat_layers(routed)
    assert len(routed.insts) > 2, "the strategy placed nothing between the ports"


@pytest.mark.parametrize("name", ["route_single", "route_bundle"])
def test_default_route_geometry_is_unchanged(name: str) -> None:
    strategy = routing_strategies[name]
    before = _route_facing_ports(strategy, straight=removed_pdk_straight)
    after = _route_facing_ports(strategy)

    assert ERROR_PATH not in flat_layers(before)
    assert set(_xor_area_by_layer(before, after).values()) == {0.0}
