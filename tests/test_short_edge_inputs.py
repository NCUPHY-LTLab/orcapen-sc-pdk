"""No input draws an edge under the 2 DBU floor: it is refused, or drawn with fewer points (#117).

The floor is #62's mechanical one: nothing narrower than 2 grid steps (2 nm) is a
drawn feature. A size a cell draws directly is refused below it at the input, by
the shared `check_finite_positive(name, value, drawn=True)`. A curve is sampled
with chords of at least 2√2 grid steps (`curve_sampling.circle_segments`), so a
small radius is drawn with fewer points instead of 1 nm edges, and a bend too
tight for its cross-section is refused.
"""

import gdsfactory as gf
import pytest
from geometry_checks import MIN_EDGE_DBU, construction_report

import orcapen_sc_pdk

# Each cell with the parameters that set a drawn size directly. A parameter that
# may be 0, such as a lead or a corner radius, draws nothing at 0 and is checked
# only above it.
DRAWN_SIZES = {
    "taper": ("width1", "width2", "gap1", "gap2", "length"),
    "martinis2022_differential_ribbon_capacitor": ("a_um", "b_um", "ell_r_um"),
    "airbridge": ("bridge_span", "bridge_width", "via_size"),
    "dicing_edge": ("width",),
    "indium_bump": ("indium_bump_size", "under_bump_size"),
    "indium_ground": ("width", "height", "bump_gap", "indium_bump_size", "under_bump_size"),
    "flux_trap_holes": ("width", "height", "hole_diameter", "pitch", "row_pitch"),
    "manhattan_style_junction": ("width", "length"),
    "cpw_handoff": ("length", "route_width", "route_gap", "taper_length"),
    "rounded_end_metal_segment": ("width", "length", "ground_mask_margin"),
    "rounded_rectangle": ("width", "height", "corner_radius"),
    "interdigital_capacitor": (
        "finger_length",
        "finger_gap",
        "finger_width",
        "taper_length",
        "terminal_extension_length_um",
        "capacitor_ground_gap",
        "corner_radius_um",
    ),
    "kosen2024_flip_chip_xmon_qubit": (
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
    ),
    "disk_flip_chip_qubit": (
        "disk_radius",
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
    "cpw_t_junction": ("trunk_length", "branch_length"),
    "n_trace_mtl_section": ("length",),
    "mtl_straight_bend_coupling_section": ("coupled_length", "inter_trace_ground_width"),
    "mtl_bend_coupling_section": ("coupled_length", "inter_trace_ground_width"),
    "mtl_straight_bend_transition": (
        "straight_length",
        "inter_trace_ground_width",
        "mtl_lead_length",
        "single_trace_lead_length",
    ),
    "mtl_bend_bend_transition": (
        "inter_trace_ground_width",
        "mtl_lead_length",
        "single_trace_lead_length",
    ),
    "launcher": ("pad_length", "taper_length", "side_gap_height", "end_gap_width"),
    "resonator_hanger": ("coupling_length", "straight_length"),
    "resonator": (
        "tail_straight_length",
        "tail_after_bend_length",
        "qubit_resonator_segment_gap",
        "qubit_resonator_segment_length",
    ),
}


@pytest.mark.parametrize(
    ("cell", "name"),
    [(cell, name) for cell, names in DRAWN_SIZES.items() for name in names],
)
def test_a_drawn_size_of_one_grid_step_is_refused_by_name(cell: str, name: str) -> None:
    orcapen_sc_pdk.activate()
    with pytest.raises(ValueError, match=f"^{name} must be at least 0.002 um \\(2 grid steps\\)"):
        gf.get_component(cell, **{name: 0.001})


def test_the_disk_qubits_claw_gap_is_a_drawn_size() -> None:
    orcapen_sc_pdk.activate()
    with pytest.raises(ValueError, match="^tc_disk_gap\\[N\\] must be at least 0.002 um"):
        gf.get_component("disk_flip_chip_qubit", tc_disk_gap_by_side=(("N", 0.001),))


@pytest.mark.parametrize(("difference", "refused"), [(0.001, True), (0.002, False)])
def test_the_kosen_ground_strip_beside_each_electrode_is_a_drawn_width(
    difference: float, refused: bool
) -> None:
    """Past qubit_gap the difference is a ground strip between two clearances."""
    orcapen_sc_pdk.activate()
    settings = {"qubit_gap": 20.0, "coupling_electrode_to_qubit_distance": 20.0 + difference}
    if refused:
        message = "^coupling_electrode_to_qubit_distance - qubit_gap must be at least 0.002 um"
        with pytest.raises(ValueError, match=message):
            gf.get_component("kosen2024_flip_chip_xmon_qubit", **settings)
    else:
        gf.get_component("kosen2024_flip_chip_xmon_qubit", **settings)


# Radii that drew edges under 2 DBU at the fabrication sampling before #117: the
# disk qubit's claw corners (1 and 1.4 DBU), the Kosen arm heads at 0.17 µm (1.4
# DBU) and the IDC fillets at 0.05 µm (1 DBU); the others are the same curves
# smaller still.
SMALL_RADII = {
    "disk_flip_chip_qubit, tc_corner_radius=0.05": (
        "disk_flip_chip_qubit",
        {"tc_corner_radius": 0.05},
    ),
    "disk_flip_chip_qubit, tc_corner_radius=0.08": (
        "disk_flip_chip_qubit",
        {"tc_corner_radius": 0.08},
    ),
    "kosen, junction_arm_width=0.17": (
        "kosen2024_flip_chip_xmon_qubit",
        {"junction_arm_width": 0.17},
    ),
    "kosen, junction_arm_width=0.02": (
        "kosen2024_flip_chip_xmon_qubit",
        {"junction_arm_width": 0.02},
    ),
    "interdigital_capacitor, corner_radius_um=0.05": (
        "interdigital_capacitor",
        {"corner_radius_um": 0.05},
    ),
    "rounded_rectangle, corner_radius=0.01": ("rounded_rectangle", {"corner_radius": 0.01}),
    "rounded_end_metal_segment, width=0.01": ("rounded_end_metal_segment", {"width": 0.01}),
    "flux_trap_holes, hole_diameter=0.01": ("flux_trap_holes", {"hole_diameter": 0.01}),
    "mtl_bend_bend_transition, bend_radius=13.7": (
        "mtl_bend_bend_transition",
        {"bend_radius": 13.7},
    ),
}


@pytest.mark.parametrize("build", SMALL_RADII)
def test_a_small_radius_draws_no_edge_under_the_floor(build: str) -> None:
    orcapen_sc_pdk.activate()
    cell, settings = SMALL_RADII[build]
    component = gf.get_component(cell, curve_sampling="fabrication", **settings)
    for layer, report in construction_report(component).items():
        assert report.min_edge_dbu >= MIN_EDGE_DBU, (layer, report.defects)
        assert not report.defects, (layer, report.defects)


# cpw_6_7_6 reaches 9.5 µm from its centre line, and an Euler bend's tightest
# radius is 0.706 of its effective one: at 10 µm the inner edge folds past the
# centre of curvature, at 13.6 µm its chords are under the floor. Before #117 the
# MTL transitions drew 1 nm edges and spikes there.
@pytest.mark.parametrize("bend_radius", [10.0, 13.6])
@pytest.mark.parametrize("cell", ["mtl_bend_bend_transition", "mtl_straight_bend_transition"])
def test_an_mtl_bend_too_tight_for_its_cross_section_is_refused(
    cell: str, bend_radius: float
) -> None:
    orcapen_sc_pdk.activate()
    with pytest.raises(ValueError, match="is too tight for cross-section 'cpw_6_7_6'"):
        gf.get_component(cell, bend_radius=bend_radius)
