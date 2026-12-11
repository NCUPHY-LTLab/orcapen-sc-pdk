"""OrcaPen 2.0 layer numbering, migration map, display groups and stack builder."""

import json
import re
from pathlib import Path

import gdsfactory as gf
import pytest
import yaml
from gdsfactory.technology.layer_stack import DerivedLayer, LogicalLayer

from orcapen_sc_pdk.config import PATH
from orcapen_sc_pdk.pdk import PDK
from orcapen_sc_pdk.tech import (
    LAYER,
    LAYER_STACK,
    LEGACY_LAYER_MAP,
    LEGACY_LAYER_NUMBERS,
    get_layer_stack,
    get_single_die_layer_stack,
    get_two_die_flip_chip_layer_stack,
    remap_legacy_layers,
)

FIXTURE = Path(__file__).parent / "fixtures/layer_stack_1x.json"
GLOBAL_LAYERS = {
    "DICE": (70, 0),
    "TEXT": (90, 0),
    "LABEL_SETTINGS": (100, 0),
    "LABEL_INSTANCE": (101, 0),
    "WG": (102, 0),
    "DEVICE_KEEPOUT": (120, 0),
    "ROUTING_KEEPOUT": (120, 1),
    "OUTER_VACUUM_AREA": (201, 3),
    "ERROR_PATH": (1000, 0),
}
FACE_CODES = {
    "M1_DRAW": (1, 0),
    "M1_ETCH": (1, 1),
    "M2_DRAW": (2, 0),
    "M2_ETCH": (2, 1),
    "M3_DRAW": (3, 0),
    "M3_ETCH": (3, 1),
    "M4_DRAW": (4, 0),
    "M4_ETCH": (4, 1),
    "AB_DRAW": (10, 0),
    "AB_VIA": (10, 1),
    "JJ_DRAW": (20, 0),
    "TSV": (30, 0),
    "ALN": (40, 0),
    "FLUX_TRAP_HOLE": (44, 0),
    "FLUX_TRAP_KEEPOUT": (44, 1),
    "GROUND_MASK": (45, 0),
    "M1_DOMAIN": (46, 0),
    "SIM_BOUNDARY": (47, 0),
}
FACE_LEVEL_SUFFIXES = ("M1", "M2", "M3", "M4", "AIRBRIDGE_VIA", "AIRBRIDGE", "SIM_BOUNDARY")


def _formula_layers() -> dict[str, tuple[int, int]]:
    """Every layer name and pair from the numbering rule of Issue #83."""
    layers = dict(GLOBAL_LAYERS)
    for die in range(11):
        for side, top in (("BOTTOM", 0), ("TOP", 1)):
            block = 2000 + 100 * die + 50 * top
            for suffix, (code, datatype) in FACE_CODES.items():
                layers[f"D{die}_{side}_{suffix}"] = (block + code, datatype)
        layers[f"D{die}_SUBSTRATE_AREA"] = (2000 + 100 * die + 48, 0)
        if die < 10:
            top_block = 2000 + 100 * die + 50
            pair = f"D{die}_D{die + 1}"
            layers[f"{pair}_INDIUM_BUMP"] = (top_block + 35, 0)
            layers[f"{pair}_UNDER_BUMP"] = (top_block + 35, 1)
            layers[f"{pair}_INDIUM_GROUND_KEEPOUT"] = (top_block + 35, 2)
            layers[f"D{die}_TO_D{die + 1}_GAP_AREA"] = (top_block + 48, 0)
    return layers


def _pair(layer) -> tuple[int, int]:
    return (int(layer.layer), int(layer.datatype))


def _layer_map() -> dict[str, tuple[int, int]]:
    return {member.name: _pair(member) for member in LAYER}


def test_layer_map_follows_the_numbering_rule() -> None:
    assert _layer_map() == _formula_layers()
    assert _layer_map()["D0_TOP_M2_DRAW"] == (2052, 0)
    assert _layer_map()["D3_BOTTOM_M1_ETCH"] == (2301, 1)
    assert _layer_map()["D10_TOP_SIM_BOUNDARY"] == (3097, 0)


