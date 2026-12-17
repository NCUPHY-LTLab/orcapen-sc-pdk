"""Every length or position a cell draws directly is refused 0.4 nm off the 1 nm grid (R16, #117).

One table lists, for each cell, the parameters it checks with `require_on_grid`. A
default plus 0.0004 µm is off the grid, so each parameter is tested by that value; a
parameter whose default is `None` or a tuple names its value. The cells that carry
their own R16 tests (`interdigital_capacitor`, `kosen2024_flip_chip_xmon_qubit` and the
Purcell cell) are not repeated here. The parameters the table leaves out are listed
in `docs/contributing/input-checks.md` (R16).
"""

import importlib
import inspect
import pkgutil

import gdsfactory as gf
import pytest

import orcapen_sc_pdk
import orcapen_sc_pdk.cells as cells
from orcapen_sc_pdk.tech import LAYER

OFF = 0.0004


def _cell_functions() -> dict[str, object]:
    """Each cell function by name, from the modules under `orcapen_sc_pdk.cells`."""
    functions = {}
    for module_info in pkgutil.walk_packages(cells.__path__, "orcapen_sc_pdk.cells."):
        module = importlib.import_module(module_info.name)
        for name, function in inspect.getmembers(module, callable):
            if function.__module__ == module_info.name and not name.startswith("_"):
                functions[name] = function
    return functions


FUNCTIONS = _cell_functions()

