"""The Purcell readout cell.

That is `capacitive_coupling_intrinsic_individual_purcell_filter_readout_resonators`.
Three kinds of test:

- The Issue #100 refactor changed no shape. `fixtures/purcell_cell.json`
  holds, for each build in `BUILDS` at both curve samplings, the layers, ports
  and `info` that `build_record` read from `origin/develop` before the
  refactor; its `source` names the commit. Develop's four arm and section
  lengths were off the 1 nm grid, and #62 rounds them to whole nm, so develop
  was built with the rounded lengths passed explicitly. Develop's own defaults
  are recorded in `off_grid_defaults`: they draw the same layers and ports. To
  record the fixture, extract that commit's package (`git archive <commit>
  orcapen_sc_pdk`), put it first on `PYTHONPATH` and call `build_record` on
  each build.
- Every build passes the construction checks (R18).
- The cell refuses the inputs its docstring excludes (R15, R16).
"""

import hashlib
import inspect
import json
import math
from itertools import pairwise
from pathlib import Path

import gdsfactory as gf
import pytest
from geometry_checks import MIN_EDGE_DBU, construction_report

from orcapen_sc_pdk.cells.layout.purcell import (
    capacitive_coupling_intrinsic_individual_purcell_filter_readout_resonators as purcell,
)
from orcapen_sc_pdk.pdk import PDK
from orcapen_sc_pdk.tech import LAYER

CELL = "capacitive_coupling_intrinsic_individual_purcell_filter_readout_resonators"
FIXTURE = Path(__file__).parent / "fixtures" / "purcell_cell.json"
DEFAULTS = {
    name: parameter.default for name, parameter in inspect.signature(purcell).parameters.items()
}
ARMS = ("filter_open", "readout_open", "readout_short", "filter_short")
SAMPLINGS = ("fabrication", "simulation")