def test_new_pairs_are_unique_and_clear_of_global_layers() -> None:
    pairs = list(_layer_map().values())
    assert len(pairs) == len(set(pairs))
    per_die = [pair for name, pair in _layer_map().items() if name not in GLOBAL_LAYERS]
    assert all(2001 <= layer <= 3098 for layer, _ in per_die)
    assert {layer for layer, _ in GLOBAL_LAYERS.values()}.isdisjoint(
        {layer for layer, _ in per_die}
    )


def test_legacy_map_covers_every_1x_layer_once() -> None:
    assert len(LEGACY_LAYER_NUMBERS) == 55
    assert set(LEGACY_LAYER_NUMBERS) <= set(_layer_map())
    olds = list(LEGACY_LAYER_NUMBERS.values())
    assert len(olds) == len(set(olds)) == len(LEGACY_LAYER_MAP)
    news = list(LEGACY_LAYER_MAP.values())
    assert len(news) == len(set(news))
    for name, old in LEGACY_LAYER_NUMBERS.items():
        new = LEGACY_LAYER_MAP[old]
        assert new == _layer_map()[name]
        if name in GLOBAL_LAYERS:
            assert new == old == GLOBAL_LAYERS[name]
        else:
            # A moved 1.x pair is never the 2.0 pair of another layer.
            assert old not in set(_layer_map().values())


def test_remap_legacy_layers_moves_shapes_of_a_legacy_gds(tmp_path: Path) -> None:
    PDK.activate()
    legacy = gf.Component("legacy_top")
    child = gf.Component("legacy_child")
    child.add_polygon([(0, 0), (20, 0), (20, 20)], layer=(40, 0))
    legacy << child
    legacy.add_polygon([(0, 0), (10, 0), (10, 10)], layer=(1, 0))
    legacy.add_polygon([(0, 0), (5, 0), (5, 5)], layer=(202, 1))
    legacy.add_polygon([(0, 0), (8, 0), (8, 8)], layer=(70, 0))
    legacy.add_polygon([(0, 0), (3, 0), (3, 3)], layer=(7, 0))
    source = legacy.write_gds(tmp_path / "legacy.gds")

    migrated = remap_legacy_layers(gf.import_gds(source))
    output = gf.kdb.Layout()
    output.read(str(migrated.write_gds(tmp_path / "migrated.gds")))
    written = {
        (output.get_info(index).layer, output.get_info(index).datatype)
        for index in output.layer_indexes()
        if not all(output.cell(cell).shapes(index).is_empty() for cell in range(output.cells()))
    }
    assert written == {
        _pair(LAYER.D0_TOP_M1_DRAW),
        _pair(LAYER.D0_TOP_SIM_BOUNDARY),
        _pair(LAYER.D0_D1_INDIUM_BUMP),
        (70, 0),
        (7, 0),
    }


def test_klayout_connectivity_symbols_use_layer_map_pairs() -> None:
    text = PATH.lyt.read_text()
    symbols = re.findall(r"<symbols>(\w+)='(\d+)/(\d+)'</symbols>", text)
    assert symbols
    for name, layer, datatype in symbols:
        assert (int(layer), int(datatype)) == _layer_map()[name]


def test_layer_views_group_layers_by_die() -> None:
    groups = yaml.safe_load(PATH.lyp_yaml.read_text())["LayerViews"]
    dies = [f"D{die}" for die in range(11)]
    assert list(groups) == [*dies, "Shared", "Admin", "gdsfactory"]
    members = {group: groups[group]["group_members"] for group in groups}
    assert set(members["Shared"]) == {"DEVICE_KEEPOUT", "ROUTING_KEEPOUT", "OUTER_VACUUM_AREA"}
    assert set(members["Admin"]) == {"DICE", "TEXT", "ERROR_PATH"}
    assert set(members["gdsfactory"]) == {"LABEL_SETTINGS", "LABEL_INSTANCE", "WG"}
    for die in dies:
        expected = {name for name in _layer_map() if name.startswith(f"{die}_")}
        assert set(members[die]) == expected
    for group in members.values():
        for name, view in group.items():
            assert tuple(view["layer"]) == _layer_map()[name]


