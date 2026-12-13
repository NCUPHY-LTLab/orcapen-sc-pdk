"""The floating pad pair and its two coupons draw the shapes of Issue #123 and refuse the rest.

The pair is two square pads on `D0_TOP_M1_DRAW`, centred at x = ±(pad_side + pad_gap)/2, and a
junction sheet of (pad_gap + 2 grid steps) × junction_width on `D0_TOP_SIM_BOUNDARY` at the
origin. The single coupon places one pair as `QUBIT` in a ground opening that clears `gap_um` on
every side, on a square die. The 2Q coupon moves two copies, `Q1` and `Q2`, to
x = ∓(pair width + coupling_gap)/2 in one opening on a rectangular die. Each build is checked
with `construction_report` (R18) at both curve samplings; the refusals are R15's.
"""

import gdsfactory as gf
import pytest
from geometry_checks import MIN_EDGE_DBU, construction_report

from orcapen_sc_pdk.pdk import PDK
from orcapen_sc_pdk.tech import LAYER

DRAW = tuple(LAYER.D0_TOP_M1_DRAW)
SHEET = tuple(LAYER.D0_TOP_SIM_BOUNDARY)
MASK = tuple(LAYER.D0_TOP_GROUND_MASK)
DIE = tuple(LAYER.D0_SUBSTRATE_AREA)
SAMPLINGS = ("fabrication", "simulation")
STEP = 0.001  # one grid step, in µm

# The pair's own sizes at their defaults and at the ends of their range.
PAIR_DEFAULTS = {"pad_side_um": 200.0, "pad_gap_um": 20.0, "junction_width_um": 2.0}
SMALLEST_PAIR = {"pad_side_um": 0.002, "pad_gap_um": 0.002, "junction_width_um": 0.002}
PAIR_BUILDS = {
    "defaults": {},
    "sheet as wide as a pad": {"junction_width_um": 200.0},
    "smallest": SMALLEST_PAIR,
}
# The smallest pair is 0.006 × 0.002 µm, so its opening with a 0.002 µm gap is 0.010 × 0.006 µm.
SINGLE_BUILDS = {
    "defaults": {},
    "die just beyond the opening": {"die_side_um": 462.0},
    "smallest": {**SMALLEST_PAIR, "gap_um": 0.002, "die_side_um": 0.012},
}
# Two smallest pairs 0.002 µm apart, in a 0.002 µm gap: a 0.018 × 0.006 µm opening.
TWO_QUBIT_BUILDS = {
    "defaults": {},
    "die just beyond the opening": {"die_size_um": (902.0, 242.0)},
    "smallest": {
        **SMALLEST_PAIR,
        "gap_um": 0.002,
        "coupling_gap_um": 0.002,
        "die_size_um": (0.020, 0.008),
    },
}


def boxes(*corners: tuple[float, float, float, float]) -> gf.kdb.Region:
    """The union of boxes given as (x0, y0, x1, y1) in µm, as a region in DBU."""
    region = gf.kdb.Region()
    for corner in corners:
        region.insert(gf.kdb.DBox(*corner).to_itype(gf.kcl.dbu))
    return region.merged()


def centred_box(width: float, height: float) -> gf.kdb.Region:
    return boxes((-width / 2, -height / 2, width / 2, height / 2))


def pair_shapes(settings: dict, x: float = 0.0) -> tuple[gf.kdb.Region, gf.kdb.Region]:
    """The intended pads and junction sheet of one pair centred at (x, 0)."""
    side, gap, width = (settings[name] for name in PAIR_DEFAULTS)
    pads = boxes(
        (x - gap / 2 - side, -side / 2, x - gap / 2, side / 2),
        (x + gap / 2, -side / 2, x + gap / 2 + side, side / 2),
    )
    sheet = boxes((x - gap / 2 - STEP, -width / 2, x + gap / 2 + STEP, width / 2))
    return pads, sheet


def assert_constructed(component: gf.Component, conductors: dict, intended: dict) -> None:
    """No construction defect, and every layer the cell draws is one the test expects."""
    reports = construction_report(component, conductors=conductors, intended=intended)
    assert set(reports) == set(intended)
    for layer, report in reports.items():
        assert not report.defects, (layer, report.defects[:5])
        assert report.min_edge_dbu >= MIN_EDGE_DBU, layer
        assert report.holes.is_empty(), layer


@pytest.mark.parametrize("sampling", SAMPLINGS)
@pytest.mark.parametrize("build", PAIR_BUILDS)
def test_the_pair_is_two_pads_and_the_sheet_between_them(build: str, sampling: str) -> None:
    PDK.activate()
    settings = {**PAIR_DEFAULTS, **PAIR_BUILDS[build]}
    pair = PDK.get_component("floating_square_pad_pair", **settings, curve_sampling=sampling)
    pads, sheet = pair_shapes(settings)

    # No ground mask and no die: the pair draws no ground.
    assert_constructed(pair, {DRAW: 2, SHEET: 1}, {DRAW: pads, SHEET: sheet})
    port = pair.ports["o_junction_lumped"]
    assert tuple(port.dcenter) == (0.0, 0.0)
    assert port.orientation == 0  # from PAD_A to PAD_B
    assert port.dwidth == pytest.approx(settings["junction_width_um"])
    assert gf.get_layer_tuple(port.layer) == SHEET


