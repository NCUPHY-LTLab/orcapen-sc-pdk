"""Construction checks, recorded shapes and input checks of `interdigital_capacitor`.

Every build in `CONSTRUCTION_BUILDS`, at both curve samplings, passes the
construction checks (R18) and keeps the shape recorded in
`fixtures/interdigital_capacitor_shapes.json`. Those hashes were made before
the Issue #100 refactor: `layer_hashes` below, applied to the cell of
`origin/develop` at 2c334db, so a build that still matches them has the
pre-refactor shape on every layer.
"""

import hashlib
import json
from pathlib import Path

import gdsfactory as gf
import pytest
from geometry_checks import MIN_EDGE_DBU, construction_report

from orcapen_sc_pdk.pdk import PDK
from orcapen_sc_pdk.tech import LAYER

DRAW = tuple(LAYER.D0_TOP_M1_DRAW)
ETCH = tuple(LAYER.D0_TOP_M1_ETCH)
GROUND_MASK = tuple(LAYER.D0_TOP_GROUND_MASK)
SHAPES = json.loads(
    (Path(__file__).parent / "fixtures/interdigital_capacitor_shapes.json").read_text()
)

# The defaults and the corners of the supported range: one finger and two
# (the output comb empty, then one finger each), every length at 2 nm (a 1 nm
# length draws an edge under the 2 nm floor), the half comb, and fillet radii
# from 1 µm to just under half the finger width (1.65 µm at the defaults), also
# on the half comb's holes. "Purcell IDC" is the IDC the Purcell readout cell
# places.
CONSTRUCTION_BUILDS = {
    "defaults": {},
    "half": {"half": True},
    "fingers=1": {"fingers": 1},
    "fingers=2": {"fingers": 2},
    "smallest lengths": {
        "finger_length": 0.002,
        "finger_gap": 0.002,
        "finger_width": 0.002,
        "taper_length": 0.002,
        "terminal_extension_length_um": 0.002,
        "capacitor_ground_gap": 0.002,
    },
    "Purcell IDC": {"finger_length": 59.925, "cpw_xs": "cpw_6_7_6"},
    "corner_radius_um=1": {"corner_radius_um": 1.0},
    "corner_radius_um=1.649": {"corner_radius_um": 1.649},
    "half, corner_radius_um=1": {"half": True, "corner_radius_um": 1.0},
    "fingers=1, corner_radius_um=1": {"fingers": 1, "corner_radius_um": 1.0},
    "wide fingers, corner_radius_um=10": {
        "fingers": 4,
        "finger_width": 30.0,
        "finger_gap": 30.0,
        "corner_radius_um": 10.0,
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


def intended_holes(settings: dict) -> gf.kdb.Region:
    """The closed gaps of a half comb, sharp, in DBU; a full IDC has no hole.

    Without the output comb each gap between two input fingers runs from the
    comb's root to the output taper, which touches the finger tips.
    """
    if not settings.get("half"):
        return gf.kdb.Region()
    fingers = settings.get("fingers", 20)
    length = settings.get("finger_length", 100.0)
    width = settings.get("finger_width", 3.3)
    pitch = width + settings.get("finger_gap", 3.3)
    top = (fingers * width + (fingers - 1) * settings.get("finger_gap", 3.3)) / 2
    gaps = gf.kdb.Region()
    for index in range(0, fingers - 2, 2):  # below input finger `index`, above the next one
        bottom, ceiling = top - (index + 2) * pitch, top - index * pitch - width
        gaps.insert(gf.kdb.DBox(-length / 2, bottom, length / 2, ceiling).to_itype(gf.kcl.dbu))
    return gaps


@pytest.mark.parametrize("sampling", SAMPLINGS)
@pytest.mark.parametrize("build", list(CONSTRUCTION_BUILDS))
def test_every_polygon_is_drawn_as_meant(build: str, sampling: str) -> None:
    """Construction checks (R18) on every flattened polygon and every merged layer."""
    PDK.activate()
    settings = CONSTRUCTION_BUILDS[build]
    component = PDK.get_component("interdigital_capacitor", curve_sampling=sampling, **settings)
    holes = intended_holes(settings)
    # A half comb joins both terminals into one conductor, which cuts the etch
    # into the part above and the part below it, plus one island in each hole.
    polygons = (
        {DRAW: 1, GROUND_MASK: 1, ETCH: 2 + holes.count()}
        if settings.get("half")
        else {DRAW: 2, GROUND_MASK: 1, ETCH: 1}
    )
    reports = construction_report(component, conductors={DRAW: polygons[DRAW]})
    assert sorted(reports) == sorted(polygons)
    for layer, report in reports.items():
        assert not report.defects, (layer, report.defects[:5])
        assert report.min_edge_dbu >= MIN_EDGE_DBU, layer
        assert report.polygons == polygons[layer], layer
        if layer != DRAW:
            assert report.holes.is_empty(), layer
        elif settings.get("corner_radius_um", 0) == 0:
            assert (report.holes ^ holes).is_empty()
        else:
            # Filleting fills the corners of each gap; its straight edges stay put.
            assert (report.holes - holes).is_empty()
            assert sorted(hole.bbox() for hole in report.holes.each()) == sorted(
                gap.bbox() for gap in holes.each()
            )
        # Reported only; the interior angle has no threshold yet.
        print(f"{build} [{sampling}] {layer}: min interior angle {report.min_angle_deg}°")


@pytest.mark.parametrize("sampling", SAMPLINGS)
@pytest.mark.parametrize("build", list(CONSTRUCTION_BUILDS))
def test_every_build_keeps_its_recorded_shape(build: str, sampling: str) -> None:
    PDK.activate()
    settings = CONSTRUCTION_BUILDS[build]
    component = PDK.get_component("interdigital_capacitor", curve_sampling=sampling, **settings)
    assert layer_hashes(component) == SHAPES[f"{build} [{sampling}]"]


LENGTHS = (
    "finger_length",
    "finger_gap",
    "finger_width",
    "taper_length",
    "terminal_extension_length_um",
    "capacitor_ground_gap",
)


@pytest.mark.parametrize("name", [*LENGTHS, "corner_radius_um"])
def test_an_off_grid_length_is_refused_by_name(name: str) -> None:
    """R16: a value 0.4 nm off the 1 nm grid."""
    PDK.activate()
    message = f"{name} must be aligned to the active manufacturing grid 0.001 um, got 1.0004"
    with pytest.raises(ValueError, match=message):
        PDK.get_component("interdigital_capacitor", **{name: 1.0004})


@pytest.mark.parametrize("name", LENGTHS)
@pytest.mark.parametrize("value", [0.0, -3.3])
def test_a_length_that_is_not_positive_is_refused_by_name(name: str, value: float) -> None:
    PDK.activate()
    with pytest.raises(ValueError, match=f"{name} must be finite and positive"):
        PDK.get_component("interdigital_capacitor", **{name: value})


@pytest.mark.parametrize(
    ("settings", "message"),
    [
        ({"fingers": 0}, "fingers must be at least 1"),
        ({"corner_radius_um": -1.0}, "corner_radius_um must be finite and nonnegative"),
        # The comb height 20 × 3.301 + 19 × 3.299 = 128.701 µm is an odd number of nm.
        ({"finger_width": 3.301, "finger_gap": 3.299}, "must be an even number of grid steps"),
        # The finger tip, 3.3 µm wide, holds two fillets of at most 1.65 µm.
        ({"corner_radius_um": 1.65}, "corner_radius_um=1.65 does not fit tangent segments"),
    ],
)
def test_a_geometry_the_cell_cannot_draw_is_refused(settings: dict, message: str) -> None:
    """R15: refused with a message, never clamped."""
    PDK.activate()
    with pytest.raises(ValueError, match=message):
        PDK.get_component("interdigital_capacitor", **settings)


# The default comb, 128.7 µm tall, rises 59.35 µm above the 10 µm CPW on each
# side, so a taper meets it at atan(taper_length / 59.35); 1.036 µm is the
# shortest on the grid at no less than 1°, the sharpest corner SCGSim's
# Simulation DRC accepts (meshing class B, wedge_angle_deg; #117).
@pytest.mark.parametrize("taper_length", [0.002, 0.01, 1.035])
def test_a_taper_meeting_the_comb_sharper_than_one_degree_is_refused(taper_length: float) -> None:
    PDK.activate()
    with pytest.raises(ValueError, match="^taper_length must be at least 1.036 um"):
        PDK.get_component("interdigital_capacitor", taper_length=taper_length)


@pytest.mark.parametrize(
    "settings",
    [
        {"taper_length": 1.036},
        # A half comb with an odd number of fingers runs a finger on at every corner.
        {"half": True, "fingers": 21, "taper_length": 0.01},
        # A comb lower than the CPW narrows into its taper and has no such corner.
        {"fingers": 1, "taper_length": 0.002},
        # A fillet replaces the corner with an arc (#127 review).
        {"taper_length": 0.5, "corner_radius_um": 0.01},
    ],
    ids=["1.036 um", "half, 21 fingers", "comb below the CPW", "0.5 um, rounded"],
)
def test_a_taper_with_no_corner_sharper_than_one_degree_is_drawn(settings: dict) -> None:
    PDK.activate()
    component = PDK.get_component("interdigital_capacitor", **settings)
    for layer, report in construction_report(component).items():
        assert report.min_angle_deg >= 1.0, layer
        assert not report.defects, (layer, report.defects)