def _expression(layer):
    if isinstance(layer, LogicalLayer):
        return list(_pair(layer.layer))
    if isinstance(layer, DerivedLayer):
        return [layer.operation, _expression(layer.layer1), _expression(layer.layer2)]
    raise TypeError(layer)


def _plain(level) -> dict:
    return json.loads(
        json.dumps(
            {
                "layer": _expression(level.layer),
                "derived_layer": (
                    None if level.derived_layer is None else _expression(level.derived_layer)
                ),
                "zmin": level.zmin,
                "thickness": level.thickness,
                "material": level.material,
                "info": level.info,
            }
        )
    )


def _renumbered(name: str, record: dict) -> dict:
    """Return a 1.x fixture level with its GDS pairs moved to 2.0 pairs.

    The flux-trap holes of Issue #92 are the only other change: every M1 also
    removes its face's holes and carries their fill spec, the face-ground-mask
    recipe names the hole layer, and DEVICE_KEEPOUT and INDIUM_GROUND_KEEPOUT
    list the hole fill among their consumers.
    """

    def new(pair):
        return list(LEGACY_LAYER_MAP[tuple(pair)])

    def expression(value):
        if isinstance(value[0], str):
            return [value[0], expression(value[1]), expression(value[2])]
        return new(value)

    record = json.loads(json.dumps(record))
    record["layer"] = expression(record["layer"])
    if record["derived_layer"] is not None:
        record["derived_layer"] = expression(record["derived_layer"])
    info = record["info"]
    if "physical_layer" in info:
        pairs = info["physical_layer"]["source_level_and_gds_pair"]
        pairs["positive_or_logical_output_pair"] = new(pairs["positive_or_logical_output_pair"])
    if "ground_bump_fill_spec" in info:
        spec = info["ground_bump_fill_spec"]
        spec["body_layer"] = new(spec["body_layer"])
        spec["contact_layer"] = new(spec["contact_layer"])
        for keepout in spec["keepout_records"]:
            keepout["layer"] = new(keepout["layer"])
        device, _routing, indium_ground = spec["keepout_records"]
        device["consumers"].append("flux_trap_hole")
        indium_ground["consumers"].append("flux_trap_hole")
    if name.endswith("_M1"):
        face = name.removesuffix("_M1")
        hole = list(_pair(LAYER[f"{face}_FLUX_TRAP_HOLE"]))
        etch_minus_draw = record["layer"][2]
        etch_minus_draw[1] = ["or", etch_minus_draw[1], hole]
        if "geometry" in info:
            info["geometry"]["flux_trap_hole_layer"] = hole
        # tests/test_flux_trap_holes.py checks the spec itself.
        info["flux_trap_hole_fill_spec"] = _plain_info(
            LAYER_STACK.layers[name].info["flux_trap_hole_fill_spec"]
        )
    return record


def _plain_info(value):
    return json.loads(json.dumps(value))


def test_default_stack_keeps_1x_levels_except_gds_pairs() -> None:
    legacy = json.loads(FIXTURE.read_text())
    stack = get_layer_stack()
    faces = ("D0_BOTTOM", "D0_TOP", "D1_BOTTOM", "D1_TOP")
    added = {f"{face}_M{level}" for face in faces for level in (2, 3, 4)}
    assert set(stack.layers) == set(legacy) | added
    for name, record in legacy.items():
        assert _plain(stack.layers[name]) == _renumbered(name, record), name
    assert get_two_die_flip_chip_layer_stack() is LAYER_STACK
    assert set(LAYER_STACK.layers) == set(stack.layers)


