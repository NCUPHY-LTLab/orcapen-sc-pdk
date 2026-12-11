"""Flux-trap holes (Issue #92): layers, M1 derivation, fill spec, fill cell and etch."""

import inspect
import math
import xml.etree.ElementTree as ET

import gdsfactory as gf
import pytest
from gdsfactory.technology.layer_stack import DerivedLayer, LogicalLayer
from geometry_checks import construction_report
from test_cell_main_blocks import test_main_block_has_the_fixed_form as check_fixed_main_block
from test_cell_main_blocks import (
    test_main_block_previews_in_a_fresh_process as check_main_block_previews,
)

from orcapen_sc_pdk import get_sample_functions
from orcapen_sc_pdk.cells import flux_trap_holes, ground_fill, indium_ground
from orcapen_sc_pdk.config import PATH
from orcapen_sc_pdk.helpers.layout import add_etch_for_component
from orcapen_sc_pdk.pdk import PDK
from orcapen_sc_pdk.tech import LAYER, LAYER_STACK, get_layer_stack, get_single_die_layer_stack

FACES = [f"D{die}_{side}" for die in range(11) for side in ("BOTTOM", "TOP")]
OUTER_FACES = {"D0_BOTTOM", "D10_TOP"}


def _pair(layer) -> tuple[int, int]:
    return (int(layer.layer), int(layer.datatype))


