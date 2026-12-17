"""The simulation cells that name conductors through `conductor_region` declare what they did.

Issue #100 group G replaced the inline schema-2 entries of these cells with the
shared helper. `fixtures/simulation_component_semantics.json` holds each
cell's `component_semantics`, as its `repr` text, for a build
made at `origin/develop` before that change (the tuple-versus-list form of
every value included); the test builds the same cells now and compares the
dictionaries. Issue #136 then gave the CPW coupons and the flip-chip coupon a
recipe `GROUND` in place of their drawn grounds, so their entries are the
build after that change. Issue #123 added the floating square pad qubit, its two
coupons and the CPW coupling bus; their entries are their first build.
"""

import json
from collections.abc import Callable
from pathlib import Path

import gdsfactory as gf
import pytest

from orcapen_sc_pdk.cells.layout import cpw_bus, floating_square_pad_qubit
from orcapen_sc_pdk.cells.simulation.scgsim import (
    cpw_coupons,
    floating_qubit_coupon,
    grounded_pad_qubit_coupon,
    spline_strip,
    test_components,
)
from orcapen_sc_pdk.cells.simulation.small_airbridge_chip import small_airbridge_chip
from orcapen_sc_pdk.pdk import activate
from orcapen_sc_pdk.tech import LAYER

FIXTURE = Path(__file__).parent / "fixtures" / "simulation_component_semantics.json"
SIMULATION = {"curve_sampling": "simulation"}
CASES: dict[str, tuple[Callable[..., gf.Component], dict]] = {
    "small_airbridge_chip/default": (small_airbridge_chip, {}),
    "small_airbridge_chip/two_bridges": (
        small_airbridge_chip,
        {"airbridge_count": 2, "chip_width": 2400.0},
    ),
    # Another layer than D0_TOP_M1: the cell declares no semantics at all.
    "small_airbridge_chip/other_layers": (
        small_airbridge_chip,
        {
            "draw_layer": LAYER.D1_BOTTOM_M1_DRAW,
            "etch_layer": LAYER.D1_BOTTOM_M1_ETCH,
            "ground_mask_layer": LAYER.D1_BOTTOM_GROUND_MASK,
        },
    ),
    "finite_ground_cpw_coupon/default": (cpw_coupons.finite_ground_cpw_coupon, {}),
    "finite_ground_cpw_coupon/wide": (
        cpw_coupons.finite_ground_cpw_coupon,
        {"signal_width_um": 12.0, "gap_um": 8.0, "ground_width_um": 100.0},
    ),
    "grounded_square_pad_qubit_coupon/default": (
        grounded_pad_qubit_coupon.grounded_square_pad_qubit_coupon,
        {},
    ),
    "grounded_circular_pad_qubit_coupon/default": (
        grounded_pad_qubit_coupon.grounded_circular_pad_qubit_coupon,
        {},
    ),
    "grounded_circular_pad_qubit_coupon/simulation": (
        grounded_pad_qubit_coupon.grounded_circular_pad_qubit_coupon,
        SIMULATION,
    ),
    "straight_to_circular_strip/default": (
        grounded_pad_qubit_coupon.straight_to_circular_strip,
        {},
    ),
    "straight_to_circular_strip/simulation": (
        grounded_pad_qubit_coupon.straight_to_circular_strip,
        SIMULATION,
    ),
    "interpolation_spline_strip/default": (spline_strip.interpolation_spline_strip, {}),
    "interpolation_spline_strip/simulation": (
        spline_strip.interpolation_spline_strip,
        SIMULATION,
    ),
    "bspline_strip/default": (spline_strip.bspline_strip, {}),
    "bspline_strip/simulation": (spline_strip.bspline_strip, SIMULATION),
    "flip_chip_pad_coupon/default": (test_components.flip_chip_pad_coupon, {}),
    "cpw_airbridge_coupon/default": (test_components.cpw_airbridge_coupon, {}),
    "floating_square_pad_qubit/default": (floating_square_pad_qubit.floating_square_pad_qubit, {}),
    "floating_square_pad_qubit_coupon/default": (
        floating_qubit_coupon.floating_square_pad_qubit_coupon,
        {},
    ),
    "cpw_coupling_bus/default": (cpw_bus.cpw_coupling_bus, {}),
    "bus_coupled_floating_qubits_coupon/default": (
        floating_qubit_coupon.bus_coupled_floating_qubits_coupon,
        {},
    ),
}


def test_the_fixture_covers_exactly_the_cases() -> None:
    assert sorted(json.loads(FIXTURE.read_text(encoding="utf-8"))) == sorted(CASES)


@pytest.mark.parametrize("case", sorted(CASES))
def test_component_semantics_equal_the_origin_develop_build(case: str) -> None:
    activate()
    cell, kwargs = CASES[case]
    recorded = json.loads(FIXTURE.read_text(encoding="utf-8"))[case]

    semantics = cell(**kwargs).info.get("component_semantics")

    # `repr` keeps tuples and lists and number types apart, which `==` would not.
    assert repr(semantics) == recorded