def test_single_die_stack_keeps_its_levels_and_adds_top_m2_m4() -> None:
    full = get_layer_stack()
    for include_airbridges, extra in ((False, ()), (True, ("AIRBRIDGE_VIA", "AIRBRIDGE"))):
        stack = get_single_die_layer_stack(include_airbridges=include_airbridges)
        names = ["D0_SUBSTRATE", "D0_TOP_M1", "D0_TOP_M2", "D0_TOP_M3", "D0_TOP_M4"]
        names += ["D0_TOP_SIM_BOUNDARY", *(f"D0_TOP_{suffix}" for suffix in extra)]
        assert list(stack.layers) == names
        for name in names:
            expected = _plain(full.layers[name])
            if name.startswith("D0_TOP_M"):
                expected["info"].pop("host_void_semantic_id", None)
            assert _plain(stack.layers[name]) == expected, name
            assert stack.layers[name] is not full.layers[name]


def _assert_physical_facts_match_levels(stack) -> None:
    for name, level in stack.layers.items():
        physical = level.info.get("physical_layer")
        if physical is None:
            continue
        assert physical["source_interval_um"] == [level.zmin, level.zmin + level.thickness], name
        dimensions = physical["physical_dimensions"]
        size = dimensions.get("normal_thickness_um", dimensions.get("axial_span_um"))
        assert size == level.thickness, name


def _interval(stack, name) -> tuple[float, float]:
    level = stack.layers[name]
    return (level.zmin, level.zmin + level.thickness)


def test_m2_m4_sit_on_the_level_below_and_use_finite_volumes() -> None:
    stack = get_layer_stack()
    for face, outward in (("D0_BOTTOM", -1), ("D0_TOP", 1), ("D1_BOTTOM", -1), ("D1_TOP", 1)):
        for level in (2, 3, 4):
            below = _interval(stack, f"{face}_M{level - 1}")
            here = _interval(stack, f"{face}_M{level}")
            if outward == 1:
                assert here[0] == pytest.approx(below[1])
            else:
                assert here[1] == pytest.approx(below[0])
            m_level = stack.layers[f"{face}_M{level}"]
            assert m_level.thickness == pytest.approx(0.1)
            physical = m_level.info["physical_layer"]
            assert physical["feature_kind"] == "finite_volume"
            assert physical["source_level_and_gds_pair"]["positive_or_logical_output_pair"] == list(
                _pair(LAYER[f"{face}_M{level}_DRAW"])
            )
            assert m_level.info["simulation_role"] == "conductor"
            assert m_level.info["part_role"] == "face_metal"
            assert m_level.layer.operation == "not"
            assert _pair(m_level.layer.layer1.layer) == _pair(LAYER[f"{face}_M{level}_DRAW"])
            assert _pair(m_level.layer.layer2.layer) == _pair(LAYER[f"{face}_M{level}_ETCH"])
    assert stack.layers["D0_TOP_M2"].info["host_void_semantic_id"] == "D0_TO_D1_GAP"
    assert "host_void_semantic_id" not in stack.layers["D1_TOP_M2"].info


def test_mesh_orders_are_distinct_and_m2_m4_win_over_airbridges_and_bumps() -> None:
    stack = get_layer_stack(11)
    orders = [level.mesh_order for level in stack.layers.values()]
    assert len(orders) == len(set(orders))
    metal = [
        level.mesh_order for name, level in stack.layers.items() if re.search("_M[234]$", name)
    ]
    others = [
        level.mesh_order
        for name, level in stack.layers.items()
        if name.endswith(("AIRBRIDGE", "AIRBRIDGE_VIA", "INDIUM_BUMP"))
    ]
    assert max(metal) < min(others)
    conductors = [
        level.mesh_order
        for level in stack.layers.values()
        if level.info.get("simulation_role") == "conductor"
    ]
    regions = [
        level.mesh_order
        for level in stack.layers.values()
        if level.info.get("simulation_role") == "solution_region"
    ]
    assert max(conductors) < min(regions)