# Parameters whose default plus OFF is the off-grid value.
DEFAULT_PLUS_OFF = {
    "taper": ("width1", "width2", "gap1", "gap2", "length"),
    "martinis2022_differential_ribbon_capacitor": ("a_um", "b_um", "ell_r_um"),
    "airbridge": ("bridge_span", "bridge_width", "via_size"),
    "dicing_edge": ("width",),
    "indium_bump": ("indium_bump_size", "under_bump_size"),
    "indium_ground": (
        "width",
        "height",
        "bump_gap",
        "margin",
        "indium_bump_size",
        "under_bump_size",
    ),
    "flux_trap_holes": ("width", "height", "hole_diameter", "pitch", "row_pitch"),
    "manhattan_style_junction": ("width", "length"),
    "cpw_handoff": (
        "length",
        "taper_length",
        "native_width",
        "native_gap",
        "route_width",
        "route_gap",
    ),
    "rounded_end_metal_segment": ("width", "length", "ground_mask_margin"),
    "rounded_rectangle": ("width", "height", "corner_radius"),
    "cpw_t_junction": ("trunk_length", "branch_length"),
    "n_trace_mtl_section": ("length",),
    "mtl_bend_coupling_section": ("coupled_length", "inter_trace_ground_width", "bend_radius"),
    "mtl_straight_bend_coupling_section": (
        "coupled_length",
        "inter_trace_ground_width",
        "bend_radius",
    ),
    "mtl_straight_bend_transition": (
        "straight_length",
        "inter_trace_ground_width",
        "bend_radius",
        "mtl_lead_length",
        "single_trace_lead_length",
    ),
    "mtl_bend_bend_transition": (
        "bend_radius",
        "inter_trace_ground_width",
        "mtl_lead_length",
        "single_trace_lead_length",
    ),
    "launcher": ("pad_width", "pad_length", "taper_length", "side_gap_height", "end_gap_width"),
    "resonator_hanger": ("coupling_length", "straight_length", "cpw_radius"),
    "resonator_meander": ("cpw_radius",),
    "resonator": (
        "coupling_length",
        "hanger_straight_length",
        "tail_straight_length",
        "tail_after_bend_length",
        "qubit_resonator_segment_gap",
        "qubit_resonator_segment_length",
        "cpw_radius",
    ),
    "disk_flip_chip_qubit": (
        "tc_width",
        "tc_cpw_width",
        "tc_cpw_gap",
        "tc_corner_radius",
        "ground_clearance_diameter",
        "ground_outer_half_extent",
        "junction_lead_width",
        "junction_width",
        "junction_length",
        "ro_cpw_width",
        "ro_cpw_gap",
        "xy_cpw_width",
        "xy_cpw_gap",
        "indium_bump_size",
        "under_bump_size",
    ),
    "resonator_with_indium_bumps": (
        "bump_field_padding",
        "indium_bump_size",
        "indium_bump_gap",
        "indium_margin",
        "indium_keepout_clearance",
        "under_bump_size",
    ),
    "small_airbridge_chip": (
        "chip_width",
        "chip_height",
        "launcher_spacing",
        "airbridge_pitch",
        "airbridge_span",
        "airbridge_width",
        "airbridge_via_size",
    ),
    "grounded_square_pad_qubit_coupon": (
        "pad_side_um",
        "gap_um",
        "die_side_um",
        "junction_width_um",
    ),
    "floating_square_pad_qubit": ("pad_side_um", "pad_gap_um", "junction_width_um"),
    "floating_square_pad_qubit_coupon": ("gap_um", "die_side_um"),
    "bus_coupled_floating_qubits_coupon": (
        "gap_um",
        "bus_length_um",
        "crossbar_gap_um",
        "ground_border_um",
        "die_height_um",
    ),
    "cpw_t_end": ("crossbar_length_um", "crossbar_width_um", "clearance_um"),
    "cpw_coupling_bus": ("length_um", "crossbar_length_um", "crossbar_width_um", "clearance_um"),
    "grounded_circular_pad_qubit_coupon": (
        "outer_radius_um",
        "inner_radius_um",
        "gap_um",
        "die_side_um",
        "junction_width_um",
    ),
    "straight_to_circular_strip": (
        "straight_length_um",
        "bend_radius_um",
        "strip_width_um",
        "die_side_um",
    ),
    "interpolation_spline_strip": ("strip_width_um", "die_side_um"),
    "bspline_strip": ("strip_width_um", "die_side_um"),
    "finite_ground_cpw_coupon": ("trace_length_um", "signal_width_um", "gap_um", "ground_width_um"),
    "tsv_ground_coupon": (
        "die_side_um",
        "bore_diameter_um",
        "wall_thickness_um",
        "landing_outer_radius_um",
    ),
    "tsv_grounded_square_pad_qubit": (
        "pad_side_um",
        "gap_um",
        "die_side_um",
        "junction_width_um",
        "bore_diameter_um",
        "wall_thickness_um",
        "tsv_offset_um",
    ),
    "tsv_grounded_cpw": (
        "width_um",
        "gap_um",
        "die_side_um",
        "bore_diameter_um",
        "wall_thickness_um",
        "tsv_offset_um",
    ),
    "tsv_ground_stitched_cpw": (
        "width_um",
        "gap_um",
        "die_side_um",
        "bore_diameter_um",
        "wall_thickness_um",
        "tsv_row_y_um",
    ),
    "tsv_concentric_signal_coupon": (
        "die_side_um",
        "bore_diameter_um",
        "wall_thickness_um",
        "signal_outer_radius_um",
        "gap_um",
        "ground_tsv_offset_um",
    ),
}

