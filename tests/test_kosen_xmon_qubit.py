"""Construction checks, recorded shapes and input checks of `kosen2024_flip_chip_xmon_qubit`.

Every build in `CONSTRUCTION_BUILDS`, at both curve samplings, passes the
construction checks (R18) and keeps the shape recorded in
`fixtures/kosen_xmon_qubit_shapes.json`. The hashes are `layer_hashes` below.
For every build but "odd-step lengths" they equal the hashes of the cell of
`origin/develop` at 5ffabba, recorded before the Issue #100 refactor, so those
builds keep the pre-refactor shape on every layer. "odd-step lengths" is
recorded from the refactored cell: the refactor removed its 1 nm steps, which
`gf.components.rectangle` drew at the odd-step electrode lengths.
"""

import hashlib
import inspect
import json
from pathlib import Path

import gdsfactory as gf
import pytest
from geometry_checks import MIN_EDGE_DBU, construction_report

from orcapen_sc_pdk.pdk import PDK
from orcapen_sc_pdk.tech import LAYER

CELL = "kosen2024_flip_chip_xmon_qubit"
DRAW = tuple(LAYER.D1_BOTTOM_M1_DRAW)
ETCH = tuple(LAYER.D1_BOTTOM_M1_ETCH)
INDIUM = tuple(LAYER.D0_D1_INDIUM_BUMP)
SHAPES = json.loads((Path(__file__).parent / "fixtures/kosen_xmon_qubit_shapes.json").read_text())
DEFAULTS = {
    name: parameter.default
    for name, parameter in inspect.signature(PDK.cells[CELL]).parameters.items()
}

# The defaults and the corners of the supported range: the bump ring absent,
# small and dense; the electrodes inside the cross's clearance and beyond it;
# the clearance just wider than the junction's 4 µm contact span; the deepest
# electrode legs that leave the junction room; a small cross; every electrode
# length at 2 nm; thin and wide arms; another junction; and odd numbers of
# grid steps where the construction allows them.
CONSTRUCTION_BUILDS = {
    "defaults": {},
    "no bump ring": {"bump_ring_count_per_side": 0},
    "bump_ring_count_per_side=2": {"bump_ring_count_per_side": 2},
    "bump_ring_count_per_side=6": {"bump_ring_count_per_side": 6},
    "include_under_bump=False": {"include_under_bump": False},
    "electrodes inside the qubit gap": {"coupling_electrode_to_qubit_distance": 10.0},
    "ground inside the electrodes": {"coupling_electrode_to_qubit_distance": 40.0},
    "qubit_gap=5": {"qubit_gap": 5.0},
    "deep insertion": {"coupling_electrode_insertion_length": 86.0},
    "small pad": {
        "qubit_pad_length": 200.0,
        "qubit_pad_width": 20.0,
        "coupling_electrode_insertion_length": 10.0,
    },
    "smallest electrode lengths": {
        "coupling_electrode_to_qubit_distance": 0.002,
        "coupling_electrode_gap": 0.002,
        "coupling_electrode_insertion_length": 0.002,
        "coupling_electrode_width": 0.002,
        "coupling_electrode_port_length": 0.002,
    },
    "junction_arm_width=1": {"junction_arm_width": 1.0},
    "junction_arm_width=5": {"junction_arm_width": 5.0},
    "junction 0.2 x 6": {"junction_width": 0.2, "junction_length": 6.0},
    "odd-step lengths": {
        "qubit_gap": 20.001,
        "coupling_electrode_to_qubit_distance": 30.001,
        "coupling_electrode_gap": 10.001,
        "coupling_electrode_insertion_length": 60.001,
        "coupling_electrode_port_length": 80.001,
        "junction_arm_width": 2.001,
    },
}
SAMPLINGS = ("fabrication", "simulation")


def layer_hashes(component: gf.Component) -> dict[str, str]:
    """SHA-256 of each layer's merged polygons, in DBU, keyed "layer/datatype"."""
    flat = component.copy()
    flat.flatten()
    hashes = {}
    for index in flat.kcl.layer_indexes():
        merged = flat.get_region(index, merge=True)
        if merged.is_empty():
            continue
        info = flat.kcl.get_info(index)
        polygons = "\n".join(sorted(str(polygon) for polygon in merged.each()))
        hashes[f"{info.layer}/{info.datatype}"] = hashlib.sha256(polygons.encode()).hexdigest()
    return hashes


@pytest.mark.parametrize("sampling", SAMPLINGS)
@pytest.mark.parametrize("build", list(CONSTRUCTION_BUILDS))
def test_every_polygon_is_drawn_as_meant(build: str, sampling: str) -> None:
    """Construction checks (R18) on every flattened polygon and every merged layer.

    The Q-chip metal holds six conductors: the cross with its pad arm, the four
    electrodes and the ground arm. The intended holes are in the etch: the
    cross, and each electrode whose lead ends inside the cross's clearance.
    """
    PDK.activate()
    settings = CONSTRUCTION_BUILDS[build]
    component = PDK.get_component(CELL, curve_sampling=sampling, **settings)
    bumps = 4 * settings.get("bump_ring_count_per_side", 4)
    conductors = {DRAW: 6, INDIUM: bumps} if bumps else {DRAW: 6}
    values = {**DEFAULTS, **settings}
    clearance_top = values["qubit_pad_length"] / 2 + values["qubit_gap"]
    etch_holes = 1 + (4 if component.ports["o1"].dcenter[1] < clearance_top else 0)
    reports = construction_report(component, conductors=conductors)
    for layer, report in reports.items():
        assert not report.defects, (layer, report.defects[:5])
        assert report.min_edge_dbu >= MIN_EDGE_DBU, layer
        assert report.holes.count() == (etch_holes if layer == ETCH else 0), layer
        # Reported only; the interior angle has no threshold yet.
        print(f"{build} [{sampling}] {layer}: min interior angle {report.min_angle_deg}°")