def test_m1_thickness_override_moves_every_level_above() -> None:
    base = get_layer_stack()
    stack = get_layer_stack(overrides={"D0_TOP_M1": {"thickness": 0.2}})
    _assert_physical_facts_match_levels(stack)
    assert _interval(stack, "D0_TOP_M1") == pytest.approx((0.0, 0.2))
    assert _interval(stack, "D0_TOP_M2") == pytest.approx((0.2, 0.3))
    # Airbridges and bumps start at the M1 surface, whatever lies on it.
    assert _interval(stack, "D0_TOP_AIRBRIDGE_VIA") == pytest.approx((0.2, 3.2))
    assert _interval(stack, "D0_TOP_AIRBRIDGE") == pytest.approx((3.2, 3.5))
    assert stack.layers["D0_TOP_SIM_BOUNDARY"].zmin == pytest.approx(0.1)
    assert _interval(stack, "D0_D1_INDIUM_BUMP") == pytest.approx((0.2, 8.2))
    assert _interval(stack, "D0_D1_UNDER_BUMP") == pytest.approx((0.0, 0.2))
    # The M1-to-M1 gap stays 8 um, so the upper die moves up by 0.1 um.
    assert _interval(stack, "D0_TO_D1_GAP") == pytest.approx((0.0, 8.3))
    for name in ("D1_SUBSTRATE", "D1_BOTTOM_M1", "D1_TOP_M4", "D1_BOTTOM_TSV", "OUTER_VACUUM"):
        moved = _interval(stack, name)
        assert moved == pytest.approx(tuple(z + 0.1 for z in _interval(base, name))), name
    for name in ("D0_SUBSTRATE", "D0_BOTTOM_M4", "D0_TOP_TSV"):
        assert _interval(stack, name) == _interval(base, name), name
    assert stack.layers["D0_TOP_AIRBRIDGE"].info["airbridge_process"][
        "base_metal_thickness_um"
    ] == pytest.approx(0.2)


def test_m2_thickness_and_spacing_overrides_move_m3_m4_only() -> None:
    base = get_layer_stack()
    stack = get_layer_stack(
        overrides={
            "D0_TOP_M2": {"thickness": 4.0, "spacing": 0.5},
            "D1_BOTTOM_M2": {"thickness": 2.0},
        }
    )
    _assert_physical_facts_match_levels(stack)
    assert _interval(stack, "D0_TOP_M2") == pytest.approx((0.6, 4.6))
    assert _interval(stack, "D0_TOP_M3") == pytest.approx((4.6, 4.7))
    assert _interval(stack, "D0_TOP_M4") == pytest.approx((4.7, 4.8))
    assert _interval(stack, "D1_BOTTOM_M2") == pytest.approx((6.1, 8.1))
    assert _interval(stack, "D1_BOTTOM_M3") == pytest.approx((6.0, 6.1))
    physical = stack.layers["D0_TOP_M2"].info["physical_layer"]
    assert physical["physical_dimensions"] == {"axial_span_um": 4.0}
    for name in base.layers:
        if not re.fullmatch(r"(D0_TOP|D1_BOTTOM)_M[234]", name):
            assert _interval(stack, name) == _interval(base, name), name


def test_substrate_and_gap_overrides_move_upper_dies() -> None:
    stack = get_layer_stack(
        3,
        overrides={
            "D1_SUBSTRATE": {"thickness": 300.0},
            "D1_TO_D2_GAP": {"metal_face_gap": 10.0},
        },
    )
    _assert_physical_facts_match_levels(stack)
    assert _interval(stack, "D1_SUBSTRATE") == pytest.approx((8.2, 308.2))
    assert _interval(stack, "D1_TO_D2_GAP") == pytest.approx((308.2, 318.4))
    assert _interval(stack, "D1_D2_INDIUM_BUMP") == pytest.approx((308.3, 318.3))
    assert _interval(stack, "D2_SUBSTRATE") == pytest.approx((318.4, 818.4))
    assert stack.layers["OUTER_VACUUM"].zmin == pytest.approx(818.4)