def _box(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def _region(x0, y0, x1, y1) -> gf.kdb.Region:
    return gf.kdb.Region(gf.kdb.DBox(x0, y0, x1, y1).to_itype(gf.kcl.dbu))


def _area_um2(region: gf.kdb.Region) -> float:
    return region.area() * gf.kcl.dbu**2


def _centers_um(component: gf.Component) -> list[tuple[float, float]]:
    return sorted(
        (round(inst.dcplx_trans.disp.x, 3), round(inst.dcplx_trans.disp.y, 3))
        for inst in component.insts
    )


# Layers


def test_every_face_has_hole_and_keepout_layers_on_code_44() -> None:
    for face in FACES:
        die, side = face.split("_")
        block = 2000 + 100 * int(die[1:]) + 50 * (side == "TOP")
        assert _pair(LAYER[f"{face}_FLUX_TRAP_HOLE"]) == (block + 44, 0)
        assert _pair(LAYER[f"{face}_FLUX_TRAP_KEEPOUT"]) == (block + 44, 1)


def test_klayout_lyp_lists_each_face_hole_and_keepout_in_its_die_group() -> None:
    root = ET.parse(PATH.lyp).getroot()
    groups = {
        group.findtext("name"): {member.findtext("name") for member in group.iter("group-members")}
        for group in root.findall("properties")
    }
    for face in FACES:
        die = face.split("_")[0]
        for suffix in ("FLUX_TRAP_HOLE", "FLUX_TRAP_KEEPOUT"):
            layer, datatype = _pair(LAYER[f"{face}_{suffix}"])
            assert f"{face}_{suffix} {layer}/{datatype}" in groups[die]


# M1 derivation


def _face_with_pad(face: str, holes: gf.Component | None) -> gf.Component:
    """A 200 µm M1 domain with a 20 µm pad, its 40 µm mask, the derived etch and ``holes``."""
    c = gf.Component()
    c.add_polygon(_box(-100, -100, 100, 100), layer=LAYER[f"{face}_M1_DOMAIN"])
    c.add_polygon(_box(-10, -10, 10, 10), layer=LAYER[f"{face}_M1_DRAW"])
    c.add_polygon(_box(-20, -20, 20, 20), layer=LAYER[f"{face}_GROUND_MASK"])
    if holes is not None:
        c << holes
    return add_etch_for_component(
        c,
        draw_layer=LAYER[f"{face}_M1_DRAW"],
        mask_layer=LAYER[f"{face}_GROUND_MASK"],
        etch_layer=LAYER[f"{face}_M1_ETCH"],
    )


@pytest.mark.parametrize("face", ["D0_BOTTOM", "D0_TOP", "D5_BOTTOM", "D10_TOP"])
def test_m1_is_empty_at_every_hole_and_drawn_metal_stays(face) -> None:
    PDK.activate()
    # No keepout: holes land in the cleared ring and on the pad, to show what each keeps.
    holes = flux_trap_holes(width=180, height=180, hole_layer=LAYER[f"{face}_FLUX_TRAP_HOLE"])
    chip = _face_with_pad(face, holes)
    m1 = get_layer_stack(11).layers[f"{face}_M1"].layer.get_shapes(chip)

    hole_region = chip.get_region(LAYER[f"{face}_FLUX_TRAP_HOLE"], merge=True)
    pad = _region(-10, -10, 10, 10)
    ground = _region(-100, -100, 100, 100) - _region(-20, -20, 20, 20)
    assert (m1 & (hole_region - pad)).is_empty()
    assert (m1 ^ (ground - hole_region + pad)).is_empty()
    # The pad keeps its metal under the hole at its center.
    assert not (hole_region & pad).is_empty()
    assert (pad - m1).is_empty()
    # Holes of another face leave this face's M1 untouched.
    other = "D1_TOP" if face != "D1_TOP" else "D0_TOP"
    other_holes = flux_trap_holes(
        width=180, height=180, hole_layer=LAYER[f"{other}_FLUX_TRAP_HOLE"]
    )
    m1_without = (
        get_layer_stack(11).layers[f"{face}_M1"].layer.get_shapes(_face_with_pad(face, other_holes))
    )
    assert (m1_without ^ (ground + pad)).is_empty()


def _m1_before_holes(face: str) -> DerivedLayer:
    """The 2.0.0 M1 region, DOMAIN - (ETCH - DRAW)."""
    return DerivedLayer(
        layer1=LogicalLayer(layer=LAYER[f"{face}_M1_DOMAIN"]),
        layer2=DerivedLayer(
            layer1=LogicalLayer(layer=LAYER[f"{face}_M1_ETCH"]),
            layer2=LogicalLayer(layer=LAYER[f"{face}_M1_DRAW"]),
            operation="not",
        ),
        operation="not",
    )


@pytest.mark.parametrize("sample", ["resonator_with_indium_bumps", "small_airbridge_chip"])
def test_m1_of_a_layout_without_holes_is_unchanged(sample) -> None:
    PDK.activate()
    factory = get_sample_functions()[f"orcapen_sc_pdk.samples.simulation_demos.{sample}"]
    chip = gf.Component()
    reference = chip << factory()
    box = reference.dbbox()
    for face in ("D0_TOP", "D1_BOTTOM"):
        chip.add_polygon(
            _box(box.left, box.bottom, box.right, box.top), layer=LAYER[f"{face}_M1_DOMAIN"]
        )
    for face in ("D0_TOP", "D1_BOTTOM"):
        assert chip.get_region(LAYER[f"{face}_FLUX_TRAP_HOLE"]).is_empty()
        after = LAYER_STACK.layers[f"{face}_M1"].layer.get_shapes(chip)
        before = _m1_before_holes(face).get_shapes(chip)
        assert not after.is_empty(), face
        assert (after ^ before).is_empty(), face


def test_m1_toward_another_die_names_its_hole_layer_for_scgsim() -> None:
    stack = get_layer_stack(11)
    for face in FACES:
        info = stack.layers[f"{face}_M1"].info
        hole_layer = _pair(LAYER[f"{face}_FLUX_TRAP_HOLE"])
        assert info["flux_trap_hole_fill_spec"]["hole_layer"] == hole_layer
        if face in OUTER_FACES:
            assert "geometry" not in info, face
            continue
        assert info["geometry"]["geometry_source"] == "die_face_minus_ground_mask"
        assert info["geometry"]["flux_trap_hole_layer"] == hole_layer
    single = get_single_die_layer_stack().layers["D0_TOP_M1"].info
    assert single["geometry"]["flux_trap_hole_layer"] == (2094, 0)


# Fill spec


def test_fill_spec_gives_hole_shape_lattice_and_keepout_classes() -> None:
    spec = LAYER_STACK.layers["D0_TOP_M1"].info["flux_trap_hole_fill_spec"]
    assert spec == {
        "schema_version": 1,
        "hole_layer": (2094, 0),
        "hole_shape": "circle",
        "hole_diameter_um": 2.0,
        "curve_sampling": "fabrication",
        "lattice": "square",
        "pitch_um": 10.0,
        "row_pitch_um": 10.0,
        "lattice_origin_um": (0.0, 0.0),
        "value_source": "preview_example",
        "keepout_records": (
            {
                "name": "DEVICE_KEEPOUT",
                "layer": (120, 0),
                "consumers": ("routing", "indium_ground_bump", "flux_trap_hole"),
            },
            {
                "name": "D0_TOP_FLUX_TRAP_KEEPOUT",
                "layer": (2094, 1),
                "consumers": ("flux_trap_hole",),
            },
            # Bumps come first: holes also keep out of the placed bumps, as drawn.
            {"name": "D0_D1_INDIUM_BUMP", "layer": (2085, 0), "consumers": ("flux_trap_hole",)},
            {"name": "D0_D1_UNDER_BUMP", "layer": (2085, 1), "consumers": ("flux_trap_hole",)},
        ),
    }
    bump_records = LAYER_STACK.layers["D0_D1_INDIUM_BUMP"].info["ground_bump_fill_spec"][
        "keepout_records"
    ]
    assert bump_records[0] == spec["keepout_records"][0]
    # INDIUM_GROUND_KEEPOUT marks where bumps must not go; it does not keep holes out.
    assert bump_records[2]["consumers"] == ("indium_ground_bump",)


def test_every_face_has_a_hole_spec_that_avoids_the_bumps_on_it() -> None:
    stack = get_layer_stack(11)
    for die in range(11):
        for side, lower in (("BOTTOM", die - 1), ("TOP", die)):
            face = f"D{die}_{side}"
            spec = stack.layers[f"{face}_M1"].info["flux_trap_hole_fill_spec"]
            names = [record["name"] for record in spec["keepout_records"]]
            expected = ["DEVICE_KEEPOUT", f"{face}_FLUX_TRAP_KEEPOUT"]
            if face not in OUTER_FACES:
                pair = f"D{lower}_D{lower + 1}"
                expected += [f"{pair}_INDIUM_BUMP", f"{pair}_UNDER_BUMP"]
            assert names == expected, face
            for record in spec["keepout_records"]:
                assert record["layer"] == _pair(LAYER[record["name"]])
                assert "flux_trap_hole" in record["consumers"]


def _develop_ground_bump_fill_spec(lower: int) -> dict:
    """Develop's ``_ground_bump_fill_spec`` before #92, rebuilt from its literal values."""
    half_body, half_contact = 20.0 / 2, 40.0 / 2
    pair = f"D{lower}_D{lower + 1}"
    return {
        "schema_version": 1,
        "body_layer": _pair(LAYER[f"{pair}_INDIUM_BUMP"]),
        "body_polygon_um": (
            (-half_body, -half_body),
            (half_body, -half_body),
            (half_body, half_body),
            (-half_body, half_body),
        ),
        "contact_layer": _pair(LAYER[f"{pair}_UNDER_BUMP"]),
        "contact_polygon_um": (
            (-half_contact, -half_contact),
            (half_contact, -half_contact),
            (half_contact, half_contact),
            (-half_contact, half_contact),
        ),
        "lattice_origin_um": (0.0, 0.0),
        "keepout_records": (
            {
                "name": "DEVICE_KEEPOUT",
                "layer": (120, 0),
                "consumers": ("routing", "indium_ground_bump"),
            },
            {"name": "ROUTING_KEEPOUT", "layer": (120, 1), "consumers": ("routing",)},
            {
                "name": f"{pair}_INDIUM_GROUND_KEEPOUT",
                "layer": _pair(LAYER[f"{pair}_INDIUM_GROUND_KEEPOUT"]),
                "consumers": ("indium_ground_bump",),
            },
        ),
    }


def test_shared_builder_keeps_the_bump_spec_of_develop() -> None:
    """The bump spec is develop's; DEVICE_KEEPOUT only adds the hole fill as a consumer."""
    stack = get_layer_stack(11)
    for lower in range(10):
        spec = stack.layers[f"D{lower}_D{lower + 1}_INDIUM_BUMP"].info["ground_bump_fill_spec"]
        expected = _develop_ground_bump_fill_spec(lower)
        device, routing, indium_ground = expected["keepout_records"]
        expected["keepout_records"] = (
            {**device, "consumers": (*device["consumers"], "flux_trap_hole")},
            routing,
            indium_ground,
        )
        assert spec == expected, lower


def test_fill_cell_defaults_are_the_fill_spec() -> None:
    spec = LAYER_STACK.layers["D0_TOP_M1"].info["flux_trap_hole_fill_spec"]
    defaults = {
        name: parameter.default
        for name, parameter in inspect.signature(flux_trap_holes).parameters.items()
    }
    assert defaults["hole_diameter"] == spec["hole_diameter_um"]
    assert defaults["lattice"] == spec["lattice"]
    assert defaults["pitch"] == spec["pitch_um"]
    assert defaults["row_pitch"] == spec["row_pitch_um"]
    assert defaults["lattice_origin"] == spec["lattice_origin_um"]
    assert _pair(defaults["hole_layer"]) == spec["hole_layer"]


# Fill cell


def test_zero_argument_preview_places_a_square_lattice_of_holes() -> None:
    PDK.activate()
    component = PDK.get_component("flux_trap_holes")
    sites = [(x, y) for x in range(-40, 41, 10) for y in range(-40, 41, 10)]
    assert _centers_um(component) == sorted((float(x), float(y)) for x, y in sites)
    assert component.dbbox() == gf.kdb.DBox(-41, -41, 41, 41)
    report = construction_report(component, conductors={(2094, 0): 81})
    assert set(report) == {(2094, 0)}
    assert not report[(2094, 0)].defects
    assert component.info["curve_sampling"]["points_per_circle"] == 256


@pytest.mark.parametrize(
    "keepout, holes",
    [
        ((1.0, -0.5, 3.0, 0.5), 0),  # touches the hole's bounding box along an edge
        ((1.0, 1.0, 3.0, 3.0), 0),  # touches it at a corner only
        ((-0.5, -0.5, 0.5, 0.5), 0),  # lies inside it
        ((1.001, -0.5, 3.0, 0.5), 1),  # 1 nm away
    ],
)
def test_a_site_whose_hole_box_touches_a_keepout_gets_no_hole(keepout, holes) -> None:
    PDK.activate()
    component = flux_trap_holes(width=10, height=10, keepout_region=_region(*keepout))
    assert len(component.insts) == holes


def test_a_hole_box_must_lie_inside_the_area() -> None:
    PDK.activate()
    assert len(flux_trap_holes(width=2, height=2).insts) == 1
    assert len(flux_trap_holes(width=1.998, height=2).insts) == 0


def test_lattice_origin_and_triangular_rows_move_the_sites() -> None:
    PDK.activate()
    shifted = flux_trap_holes(lattice_origin=(5.0, 5.0))
    assert _centers_um(shifted) == sorted(
        (float(x), float(y)) for x in range(-45, 46, 10) for y in range(-45, 46, 10)
    )
    triangular = flux_trap_holes(lattice="triangular", row_pitch=8.66)
    rows: dict[float, list[float]] = {}
    for x, y in _centers_um(triangular):
        rows.setdefault(y, []).append(x)
    assert sorted(rows) == [round(8.66 * row, 3) for row in range(-5, 6)]
    for row in range(-5, 6):
        expected = range(-45, 46, 10) if row % 2 else range(-40, 41, 10)
        assert rows[round(8.66 * row, 3)] == [float(x) for x in expected]


@pytest.mark.parametrize(
    "settings, message",
    [
        ({"hole_diameter": 0.0}, "hole_diameter must be finite and positive"),
        ({"pitch": -10.0}, "pitch must be finite and positive"),
        ({"row_pitch": math.inf}, "row_pitch must be finite"),
        ({"width": 100.0005}, "width must be aligned to the active manufacturing grid"),
        (
            {"hole_diameter": 2.0004},
            "hole_diameter must be aligned to the active manufacturing grid",
        ),
        (
            {"lattice_origin": (0.0, 0.0004)},
            r"lattice_origin\[1\] must be aligned to the active manufacturing grid",
        ),
        ({"width": 100.001}, "width must be a whole number of 2 nm"),
        ({"height": 100.001}, "height must be a whole number of 2 nm"),
        ({"lattice": "triangular", "pitch": 10.001}, "pitch must be a whole number of 2 nm"),
        ({"lattice": "hexagonal"}, "lattice must be 'square' or 'triangular'"),
        ({"pitch": 2.0}, "neighbouring holes 2 um apart would touch"),
        (
            {"lattice": "triangular", "pitch": 10.0, "row_pitch": 3.0, "hole_diameter": 5.9},
            "neighbouring holes 5.83095 um apart would touch",
        ),
        # Rows two apart share x on a triangular lattice: (0, 0) and (0, 2) are 2 um apart.
        (
            {"lattice": "triangular", "pitch": 10.0, "row_pitch": 1.0, "hole_diameter": 3.0},
            "neighbouring holes 2 um apart would touch",
        ),
        # Nominally 1 nm apart, but each 2.003 um hole spans 2.004 um once its
        # vertices snap to the grid: along a row, and two triangular rows apart.
        (
            {"hole_diameter": 2.003, "pitch": 2.004},
            r"come closer than 1 nm to the hole at \(2.004, 0\) um",
        ),
        (
            {"lattice": "triangular", "pitch": 10.0, "row_pitch": 1.002, "hole_diameter": 2.003},
            r"come closer than 1 nm to the hole at \(0, 2.004\) um",
        ),
    ],
)
def test_invalid_inputs_are_errors(settings, message) -> None:
    PDK.activate()
    with pytest.raises(ValueError, match=message):
        flux_trap_holes(**settings)


def test_holes_one_nm_apart_after_snapping_are_accepted_and_separate() -> None:
    PDK.activate()
    component = flux_trap_holes(width=40, height=40, hole_diameter=2.003, pitch=2.005)
    holes = component.get_region(LAYER.D0_TOP_FLUX_TRAP_HOLE, merge=True)
    assert holes.count() == len(component.insts) > 0


def test_accepted_triangular_holes_stay_apart() -> None:
    """Two rows apart is the closest pair here (3.2 um), just wider than a hole."""
    PDK.activate()
    component = flux_trap_holes(
        width=40, height=40, lattice="triangular", pitch=10.0, row_pitch=1.6, hole_diameter=3.0
    )
    holes = component.get_region(LAYER.D0_TOP_FLUX_TRAP_HOLE, merge=True)
    assert holes.count() == len(component.insts) > 0


# Ground fill: indium ground bumps first, then holes in the room left

BUMP_LAYERS = (LAYER.D0_D1_INDIUM_BUMP, LAYER.D0_D1_UNDER_BUMP)


def _develop_bump_centers(width: float, height: float) -> list[tuple[float, float]]:
    """Bump sites of develop's default indium_ground: a centered grid at an 80 µm pitch."""
    footprint, pitch, margin = 40.0, 80.0, 90.0
    columns = math.floor((width - 2 * margin - footprint) / pitch) + 1
    rows = math.floor((height - 2 * margin - footprint) / pitch) + 1
    return sorted(
        (-(columns - 1) * pitch / 2 + column * pitch, -(rows - 1) * pitch / 2 + row * pitch)
        for column in range(columns)
        for row in range(rows)
    )


def _bump_centers(component: gf.Component) -> list[tuple[float, float]]:
    bodies = component.get_region(LAYER.D0_D1_INDIUM_BUMP, merge=True)
    return sorted(
        (round(box.center().x * gf.kcl.dbu, 3), round(box.center().y * gf.kcl.dbu, 3))
        for box in (polygon.bbox() for polygon in bodies.each())
    )


def _same_on(layers, first: gf.Component, second: gf.Component) -> bool:
    return all(
        (first.get_region(layer, merge=True) ^ second.get_region(layer, merge=True)).is_empty()
        for layer in layers
    )


@pytest.mark.parametrize("include_holes", [False, True])
def test_ground_fill_places_the_bumps_of_develop(include_holes) -> None:
    PDK.activate()
    fill = ground_fill(include_flux_trap_holes=include_holes)
    assert _bump_centers(fill) == _develop_bump_centers(400, 400)
    assert _same_on(BUMP_LAYERS, fill, indium_ground(width=400, height=400))
    keepout = _region(-30, -30, 30, 30)
    with_keepout = ground_fill(include_flux_trap_holes=include_holes, bump_keepout_region=keepout)
    expected = indium_ground(width=400, height=400, keepout_region=keepout)
    assert _same_on(BUMP_LAYERS, with_keepout, expected)
    assert (0.0, 0.0) not in _bump_centers(with_keepout)


def test_ground_fill_holes_take_only_the_room_the_bumps_leave() -> None:
    PDK.activate()
    fill = PDK.get_component("ground_fill")
    holes = fill.get_region(LAYER.D0_TOP_FLUX_TRAP_HOLE, merge=True)
    placed = fill.get_region(BUMP_LAYERS[0], merge=True) + fill.get_region(BUMP_LAYERS[1])
    assert holes.count() == 1296
    assert holes.interacting(placed.merged()).is_empty()
    alone = flux_trap_holes(width=400, height=400, keepout_region=placed.merged())
    assert _same_on([LAYER.D0_TOP_FLUX_TRAP_HOLE], fill, alone)
    report = construction_report(fill, conductors={(2094, 0): 1296, (2085, 0): 9, (2085, 1): 9})
    assert all(not layer_report.defects for layer_report in report.values())


def test_ground_fill_holes_fill_a_bump_keepout_unless_their_own_keepout_covers_it() -> None:
    PDK.activate()
    center = _region(-30, -30, 30, 30)
    freed = ground_fill(bump_keepout_region=center)
    assert not (freed.get_region(LAYER.D0_TOP_FLUX_TRAP_HOLE) & center).is_empty()
    kept_clear = ground_fill(bump_keepout_region=center, hole_keepout_region=center)
    assert kept_clear.get_region(LAYER.D0_TOP_FLUX_TRAP_HOLE).interacting(center).is_empty()
    assert _same_on(BUMP_LAYERS, freed, kept_clear)


def test_ground_fill_turns_each_fill_off_on_its_own() -> None:
    PDK.activate()
    bumps_only = ground_fill(include_flux_trap_holes=False)
    assert bumps_only.get_region(LAYER.D0_TOP_FLUX_TRAP_HOLE).is_empty()
    holes_only = ground_fill(include_indium_bumps=False)
    assert all(holes_only.get_region(layer).is_empty() for layer in BUMP_LAYERS)
    assert _same_on(
        [LAYER.D0_TOP_FLUX_TRAP_HOLE], holes_only, flux_trap_holes(width=400, height=400)
    )
    neither = ground_fill(include_indium_bumps=False, include_flux_trap_holes=False)
    assert not neither.insts


# Cell modules end in the fixed __main__ block (H5)


@pytest.mark.parametrize(
    "module_name",
    ["orcapen_sc_pdk.cells.layout.flux_trap", "orcapen_sc_pdk.cells.layout.ground_fill"],
)
def test_main_block_is_the_fixed_one_and_previews(module_name, tmp_path) -> None:
    """Layout-only cells: no component_semantics, so no Simulation DRC run here."""
    check_fixed_main_block(module_name)
    check_main_block_previews(module_name, tmp_path)


# Fabrication etch


def _pad_with_holes() -> gf.Component:
    c = gf.Component()
    c.add_polygon(_box(-10, -10, 10, 10), layer=LAYER.D0_TOP_M1_DRAW)
    c.add_polygon(_box(-20, -20, 20, 20), layer=LAYER.D0_TOP_GROUND_MASK)
    c << flux_trap_holes(width=60, height=60)
    return c


def test_etch_holds_the_holes_only_when_asked() -> None:
    PDK.activate()
    c = _pad_with_holes()
    draw = c.get_region(LAYER.D0_TOP_M1_DRAW, merge=True)
    mask = c.get_region(LAYER.D0_TOP_GROUND_MASK, merge=True)
    holes = c.get_region(LAYER.D0_TOP_FLUX_TRAP_HOLE, merge=True)

    plain = add_etch_for_component(c).get_region(LAYER.D0_TOP_M1_ETCH, merge=True)
    assert (plain ^ (mask - draw)).is_empty()

    with_holes = add_etch_for_component(c, hole_layer=LAYER.D0_TOP_FLUX_TRAP_HOLE)
    etch = with_holes.get_region(LAYER.D0_TOP_M1_ETCH, merge=True)
    assert (etch ^ ((mask + holes).merged() - draw)).is_empty()
    assert _area_um2(etch) > _area_um2(plain)


def test_etch_derived_and_mask_derived_metal_agree_with_holes() -> None:
    """R13 with holes: DOMAIN - (ETCH - DRAW) equals plane - (MASK | HOLES) + DRAW."""
    PDK.activate()
    c = _pad_with_holes()
    c.add_polygon(_box(-30, -30, 30, 30), layer=LAYER.D0_TOP_M1_DOMAIN)
    chip = add_etch_for_component(c, hole_layer=LAYER.D0_TOP_FLUX_TRAP_HOLE)
    plane = _region(-30, -30, 30, 30)
    draw = chip.get_region(LAYER.D0_TOP_M1_DRAW, merge=True)
    mask = chip.get_region(LAYER.D0_TOP_GROUND_MASK, merge=True)
    holes = chip.get_region(LAYER.D0_TOP_FLUX_TRAP_HOLE, merge=True)
    from_mask = (plane - (mask + holes)) + draw
    from_stack = LAYER_STACK.layers["D0_TOP_M1"].layer.get_shapes(chip)
    assert (from_stack ^ from_mask).is_empty()
