"""The floating pad pair, the CPW coupling bus and the two coupons draw the shapes of Issue #123.

The pair is two square pads on `D0_TOP_M1_DRAW`, centred at x = ±(pad_side + pad_gap)/2, and a
junction sheet of (pad_gap + 2 grid steps) × junction_width on `D0_TOP_SIM_BOUNDARY` at the
origin. The single coupon places one pair as `QUBIT` in a ground opening that clears `gap_um` on
every side, on a square die. The CPW coupling bus is the PDK `cpw` line with a `cpw_t_end`
crossbar at each end, one conductor, its mask the line's plus a clearance around each crossbar.
The 2Q coupon places the bus as `BUS` on the origin and two pairs, `Q1` and `Q2`, moved to face
its crossbars, each pair in its own opening; the die follows the bus length. Each build is
checked with `construction_report` (R18) at both curve samplings; the refusals are R15's.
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
ETCH = tuple(LAYER.D0_TOP_M1_ETCH)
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
CPW_WIDTH, CPW_MASK_WIDTH = 10.0, 22.0  # the PDK `cpw` centre conductor and its mask
BUS_DEFAULTS = {
    "length_um": 46.0,
    "crossbar_length_um": 200.0,
    "crossbar_width_um": 10.0,
    "clearance_um": 20.0,
}
BUS_BUILDS = {
    "defaults": {},
    "long": {"length_um": 4000.0},
    "smallest": {
        "length_um": 0.002,
        "crossbar_length_um": CPW_WIDTH,
        "crossbar_width_um": 0.002,
        "clearance_um": 0.002,
    },
}
TWO_QUBIT_DEFAULTS = {
    **PAIR_DEFAULTS,
    "gap_um": 20.0,
    "bus_length_um": 46.0,
    "crossbar_gap_um": 20.0,
    "ground_border_um": 270.0,
    "die_height_um": 1000.0,
}
TWO_QUBIT_BUILDS = {
    "defaults": {},
    "long bus": {"bus_length_um": 2000.0},
    "shortest bus": {"bus_length_um": 40.002},
    # Nearer than gap_um, the opening reaches past the crossbar's front face to the pad's gap.
    "crossbar nearer than the gap": {"crossbar_gap_um": 10.0},
    "die just taller than the openings": {"die_height_um": 242.0},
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


def assert_constructed(
    component: gf.Component, conductors: dict, intended: dict, holes: dict | None = None
) -> None:
    """No construction defect, every layer the cell draws is one the test expects, and only
    the holes given: the etch around a centre conductor has that conductor as its hole."""
    holes = holes or {}
    reports = construction_report(component, conductors=conductors, intended=intended)
    assert set(reports) == set(intended)
    for layer, report in reports.items():
        assert not report.defects, (layer, report.defects[:5])
        assert report.min_edge_dbu >= MIN_EDGE_DBU, layer
        assert (report.holes ^ holes.get(layer, gf.kdb.Region())).is_empty(), layer


@pytest.mark.parametrize("sampling", SAMPLINGS)
@pytest.mark.parametrize("build", PAIR_BUILDS)
def test_the_pair_is_two_pads_and_the_sheet_between_them(build: str, sampling: str) -> None:
    PDK.activate()
    settings = {**PAIR_DEFAULTS, **PAIR_BUILDS[build]}
    pair = PDK.get_component("floating_square_pad_qubit", **settings, curve_sampling=sampling)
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
    coupon = PDK.get_component(
        "floating_square_pad_qubit_coupon", **settings, curve_sampling=sampling
    )
    side, gap, die = settings["pad_side_um"], settings["gap_um"], settings["die_side_um"]
    pads, sheet = pair_shapes(settings)
    opening = centred_box(2 * side + settings["pad_gap_um"] + 2 * gap, side + 2 * gap)

    intended = {DRAW: pads, SHEET: sheet, MASK: opening, DIE: centred_box(die, die)}
    assert_constructed(coupon, {DRAW: 2}, intended)
    (qubit,) = (instance for instance in coupon.insts if instance.name == "QUBIT")
    assert qubit.dcplx_trans == gf.kdb.DCplxTrans()


def test_the_default_single_coupon_opening_is_460_by_240() -> None:
    PDK.activate()
    coupon = PDK.get_component("floating_square_pad_qubit_coupon")
    assert (coupon.get_region(MASK, merge=True) ^ centred_box(460.0, 240.0)).is_empty()


def bus_shapes(settings: dict) -> tuple[gf.kdb.Region, gf.kdb.Region]:
    """The intended centre conductor and mask of a bus centred on the origin."""
    half, side, width, clearance = (settings[name] for name in BUS_DEFAULTS)
    half /= 2
    centre = boxes(
        (-half, -CPW_WIDTH / 2, half, CPW_WIDTH / 2),
        (-half - width, -side / 2, -half, side / 2),
        (half, -side / 2, half + width, side / 2),
    )
    reach = side / 2 + clearance
    mask = boxes(
        (-half, -CPW_MASK_WIDTH / 2, half, CPW_MASK_WIDTH / 2),
        (-half - width - clearance, -reach, -half + clearance, reach),
        (half - clearance, -reach, half + width + clearance, reach),
    )
    return centre, mask


def assert_etch_is_mask_minus_metal(component: gf.Component) -> None:
    """R13: the etch is the mask minus the metal, as `add_etch_for_component` derives it."""
    draw = component.get_region(DRAW, merge=True)
    mask = component.get_region(MASK, merge=True)
    etch = component.get_region(ETCH, merge=True)
    assert (etch ^ (mask - draw)).is_empty()


@pytest.mark.parametrize("sampling", SAMPLINGS)
def test_the_t_end_is_a_crossbar_cleared_of_ground(sampling: str) -> None:
    PDK.activate()
    end = PDK.get_component("cpw_t_end", curve_sampling=sampling)

    intended = {
        DRAW: boxes((0.0, -100.0, 10.0, 100.0)),
        MASK: boxes((-20.0, -120.0, 30.0, 120.0)),
        ETCH: boxes((-20.0, -120.0, 30.0, 120.0)) - boxes((0.0, -100.0, 10.0, 100.0)),
    }
    assert_constructed(end, {DRAW: 1}, intended, {ETCH: intended[DRAW]})
    ports = {port.name: (tuple(port.dcenter), port.dwidth, port.orientation) for port in end.ports}
    assert ports == {"o1": ((0.0, 0.0), CPW_WIDTH, 180), "o2": ((10.0, 0.0), 200.0, 0)}


@pytest.mark.parametrize("sampling", SAMPLINGS)
@pytest.mark.parametrize("build", BUS_BUILDS)
def test_the_bus_is_one_floating_conductor_with_a_crossbar_at_each_end(
    build: str, sampling: str
) -> None:
    PDK.activate()
    settings = {**BUS_DEFAULTS, **BUS_BUILDS[build]}
    bus = PDK.get_component("cpw_coupling_bus", **settings, curve_sampling=sampling)
    centre, mask = bus_shapes(settings)

    intended = {DRAW: centre, MASK: mask, ETCH: mask - centre}
    assert_constructed(bus, {DRAW: 1}, intended, {ETCH: centre})
    assert_etch_is_mask_minus_metal(bus)
    front = settings["length_um"] / 2 + settings["crossbar_width_um"]
    ports = {port.name: (port.dcenter[0], port.orientation) for port in bus.ports}
    assert ports["o1"] == (pytest.approx(-front), 180)
    assert ports["o2"] == (pytest.approx(front), 0)


@pytest.mark.parametrize("sampling", SAMPLINGS)
@pytest.mark.parametrize("build", TWO_QUBIT_BUILDS)
def test_the_2q_coupon_couples_two_openings_through_the_bus(build: str, sampling: str) -> None:
    PDK.activate()
    settings = {**TWO_QUBIT_DEFAULTS, **TWO_QUBIT_BUILDS[build]}
    coupon = PDK.get_component(
        "bus_coupled_floating_qubits_coupon", **settings, curve_sampling=sampling
    )
    side, gap, length = settings["pad_side_um"], settings["gap_um"], settings["bus_length_um"]
    bus_settings = {
        "length_um": length,
        "crossbar_length_um": side,
        "crossbar_width_um": CPW_WIDTH,
        "clearance_um": gap,
    }
    centre, bus_mask = bus_shapes(bus_settings)
    front = length / 2 + CPW_WIDTH
    half_pair = side + settings["pad_gap_um"] / 2
    offset = front + settings["crossbar_gap_um"] + half_pair
    q1_pads, q1_sheet = pair_shapes(settings, -offset)
    q2_pads, q2_sheet = pair_shapes(settings, offset)
    inner = min(offset - half_pair - gap, front)
    outer = offset + half_pair + gap
    half_height = side / 2 + gap
    openings = boxes(
        (-outer, -half_height, -inner, half_height), (inner, -half_height, outer, half_height)
    )
    die_width = 2 * (outer + settings["ground_border_um"])

    intended = {
        DRAW: q1_pads + q2_pads + centre,
        SHEET: q1_sheet + q2_sheet,
        MASK: openings + bus_mask,
        DIE: centred_box(die_width, settings["die_height_um"]),
        ETCH: bus_mask - centre,
    }
    # Q1's pads, the bus and Q2's pads are five conductors; the openings are one region.
    assert_constructed(coupon, {DRAW: 5, SHEET: 2, MASK: 1}, intended, {ETCH: centre})
    # Moved, not mirrored, so both sheets point from PAD_A to PAD_B.
    placements = {instance.name: instance.dcplx_trans for instance in coupon.insts}
    assert placements["Q1"] == gf.kdb.DCplxTrans(-offset, 0.0)
    assert placements["Q2"] == gf.kdb.DCplxTrans(offset, 0.0)
    assert placements["BUS"] == gf.kdb.DCplxTrans()


@pytest.mark.parametrize("length", [46.0, 2000.0])
def test_the_2q_die_follows_the_bus_length(length: float) -> None:
    """At the defaults the openings span length + 940 µm, with 270 µm of ground at each end."""
    PDK.activate()
    coupon = PDK.get_component("bus_coupled_floating_qubits_coupon", bus_length_um=length)
    die = coupon.get_region(DIE, merge=True)
    assert (die ^ centred_box(length + 1480.0, 1000.0)).is_empty()


REFUSALS = [
    # Centred on an axis, these lengths need two equal halves on the grid.
    *(
        ("floating_square_pad_qubit", {name: value + STEP}, f"^{name} must be an even number")
        for name, value in PAIR_DEFAULTS.items()
    ),
    (
        "floating_square_pad_qubit",
        {"junction_width_um": 200.002},
        "^junction_width_um must be at most pad_side_um",
    ),
    (
        "floating_square_pad_qubit_coupon",
        {"die_side_um": 1000.001},
        "^die_side_um must be an even number",
    ),
    (
        "floating_square_pad_qubit_coupon",
        {"die_side_um": 460.0},
        "^die_side_um must exceed the longer side of the ground opening",
    ),
    (
        "cpw_t_end",
        {"crossbar_length_um": 200.001},
        "^crossbar_length_um must be an even number",
    ),
    (
        "cpw_t_end",
        {"crossbar_length_um": 9.998},
        "^crossbar_length_um must be at least the line's centre width",
    ),
    ("cpw_coupling_bus", {"length_um": 46.001}, "^length_um must be an even number"),
    (
        "bus_coupled_floating_qubits_coupon",
        {"bus_length_um": 46.001},
        "^bus_length_um must be an even number",
    ),
    (
        "bus_coupled_floating_qubits_coupon",
        {"bus_length_um": 40.0},
        "^bus_length_um must exceed twice gap_um",
    ),
    (
        "bus_coupled_floating_qubits_coupon",
        {"die_height_um": 1000.001},
        "^die_height_um must be an even number",
    ),
    (
        "bus_coupled_floating_qubits_coupon",
        {"die_height_um": 240.0},
        "^die_height_um must exceed the ground openings' height",
    ),
]


@pytest.mark.parametrize(("cell", "settings", "message"), REFUSALS)
def test_a_value_the_cell_cannot_draw_is_refused(cell: str, settings: dict, message: str) -> None:
    PDK.activate()
    with pytest.raises(ValueError, match=message):
        PDK.get_component(cell, **settings)