def test_eleven_dies_build_d0_to_d10() -> None:
    stack = get_layer_stack(11)
    _assert_physical_facts_match_levels(stack)
    for die in range(11):
        assert f"D{die}_SUBSTRATE" in stack.layers
        for side in ("BOTTOM", "TOP"):
            for suffix in FACE_LEVEL_SUFFIXES:
                assert f"D{die}_{side}_{suffix}" in stack.layers
    for die in range(10):
        for suffix in ("INDIUM_BUMP", "UNDER_BUMP"):
            assert f"D{die}_D{die + 1}_{suffix}" in stack.layers
        assert f"D{die}_TO_D{die + 1}_GAP" in stack.layers
        assert f"D{die}_TOP_TSV" in stack.layers
        assert f"D{die + 1}_BOTTOM_TSV" in stack.layers
    assert "D11_SUBSTRATE" not in stack.layers
    assert "D0_BOTTOM_TSV" not in stack.layers
    assert "D10_TOP_TSV" not in stack.layers
    # D2+ reuse the nominal D0/D1 substrate and gap: one die every 508.2 um.
    for die in range(11):
        assert stack.layers[f"D{die}_SUBSTRATE"].zmin == pytest.approx(-500 + 508.2 * die)
    assert stack.layers["OUTER_VACUUM"].zmin == pytest.approx(10 * 508.2)
    for name in ("D0_TO_D1_GAP", "D9_TO_D10_GAP"):
        assert stack.layers[name].info["simulation_role"] == "solution_region"
    assert stack.layers["D5_TOP_M1"].info["host_void_semantic_id"] == "D5_TO_D6_GAP"
    assert stack.layers["D5_BOTTOM_M1"].info["host_void_semantic_id"] == "D4_TO_D5_GAP"


def test_face_metal_past_the_facing_substrate_is_an_error() -> None:
    with pytest.raises(
        ValueError,
        match="D0_TOP M2-M4 with spacings extend 8.2 um beyond its M1, "
        "past the D1_BOTTOM substrate face 8.1 um away",
    ):
        get_layer_stack(overrides={"D0_TOP_M2": {"thickness": 8.0}})
    with pytest.raises(ValueError, match="D1_BOTTOM M2-M4 .* past the D0_TOP substrate face"):
        get_layer_stack(overrides={"D1_BOTTOM_M4": {"spacing": 8.0}})
    # Binary-exact sizes: D0_TOP M2-M4 end exactly on the D1 bottom substrate
    # face, through the whole facing M1. Reaching it is allowed; passing it is not.
    reach = {
        "D0_TOP_M1": {"thickness": 0.125},
        "D1_BOTTOM_M1": {"thickness": 0.25},
        "D0_TOP_M2": {"thickness": 8.0},
        "D0_TOP_M3": {"thickness": 0.125},
        "D0_TOP_M4": {"thickness": 0.125},
    }
    touching = get_layer_stack(overrides=reach)
    assert _interval(touching, "D0_TOP_M4")[1] == touching.layers["D1_SUBSTRATE"].zmin == 8.375
    assert _interval(touching, "D1_BOTTOM_M1") == (8.125, 8.375)
    with pytest.raises(ValueError, match="past the D1_BOTTOM substrate face 8.25 um away"):
        get_layer_stack(overrides={**reach, "D0_TOP_M4": {"thickness": 0.25}})
    widened = get_layer_stack(
        overrides={
            "D0_TOP_M2": {"thickness": 8.0},
            "D0_TO_D1_GAP": {"metal_face_gap": 10.0},
        }
    )
    assert widened.layers["D0_D1_INDIUM_BUMP"].thickness == pytest.approx(10.0)
    # Outer faces and the single-die stack have no facing die to reach.
    get_layer_stack(overrides={"D1_TOP_M2": {"thickness": 20.0}})
    single = get_single_die_layer_stack(overrides={"D0_TOP_M2": {"thickness": 20.0}})
    assert _interval(single, "D0_TOP_M2") == pytest.approx((0.1, 20.1))
    _assert_physical_facts_match_levels(single)


