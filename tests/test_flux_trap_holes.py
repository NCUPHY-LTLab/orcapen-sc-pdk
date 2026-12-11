"""Flux-trap holes (Issue #92): layers, M1 derivation, fill spec, fill cell and etch."""

import inspect
import math
import xml.etree.ElementTree as ET

import gdsfactory as gf
import pytest
from gdsfactory.technology.layer_stack import DerivedLayer, LogicalLayer
from geometry_checks import construction_report

from orcapen_sc_pdk import get_sample_functions
from orcapen_sc_pdk.cells import flux_trap_holes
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
        ),
    }
    stack = get_layer_stack(11)
    for face in FACES:
        records = stack.layers[f"{face}_M1"].info["flux_trap_hole_fill_spec"]["keepout_records"]
        assert records[1] == {
            "name": f"{face}_FLUX_TRAP_KEEPOUT",
            "layer": _pair(LAYER[f"{face}_FLUX_TRAP_KEEPOUT"]),
            "consumers": ("flux_trap_hole",),
        }
    bump_records = LAYER_STACK.layers["D0_D1_INDIUM_BUMP"].info["ground_bump_fill_spec"][
        "keepout_records"
    ]
    assert bump_records[0] == spec["keepout_records"][0]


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
        ({"hole_diameter": 0.0}, "hole_diameter must be finite and greater than 0"),
        ({"pitch": -10.0}, "pitch must be finite and greater than 0"),
        ({"row_pitch": math.inf}, "row_pitch must be finite"),
        ({"width": 100.0005}, "width must be a whole number of 2 nm"),
        ({"hole_diameter": 2.0004}, "hole_diameter must be a whole number of 1 nm"),
        ({"lattice_origin": (0.0, 0.0004)}, r"lattice_origin\[1\] must be a whole number of 1 nm"),
        ({"height": 100.001}, "height must be a whole number of 2 nm"),
        ({"lattice": "triangular", "pitch": 10.001}, "pitch must be a whole number of 2 nm"),
        ({"lattice": "hexagonal"}, "lattice must be 'square' or 'triangular'"),
        ({"pitch": 2.0}, "neighbouring holes 2 um apart would touch"),
        (
            {"lattice": "triangular", "pitch": 10.0, "row_pitch": 1.0, "hole_diameter": 5.1},
            "neighbouring holes 5.09902 um apart would touch",
        ),
    ],
)
def test_invalid_inputs_are_errors(settings, message) -> None:
    PDK.activate()
    with pytest.raises(ValueError, match=message):
        flux_trap_holes(**settings)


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