@pytest.mark.parametrize("sampling", SAMPLINGS)
@pytest.mark.parametrize("build", SINGLE_BUILDS)
def test_the_single_coupon_clears_gap_um_around_one_pair(build: str, sampling: str) -> None:
    PDK.activate()
    settings = {**PAIR_DEFAULTS, "gap_um": 20.0, "die_side_um": 1000.0, **SINGLE_BUILDS[build]}
    coupon = PDK.get_component("floating_pad_coupon", **settings, curve_sampling=sampling)
    side, gap, die = settings["pad_side_um"], settings["gap_um"], settings["die_side_um"]
    pads, sheet = pair_shapes(settings)
    opening = centred_box(2 * side + settings["pad_gap_um"] + 2 * gap, side + 2 * gap)

    intended = {DRAW: pads, SHEET: sheet, MASK: opening, DIE: centred_box(die, die)}
    assert_constructed(coupon, {DRAW: 2}, intended)
    (qubit,) = (instance for instance in coupon.insts if instance.name == "QUBIT")
    assert qubit.dcplx_trans == gf.kdb.DCplxTrans()


def test_the_default_single_coupon_opening_is_460_by_240() -> None:
    PDK.activate()
    coupon = PDK.get_component("floating_pad_coupon")
    assert (coupon.get_region(MASK, merge=True) ^ centred_box(460.0, 240.0)).is_empty()


@pytest.mark.parametrize("sampling", SAMPLINGS)
@pytest.mark.parametrize("build", TWO_QUBIT_BUILDS)
def test_the_2q_coupon_moves_two_pairs_into_one_opening(build: str, sampling: str) -> None:
    PDK.activate()
    settings = {
        **PAIR_DEFAULTS,
        "gap_um": 20.0,
        "coupling_gap_um": 20.0,
        "die_size_um": (1500.0, 1000.0),
        **TWO_QUBIT_BUILDS[build],
    }
    coupon = PDK.get_component(
        "direct_coupled_floating_pads_coupon", **settings, curve_sampling=sampling
    )
    side, gap = settings["pad_side_um"], settings["gap_um"]
    pair_width = 2 * side + settings["pad_gap_um"]
    pitch = pair_width + settings["coupling_gap_um"]
    q1_pads, q1_sheet = pair_shapes(settings, -pitch / 2)
    q2_pads, q2_sheet = pair_shapes(settings, pitch / 2)
    opening = centred_box(2 * pair_width + settings["coupling_gap_um"] + 2 * gap, side + 2 * gap)

    intended = {
        DRAW: q1_pads + q2_pads,
        SHEET: q1_sheet + q2_sheet,
        MASK: opening,
        DIE: centred_box(*settings["die_size_um"]),
    }
    assert_constructed(coupon, {DRAW: 4, SHEET: 2}, intended)
    # Moved, not mirrored, so both sheets point from PAD_A to PAD_B.
    placements = {instance.name: instance.dcplx_trans for instance in coupon.insts}
    assert placements["Q1"] == gf.kdb.DCplxTrans(-pitch / 2, 0.0)
    assert placements["Q2"] == gf.kdb.DCplxTrans(pitch / 2, 0.0)


def test_the_default_2q_coupon_opening_is_900_by_240() -> None:
    PDK.activate()
    coupon = PDK.get_component("direct_coupled_floating_pads_coupon")
    assert (coupon.get_region(MASK, merge=True) ^ centred_box(900.0, 240.0)).is_empty()


REFUSALS = [
    # Centred on an axis, these lengths need two equal halves on the grid.
    *(
        ("floating_square_pad_pair", {name: value + STEP}, f"^{name} must be an even number")
        for name, value in PAIR_DEFAULTS.items()
    ),
    (
        "floating_square_pad_pair",
        {"junction_width_um": 200.002},
        "^junction_width_um must be at most pad_side_um",
    ),
    ("floating_pad_coupon", {"die_side_um": 1000.001}, "^die_side_um must be an even number"),
    (
        "floating_pad_coupon",
        {"die_side_um": 460.0},
        "^die_side_um must exceed the longer side of the ground opening",
    ),
    (
        "direct_coupled_floating_pads_coupon",
        {"coupling_gap_um": 20.001},
        "^coupling_gap_um must be an even number",
    ),
    (
        "direct_coupled_floating_pads_coupon",
        {"die_size_um": (1500.001, 1000.0)},
        r"^die_size_um\[0\] must be an even number",
    ),
    (
        "direct_coupled_floating_pads_coupon",
        {"die_size_um": (900.0, 1000.0)},
        "^die_size_um must exceed the ground opening",
    ),
    (
        "direct_coupled_floating_pads_coupon",
        {"die_size_um": (1500.0, 240.0)},
        "^die_size_um must exceed the ground opening",
    ),
]


@pytest.mark.parametrize(("cell", "settings", "message"), REFUSALS)
def test_a_value_the_cell_cannot_draw_is_refused(cell: str, settings: dict, message: str) -> None:
    PDK.activate()
    with pytest.raises(ValueError, match=message):
        PDK.get_component(cell, **settings)