def test_decimal_metal_ending_on_the_facing_substrate_is_allowed() -> None:
    # 3.2 + 0.1 + 0.1 sums to 3.4000000000000004 against a 3.3 + 0.1 limit; the
    # 3.3 um airbridge pier and deck also fit under that limit.
    reach = {
        "D0_TOP_M2": {"thickness": 3.2},
        "D0_TO_D1_GAP": {"metal_face_gap": 3.3},
    }
    stack = get_layer_stack(overrides=reach)
    assert _interval(stack, "D0_TOP_M4")[1] == pytest.approx(stack.layers["D1_SUBSTRATE"].zmin)
    with pytest.raises(ValueError, match="past the D1_BOTTOM substrate face 3.4 um away"):
        get_layer_stack(overrides={**reach, "D0_TOP_M2": {"thickness": 3.21}})


def test_airbridge_past_the_facing_substrate_is_an_error() -> None:
    # The airbridge pier (3 um) and deck (0.3 um) stand on M1 on every face.
    with pytest.raises(
        ValueError,
        match="D0_TOP airbridge pier and deck extend 3.3 um beyond its M1, "
        "past the D1_BOTTOM substrate face 1.1 um away",
    ):
        get_layer_stack(overrides={"D0_TO_D1_GAP": {"metal_face_gap": 1.0}})
    deck_top = get_layer_stack(overrides={"D0_TO_D1_GAP": {"metal_face_gap": 3.2}})
    assert _interval(deck_top, "D0_TOP_AIRBRIDGE")[1] == pytest.approx(
        deck_top.layers["D1_SUBSTRATE"].zmin
    )


@pytest.mark.parametrize(
    "overrides, message",
    [
        ({"D2_TOP_M2": {"thickness": 1.0}}, "cannot set level 'D2_TOP_M2'"),
        ({"D0_TOP_AIRBRIDGE": {"thickness": 1.0}}, "only accepts 0"),
        ({"D0_TOP_AIRBRIDGE_VIA": {"thickness": 0.0}}, "cannot set level"),
        ({"D0_TOP_M1": {"spacing": 1.0}}, "cannot set 'spacing'"),
        ({"D0_TOP_M1": {"thickness": 0.0}}, "greater than 0"),
        ({"D0_SUBSTRATE": {"thickness": 0.0}}, "greater than 0"),
        ({"D0_TOP_M2": {"thickness": 0.0}}, "mark D0_TOP_M2 absent but keep D0_TOP_M3"),
        ({"D0_TOP_M3": {"thickness": 0.0}}, "mark D0_TOP_M3 absent but keep D0_TOP_M4"),
        ({"D0_TOP_M4": {"thickness": 0.0, "spacing": 1.0}}, "spacing on an absent level"),
        ({"D0_TOP_M2": {"spacing": -0.1}}, "at least 0"),
        ({"D0_TO_D1_GAP": {"metal_face_gap": float("nan")}}, "finite"),
    ],
)
def test_invalid_overrides_are_errors(overrides, message) -> None:
    with pytest.raises(ValueError, match=message):
        get_layer_stack(overrides=overrides)


FACES = ("BOTTOM", "TOP")


def _stack_without_airbridges(stack):
    return {name for name in stack.layers if "AIRBRIDGE" not in name}


def test_absent_airbridge_is_left_out_and_lifts_the_gap_limit() -> None:
    absent = {f"D{die}_{side}_AIRBRIDGE": {"thickness": 0} for die in (0, 1) for side in FACES}
    stack = get_layer_stack(overrides={**absent, "D0_TO_D1_GAP": {"metal_face_gap": 1.0}})
    assert set(stack.layers) == _stack_without_airbridges(get_layer_stack())
    assert all(level.thickness > 0 for name, level in stack.layers.items() if "SIM" not in name)
    _assert_physical_facts_match_levels(stack)
    # One absent face is enough only if the facing face does not count either;
    # a face that keeps its airbridge still refuses a 1 um gap.
    one_face = {"D0_TOP_AIRBRIDGE": {"thickness": 0}, "D0_TO_D1_GAP": {"metal_face_gap": 1.0}}
    with pytest.raises(ValueError, match="D1_BOTTOM airbridge pier and deck extend 3.3 um"):
        get_layer_stack(overrides=one_face)
    # Metal that reaches the facing substrate is still refused.
    with pytest.raises(ValueError, match="D0_TOP M2-M4 with spacings extend 2.2 um"):
        get_layer_stack(
            overrides={
                **absent,
                "D0_TO_D1_GAP": {"metal_face_gap": 1.0},
                "D0_TOP_M2": {"thickness": 2.0},
            }
        )