def turned(angle: int) -> dict[str, object]:
    """The default layout turned by `angle` (a multiple of 90°) about the origin."""

    def turn(x: float, y: float) -> tuple[float, float]:
        for _ in range(angle // 90):
            x, y = -y, x
        return x, y

    settings: dict[str, object] = {"mtl_orientation": float(angle)}
    for arm in ARMS:
        x, y, orientation = DEFAULTS[f"{arm}_anchor"]
        settings[f"{arm}_anchor"] = (*turn(x, y), (orientation + angle) % 360)
        settings[f"{arm}_waypoints"] = tuple(turn(*point) for point in DEFAULTS[f"{arm}_waypoints"])
    return settings


def moved(dx: float, dy: float) -> dict[str, object]:
    """The default layout moved by (`dx`, `dy`) µm."""
    settings: dict[str, object] = {"mtl_center": (dx, dy)}
    for arm in ARMS:
        x, y, orientation = DEFAULTS[f"{arm}_anchor"]
        settings[f"{arm}_anchor"] = (x + dx, y + dy, orientation)
        settings[f"{arm}_waypoints"] = tuple(
            (x + dx, y + dy) for x, y in DEFAULTS[f"{arm}_waypoints"]
        )
    return settings


# Builds by name. They cover the defaults, the section moved and turned to
# each orientation (which turns the IDC and every arm with it), the bottom
# face, and a smaller bend radius with each arm as long as its route through
# the default waypoints. Every one of them builds on develop.
BUILDS = {
    "defaults": {},
    "moved": moved(150.0, -75.0),
    "turned 90": turned(90),
    "turned 180": turned(180),
    "turned 270": turned(270),
    "bottom face": {
        "draw_layer": LAYER.D1_BOTTOM_M1_DRAW,
        "etch_layer": LAYER.D1_BOTTOM_M1_ETCH,
        "ground_mask_layer": LAYER.D1_BOTTOM_GROUND_MASK,
    },
    "radius 80, finger 50": {
        "cpw_radius": 80.0,
        "readout_open_length": 2582.431,
        "shared_short_length": 2287.471,
        "filter_open_length": 2362.279,
        "idc_finger_length": 50.0,
    },
}


def layer_fingerprints(component: gf.Component) -> dict[str, dict[str, object]]:
    """Per layer of the flattened cell: polygon count, area and a hash of the merged polygons.

    Merging puts every polygon in KLayout's normal form, so two builds with the
    same hash have the same merged polygons: their XOR is empty.
    """
    flat = component.copy()
    flat.flatten()
    fingerprints = {}
    for layer_index in flat.kcl.layer_indexes():
        region = gf.kdb.Region(flat.begin_shapes_rec(layer_index))
        if region.is_empty():
            continue
        info = flat.kcl.get_info(layer_index)
        polygons = sorted(polygon.to_s() for polygon in region.merged().each())
        fingerprints[f"{info.layer}/{info.datatype}"] = {
            "polygons": len(polygons),
            "area_dbu2": region.merged().area(),
            "sha256": hashlib.sha256("\n".join(polygons).encode()).hexdigest(),
        }
    return fingerprints


def port_records(component: gf.Component) -> list[list[object]]:
    """Each port in order: name, centre and width in µm, orientation, type and layer."""
    return [
        [
            port.name,
            port.dcenter[0],
            port.dcenter[1],
            port.dwidth,
            port.orientation,
            str(port.port_type),
            str(port.layer),
        ]
        for port in component.ports
    ]


def build_record(component: gf.Component) -> dict[str, object]:
    """What the fixture records for one build, in JSON types."""
    return json.loads(
        json.dumps(
            {
                "layers": layer_fingerprints(component),
                "ports": port_records(component),
                "info": component.info.model_dump(),
            }
        )
    )


def info_differences(before: object, after: object, path: str = "") -> list[str]:
    """The paths at which two JSON values differ, such as `path_geometry.mtl_instance.length_um`."""
    if isinstance(before, dict) and isinstance(after, dict):
        return [
            difference
            for key in sorted(before.keys() | after.keys())
            for difference in info_differences(
                before.get(key), after.get(key), f"{path}.{key}" if path else key
            )
        ]
    return [] if before == after else [path]


@pytest.fixture(autouse=True)
def active_pdk() -> None:
    PDK.activate()


@pytest.fixture(scope="module")
def recorded() -> dict[str, object]:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


@pytest.mark.parametrize("sampling", SAMPLINGS)
@pytest.mark.parametrize("build", list(BUILDS))
def test_build_is_unchanged_from_develop(build: str, sampling: str, recorded) -> None:
    built = build_record(gf.get_component(CELL, curve_sampling=sampling, **BUILDS[build]))
    assert built == recorded["builds"][f"{build} [{sampling}]"]


# Develop's own defaults differ from the rounded ones in the requested lengths
# and in what follows from them: the section, an odd 311257 nm long, now sits
# half a step towards its o1 ends instead of towards its o2 ends, so each arm
# starts 1 nm further out and its route is 1 nm longer or shorter, still within
# its 1 nm tolerance.
ROUNDING_CHANGES = {
    "coupled_length_um",
    "filter_open_length_um",
    "readout_open_length_um",
    "shared_short_length_um",
    "path_geometry.mtl_instance.length_um",
    "path_geometry.mtl_instance.actual_center_um",
    "path_geometry.mtl_instance.ports.p_o1.center_um",
    "path_geometry.mtl_instance.ports.p_o2.center_um",
    "path_geometry.mtl_instance.ports.r_o1.center_um",
    "path_geometry.mtl_instance.ports.r_o2.center_um",
    *(
        f"path_geometry.{arm}.{key}"
        for arm in ARMS
        for key in (
            "base_length_um",
            "length_error_um",
            "native_area_length_um",
            "realized_length_um",
            "requested_length_um",
            "route_backbone",
            "start_port.x",
            "tuning.base_length_um",
            "tuning.extra_needed_um",
            "tuning.requested_length_um",
        )
    ),
}


@pytest.mark.parametrize("sampling", SAMPLINGS)
def test_default_lengths_on_the_grid_draw_what_develop_drew(sampling: str, recorded) -> None:
    """#62: the defaults rounded to whole nm change no layer and no port."""
    built = build_record(gf.get_component(CELL, curve_sampling=sampling))
    before = recorded["off_grid_defaults"][f"defaults [{sampling}]"]
    assert built["layers"] == before["layers"]
    assert built["ports"] == before["ports"]
    assert set(info_differences(before["info"], built["info"])) == ROUNDING_CHANGES


@pytest.mark.parametrize("sampling", SAMPLINGS)
@pytest.mark.parametrize("build", list(BUILDS))
def test_every_build_is_drawn_as_meant(build: str, sampling: str) -> None:
    """Construction checks (R18): three conductors, two etch and mask outlines, no hole.

    The conductors are the readout resonator, the filter resonator with the
    IDC input comb, and the IDC output comb with the feedline terminal. The
    inter-trace ground of the MTL section keeps the two resonators' etch and
    mask apart.
    """
    settings = BUILDS[build]
    component = gf.get_component(CELL, curve_sampling=sampling, **settings)
    draw = tuple(settings.get("draw_layer", LAYER.D0_TOP_M1_DRAW))
    etch = tuple(settings.get("etch_layer", LAYER.D0_TOP_M1_ETCH))
    mask = tuple(settings.get("ground_mask_layer", LAYER.D0_TOP_GROUND_MASK))
    reports = construction_report(component, conductors={draw: 3})
    assert {layer: report.polygons for layer, report in reports.items()} == {
        draw: 3,
        etch: 2,
        mask: 2,
    }
    for layer, report in reports.items():
        assert not report.defects, (layer, report.defects[:5])
        assert report.min_edge_dbu >= MIN_EDGE_DBU, layer
        assert report.holes.is_empty(), layer
        # Reported only; the interior angle has no threshold yet.
        print(f"{build} [{sampling}] {layer}: min interior angle {report.min_angle_deg}°")
    # R13: the etch is the ground mask minus the metal.
    regions = {layer: component.get_region(layer, merge=True) for layer in (draw, etch, mask)}
    assert (regions[etch] ^ (regions[mask] - regions[draw])).is_empty()


# Arms longer than their route through the default waypoints, so each takes
# one dogleg, with the arms it tunes: both short arms on a horizontal segment,
# then on a vertical one (the layout turned by 90°), and each open arm.
# Develop raised on every one of them: its dogleg left out its last corner.
DOGLEG_BUILDS = {
    "short arms +400": (
        {"shared_short_length": 2670.303},
        {"readout_short", "filter_short"},
    ),
    "short arms +400, turned 90": (
        {"shared_short_length": 2670.303, **turned(90)},
        {"readout_short", "filter_short"},
    ),
    "readout open arm +400": ({"readout_open_length": 2939.512}, {"readout_open"}),
    "filter open arm +400": ({"filter_open_length": 2719.36}, {"filter_open"}),
}


@pytest.mark.parametrize("sampling", SAMPLINGS)
@pytest.mark.parametrize("build", list(DOGLEG_BUILDS))
def test_an_arm_longer_than_its_route_takes_one_rectangular_dogleg(
    build: str, sampling: str
) -> None:
    settings, tuned_arms = DOGLEG_BUILDS[build]
    component = gf.get_component(CELL, curve_sampling=sampling, **settings)
    path_geometry = component.info["path_geometry"]
    assert {arm for arm in ARMS if path_geometry[arm]["tuning"]["enabled"]} == tuned_arms
    for arm in tuned_arms:
        record = path_geometry[arm]
        assert record["realized_length_um"] == pytest.approx(
            record["target_grid_length_um"], abs=0.001 + 1e-9
        )
        # Four corners inserted after the chosen segment's start, every leg axis-aligned.
        index = record["tuning"]["dogleg"]["segment_index"]
        routed, supplied = record["routed_waypoints"], record["supplied_waypoints"]
        assert routed[: index + 1] == supplied[: index + 1]
        assert routed[index + 5 :] == supplied[index + 1 :]
        assert all(x0 == x1 or y0 == y1 for (x0, y0), (x1, y1) in pairwise(routed))
        # The dogleg's far side lies farther from the MTL section than the segment.
        assert math.dist(routed[index + 2], (0, 0)) > math.dist(routed[index + 1], (0, 0))
    reports = construction_report(component, conductors={tuple(LAYER.D0_TOP_M1_DRAW): 3})
    for layer, report in reports.items():
        assert not report.defects, (layer, report.defects[:5])
        assert report.min_edge_dbu >= MIN_EDGE_DBU, layer
        assert report.holes.is_empty(), layer


LENGTHS = (
    "readout_open_length",
    "shared_short_length",
    "coupled_length",
    "filter_open_length",
    "idc_finger_length",
    "cpw_radius",
)


@pytest.mark.parametrize("name", LENGTHS)
def test_an_off_grid_length_is_refused_by_name(name: str) -> None:
    """R16: a value 0.4 nm off the 1 nm grid."""
    value = DEFAULTS[name] + 0.0004
    message = f"{name} must be aligned to the active manufacturing grid 0.001 um, got {value!r}"
    with pytest.raises(ValueError, match=message):
        gf.get_component(CELL, **{name: value})


@pytest.mark.parametrize("name", LENGTHS)
@pytest.mark.parametrize("value", [0.0, -100.0, float("inf")])
def test_a_length_that_is_not_finite_and_positive_is_refused_by_name(
    name: str, value: float
) -> None:
    with pytest.raises(ValueError, match=f"{name} must be finite and positive"):
        gf.get_component(CELL, **{name: value})


@pytest.mark.parametrize(
    ("settings", "message"),
    [
        ({"mtl_center": (0.0004, 0.0)}, r"mtl_center\[0\] must be aligned"),
        (
            {"readout_short_anchor": (2022.771, 500.0004, 0.0)},
            r"readout_short_anchor\[1\] must be aligned",
        ),
        (
            {"filter_short_waypoints": ((255.628, -11.0), (355.6284, -11.0))},
            r"filter_short_waypoints\[1\]\[0\] must be aligned",
        ),
        ({"readout_open_waypoints": ()}, "readout_open_waypoints must hold at least one"),
        ({"mtl_orientation": 45.0}, "mtl_orientation must be a multiple of 90 degrees"),
        (
            {"filter_open_anchor": (-355.628, -1011.0, 260.0)},
            r"filter_open_anchor\[2\] must be a multiple of 90 degrees",
        ),
        # The route through the default waypoints is 2270.303 µm long.
        ({"shared_short_length": 2000.0}, "Constrained base route exceeds target length"),
        # 200 µm more is less than the shortest dogleg adds, (2π − 4) × 100 µm.
        (
            {"shared_short_length": 2470.303},
            "Unable to satisfy requested arm length with one rectangular dogleg",
        ),
    ],
)
def test_a_placement_the_cell_cannot_draw_is_refused(settings: dict, message: str) -> None:
    """R15, R16: refused with a message that names the parameter, never adjusted."""
    with pytest.raises(ValueError, match=message):
        gf.get_component(CELL, **settings)