# Parameters whose default is None or a tuple, or that a cell reads only with a
# companion setting: the name in the error, then the settings that make it off-grid.
NAMED_VALUES = [
    ("dicing_edge", "size[0]", {"size": (10000.0 + OFF, 10000.0)}),
    ("dicing_edge", "size[1]", {"size": (10000.0, 10000.0 + OFF)}),
    ("flux_trap_holes", "lattice_origin[0]", {"lattice_origin": (OFF, 0.0)}),
    ("flux_trap_holes", "lattice_origin[1]", {"lattice_origin": (0.0, OFF)}),
    ("manhattan_style_junction", "cross_center[0]", {"cross_center": (4.0 + OFF, 4.0)}),
    ("manhattan_style_junction", "cross_center[1]", {"cross_center": (4.0, 4.0 + OFF)}),
    ("manhattan_style_junction", "sim_anchor_start[0]", {"sim_anchor_start": (-4.0 - OFF, 0.0)}),
    ("manhattan_style_junction", "sim_anchor_start[1]", {"sim_anchor_start": (-4.0, OFF)}),
    ("manhattan_style_junction", "sim_anchor_end[0]", {"sim_anchor_end": (OFF, -4.0)}),
    ("manhattan_style_junction", "sim_anchor_end[1]", {"sim_anchor_end": (0.0, -4.0 - OFF)}),
    (
        "rounded_rectangle",
        "ground_mask_margin",
        {"ground_mask_margin": 6.0 + OFF, "ground_mask_layer": LAYER.D0_TOP_GROUND_MASK},
    ),
    ("bend_circular", "radius", {"radius": 100.0 + OFF}),
    ("bend_circular", "width", {"width": 6.0 + OFF}),
    ("bend_euler", "radius", {"radius": 100.0 + OFF}),
    ("bend_euler", "width", {"width": 6.0 + OFF}),
    ("wire_corner", "width", {"width": 6.0 + OFF}),
    ("resonator", "hanger_radius", {"hanger_radius": 100.0 + OFF}),
    ("resonator", "meander_radius", {"meander_radius": 100.0 + OFF}),
    ("resonator", "tail_radius", {"tail_radius": 100.0 + OFF}),
    (
        "resonator",
        "qubit_resonator_segment_reference_point[0]",
        {"qubit_resonator_segment_reference_point": (OFF, 0.0)},
    ),
    (
        "resonator",
        "qubit_resonator_segment_reference_point[1]",
        {"qubit_resonator_segment_reference_point": (0.0, OFF)},
    ),
    ("disk_flip_chip_qubit", "tc_disk_gap[E]", {"tc_disk_gap_by_side": (("E", 60.0 + OFF),)}),
    *(
        (
            "disk_flip_chip_qubit",
            name,
            {
                "tc_outer_extension_start_radius": 350.0,
                "tc_outer_extension_width": 10.0,
                "tc_outer_extension_gap": 6.0,
                "tc_outer_extension_end_clearance": 20.0,
                name: value + OFF,
            },
        )
        for name, value in (
            ("tc_outer_extension_width", 10.0),
            ("tc_outer_extension_gap", 6.0),
            ("tc_outer_extension_end_clearance", 20.0),
        )
    ),
    ("tsv_ground_stitched_cpw", "tsv_x_um[1]", {"tsv_x_um": (-300.0, -100.0 + OFF, 100.0, 300.0)}),
]


def _default(function: object, name: str) -> float:
    return inspect.signature(function).parameters[name].default


CASES = [
    (cell, name, {name: _default(FUNCTIONS[cell], name) + OFF})
    for cell, names in DEFAULT_PLUS_OFF.items()
    for name in names
] + NAMED_VALUES


@pytest.mark.parametrize(("cell", "name", "settings"), CASES, ids=[f"{c}-{n}" for c, n, _ in CASES])
def test_an_off_grid_input_is_refused_by_name(cell: str, name: str, settings: dict) -> None:
    orcapen_sc_pdk.activate()
    message = f"^{name.replace('[', r'\[').replace(']', r'\]')} must be aligned to the active"
    with pytest.raises(ValueError, match=message):
        FUNCTIONS[cell](**settings)


@pytest.mark.parametrize("cell", sorted(DEFAULT_PLUS_OFF))
def test_the_default_build_is_on_the_grid_and_builds(cell: str) -> None:
    """The check refuses only the off-grid value, not the cell's own defaults."""
    orcapen_sc_pdk.activate()
    assert isinstance(FUNCTIONS[cell](), gf.Component)


def test_an_explicit_preset_disk_radius_builds_like_the_default() -> None:
    """`disk_radius` is not checked: its no-claw preset, 119.83949... µm, is off the grid."""
    from orcapen_sc_pdk.cells.layout.disk_qubit import FLOATING_PRESET_DISK_RADIUS_UM

    orcapen_sc_pdk.activate()
    default = FUNCTIONS["disk_flip_chip_qubit"](tc_grounded_sides=())
    explicit = FUNCTIONS["disk_flip_chip_qubit"](
        tc_grounded_sides=(), disk_radius=FLOATING_PRESET_DISK_RADIUS_UM
    )
    for layer in default.kcl.layer_infos():
        index = default.kcl.layout.layer(layer)
        a = gf.kdb.Region(default.begin_shapes_rec(index)).merged()
        b = gf.kdb.Region(explicit.begin_shapes_rec(index)).merged()
        assert (a ^ b).is_empty()