def test_absent_upper_metals_do_not_count_toward_the_gap() -> None:
    gap = {"D0_TO_D1_GAP": {"metal_face_gap": 1.0}}
    absent_ab = {f"D{d}_{s}_AIRBRIDGE": {"thickness": 0} for d in (0, 1) for s in FACES}
    thick = {"D0_TOP_M2": {"thickness": 2.0}}
    no_m3_m4 = {"D0_TOP_M3": {"thickness": 0}, "D0_TOP_M4": {"thickness": 0}}
    with pytest.raises(ValueError, match="D0_TOP M2 with spacings extend 2 um"):
        get_layer_stack(overrides={**gap, **absent_ab, **thick, **no_m3_m4})
    # M3 and M4 absent: only M2 counts, and M2 stays under the facing face.
    thin = {"D0_TOP_M2": {"thickness": 0.5}, "D0_TOP_M3": {"thickness": 0}}
    stack = get_layer_stack(overrides={**gap, **absent_ab, **thin, "D0_TOP_M4": {"thickness": 0}})
    assert "D0_TOP_M3" not in stack.layers and "D0_TOP_M4" not in stack.layers
    assert _interval(stack, "D0_TOP_M2") == pytest.approx((0.1, 0.6))
    # Levels above an absent M4 or M3 sit where they sat before, and facts match.
    _assert_physical_facts_match_levels(stack)
    # The same face with M3 present is refused: M4 cannot hover without M3.
    with pytest.raises(ValueError, match="mark D0_TOP_M3 absent but keep D0_TOP_M4"):
        get_layer_stack(overrides={"D0_TOP_M3": {"thickness": 0}})


def test_absent_levels_leave_default_and_other_levels_unchanged() -> None:
    default = get_layer_stack()
    stack = get_layer_stack(
        overrides={"D1_TOP_M4": {"thickness": 0}, "D1_TOP_AIRBRIDGE": {"thickness": 0}}
    )
    removed = {"D1_TOP_M4", "D1_TOP_AIRBRIDGE", "D1_TOP_AIRBRIDGE_VIA"}
    assert set(stack.layers) == set(default.layers) - removed
    for name, level in stack.layers.items():
        assert (level.zmin, level.thickness) == (
            default.layers[name].zmin,
            default.layers[name].thickness,
        )
    assert get_layer_stack(overrides={}).layers.keys() == default.layers.keys()


def test_single_die_absent_airbridge_and_metals() -> None:
    stack = get_single_die_layer_stack(
        include_airbridges=True,
        overrides={"D0_TOP_AIRBRIDGE": {"thickness": 0}, "D0_TOP_M4": {"thickness": 0}},
    )
    assert set(stack.layers) == {
        "D0_SUBSTRATE",
        "D0_TOP_M1",
        "D0_TOP_M2",
        "D0_TOP_M3",
        "D0_TOP_SIM_BOUNDARY",
    }
    _assert_physical_facts_match_levels(stack)


def test_invalid_die_counts_and_single_die_overrides_are_errors() -> None:
    for dies in (1, 12, True, 2.0):
        with pytest.raises(ValueError, match="dies must be an integer from 2 to 11"):
            get_layer_stack(dies)
    with pytest.raises(TypeError, match="must be a number"):
        get_layer_stack(overrides={"D0_TOP_M2": {"thickness": True}})
    with pytest.raises(ValueError, match="cannot set level 'D0_BOTTOM_M2'"):
        get_single_die_layer_stack(overrides={"D0_BOTTOM_M2": {"thickness": 1.0}})