@pytest.mark.parametrize("sampling", SAMPLINGS)
@pytest.mark.parametrize("build", list(CONSTRUCTION_BUILDS))
def test_every_build_keeps_its_recorded_shape(build: str, sampling: str) -> None:
    PDK.activate()
    component = PDK.get_component(CELL, curve_sampling=sampling, **CONSTRUCTION_BUILDS[build])
    assert layer_hashes(component) == SHAPES[f"{build} [{sampling}]"]


def test_the_mirrored_junction_lands_where_its_record_says() -> None:
    """R9: the junction is mirrored across the x axis by hand, so check its port."""
    PDK.activate()
    component = PDK.get_component(CELL)
    port = component.ports["o_junction_lumped"]
    assert port.orientation == pytest.approx(45)
    center = component.info["junction_lumped_center_um"]
    assert tuple(port.dcenter) == pytest.approx(center, abs=1e-3)


def test_the_c_chip_opening_is_drawn_on_its_layer_parameter() -> None:
    PDK.activate()
    layer = tuple(LAYER.D0_TOP_M1_ETCH)
    component = PDK.get_component(CELL, c_chip_ground_mask_layer=layer)
    side = component.info["d0_top_ground_opening_side_um"]
    assert component.info["layers"]["c_chip_ground_mask"] == layer
    assert component.get_region(LAYER.D0_TOP_GROUND_MASK).is_empty()
    assert component.get_region(layer).bbox().width() == gf.kcl.to_dbu(side)


LENGTHS = (
    "qubit_pad_length",
    "qubit_pad_width",
    "qubit_gap",
    "coupling_electrode_to_qubit_distance",
    "coupling_electrode_gap",
    "coupling_electrode_insertion_length",
    "coupling_electrode_width",
    "coupling_electrode_port_length",
    "junction_width",
    "junction_length",
    "junction_arm_width",
    "bump_ring_offset",
    "indium_bump_size",
    "under_bump_size",
)


@pytest.mark.parametrize("name", LENGTHS)
def test_an_off_grid_length_is_refused_by_name(name: str) -> None:
    """R16: a value 0.4 nm off the 1 nm grid."""
    PDK.activate()
    message = f"{name} must be aligned to the active manufacturing grid 0.001 um, got 1.0004"
    with pytest.raises(ValueError, match=message):
        PDK.get_component(CELL, **{name: 1.0004})


@pytest.mark.parametrize("name", LENGTHS)
@pytest.mark.parametrize("value", [0.0, -2.0, float("inf")])
def test_a_length_that_is_not_finite_and_positive_is_refused_by_name(
    name: str, value: float
) -> None:
    PDK.activate()
    with pytest.raises(ValueError, match=f"{name} must be finite and positive"):
        PDK.get_component(CELL, **{name: value})


@pytest.mark.parametrize(
    ("settings", "message"),
    [
        # Centred on an axis, these widths need two equal halves on the grid.
        ({"qubit_pad_length": 309.501}, "qubit_pad_length must be an even number of grid steps"),
        ({"qubit_pad_width": 24.651}, "qubit_pad_width must be an even number of grid steps"),
        (
            {"coupling_electrode_width": 16.001},
            "coupling_electrode_width must be an even number of grid steps",
        ),
        ({"bump_ring_count_per_side": True}, "bump_ring_count_per_side must be an integer"),
        ({"bump_ring_count_per_side": 2.0}, "bump_ring_count_per_side must be an integer"),
        ({"bump_ring_count_per_side": -2}, "bump_ring_count_per_side must be non-negative"),
        ({"bump_ring_count_per_side": 3}, "must be 0 or an even integer of at least two"),
        ({"qubit_pad_length": 24.65}, "qubit_pad_length must exceed qubit_pad_width"),
        # (309.5 - 24.65) / 2 - 20 - 16 = 106.425 µm
        (
            {"coupling_electrode_insertion_length": 106.426},
            "coupling_electrode_insertion_length leaves insufficient corner clearance",
        ),
        # The ring's half side, 270.75 + 60 + 95 / 2 = 378.25 µm, over 4 bumps is
        # 94.56 µm, not more than the 95 µm footprint.
        ({"under_bump_size": 95.0}, "bump ring is too dense"),
        # The junction's contacts are 4 µm apart along y.
        ({"qubit_gap": 3.998}, "qubit_gap must be at least the junction's 4 um contact span"),
        # From 106.425 - 2 × 10 = 86.425 µm the west and south electrodes'
        # clearances meet and enclose the ground the ground arm ends on.
        ({"coupling_electrode_insertion_length": 86.425}, "the junction's arms must reach"),
        # Deeper still, the ground arm ends in the vertical bar's clearance.
        ({"coupling_electrode_insertion_length": 106.0}, "the junction's arms must reach"),
        # A 40 µm arm reaches the pad and the west electrode.
        ({"junction_arm_width": 40.0}, "the junction's arms must reach"),
    ],
)
def test_a_geometry_the_cell_cannot_draw_is_refused(settings: dict, message: str) -> None:
    """R15: refused with a message, never clamped."""
    PDK.activate()
    with pytest.raises(ValueError, match=message):
        PDK.get_component(CELL, **settings)


def test_the_limits_themselves_are_drawn() -> None:
    """The edge of each refused range above still builds."""
    PDK.activate()
    for settings in (
        {"qubit_gap": 4.0},
        {"coupling_electrode_insertion_length": 86.424},
        {"under_bump_size": 94.0},
    ):
        PDK.get_component(CELL, **settings)
