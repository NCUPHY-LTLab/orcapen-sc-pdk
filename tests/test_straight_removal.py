"""The PDK's own `straight` cell is gone; routes keep their geometry without it."""

from functools import partial

import gdsfactory as gf
import pytest
from geometry_checks import flat_layers

import orcapen_sc_pdk.cells as pdk_cells
from orcapen_sc_pdk.pdk import PDK
from orcapen_sc_pdk.tech import route_astar, route_bundle_cpw

CPW = "cpw_6_7_6"
ETCH_OBSTACLE = "D0_TOP_M1_ETCH"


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


def _astar(straight, obstacle_size: tuple[float, float]) -> gf.Component:
    """Route one CPW link around an etch obstacle that sits between its stubs."""
    PDK.activate()
    c = gf.Component()
    start = c << gf.components.straight(length=50, cross_section=CPW)
    end = c << gf.components.straight(length=50, cross_section=CPW)
    end.drotate(180)
    end.dmove((400, 180))
    obstacle = c << gf.components.rectangle(size=obstacle_size, layer=ETCH_OBSTACLE)
    obstacle.dmove((200, 20))
    route_astar(c, ports1=[start.ports["o2"]], ports2=[end.ports["o2"]], straight=straight)
    return c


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
    assert set(drawn_before) == set(drawn_after)
    areas = {}
    for layer in drawn_before:
        region_before, region_after = gf.kdb.Region(), gf.kdb.Region()
        for polygon in drawn_before[layer]:
            region_before.insert(polygon)
        for polygon in drawn_after[layer]:
            region_after.insert(polygon)
        areas[layer] = (region_before ^ region_after).area() * before.kcl.dbu**2
    return areas


@pytest.mark.parametrize("obstacle_size", [(40.0, 150.0), (60.0, 90.0)])
def test_route_astar_geometry_is_unchanged(obstacle_size: tuple[float, float]) -> None:
    before = _astar(removed_pdk_straight, obstacle_size)
    after = _astar(route_astar.keywords["straight"], obstacle_size)

    assert set(_xor_area_by_layer(before, after).values()) == {0.0}


def test_route_astar_default_straight_is_gdsfactory_with_cpw() -> None:
    straight = route_astar.keywords["straight"]

    assert isinstance(straight, partial)
    assert straight.func is gf.components.straight
    assert straight.keywords == {"cross_section": CPW}


def test_route_bundle_cpw_geometry_is_unchanged() -> None:
    before = _bundle_cpw(removed_pdk_straight)
    after = _bundle_cpw(gf.components.straight)

    assert set(_xor_area_by_layer(before, after).values()) == {0.0}
