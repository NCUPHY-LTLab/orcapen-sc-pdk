"""PDK construction and activation.

Run this file to write the KLayout layer properties (.lyp) generated from
`layers.yaml`:

    uv run python orcapen_sc_pdk/pdk.py [OUTPUT.lyp]
"""

import argparse
from functools import lru_cache
from pathlib import Path

from gdsfactory.pdk import Pdk

from orcapen_sc_pdk import tech
from orcapen_sc_pdk.cells import (
    airbridge,
    bend_circular,
    bend_euler,
    bspline_strip,
    bus_coupled_floating_qubits_coupon,
    capacitive_coupling_intrinsic_individual_purcell_filter_readout_resonators,
    cpw_airbridge_coupon,
    cpw_coupling_bus,
    cpw_handoff,
    cpw_meander_airbridge_lumped_coupon,
    cpw_meander_airbridge_wave_coupon,
    cpw_t_end,
    cpw_t_junction,
    dicing_edge,
    disk_flip_chip_qubit,
    finite_ground_cpw_coupon,
    flip_chip_pad_coupon,
    floating_square_pad_qubit,
    floating_square_pad_qubit_coupon,
    flux_trap_holes,
    ground_fill,
    grounded_circular_pad_qubit_coupon,
    grounded_square_pad_qubit_coupon,
    indium_bump,
    indium_ground,
    interdigital_capacitor,
    interpolation_spline_strip,
    kosen2024_flip_chip_xmon_qubit,
    launcher,
    manhattan_style_junction,
    martinis2022_differential_ribbon_capacitor,
    mtl_bend_bend_transition,
    mtl_bend_coupling_section,
    mtl_straight_bend_coupling_section,
    mtl_straight_bend_transition,
    n_trace_mtl_section,
    resonator,
    resonator_hanger,
    resonator_meander,
    rounded_end_metal_segment,
    rounded_rectangle,
    straight_to_circular_strip,
    taper,
    tsv_concentric_signal_coupon,
    tsv_ground_stitched_cpw,
    wire_corner,
)
from orcapen_sc_pdk.config import PATH
from orcapen_sc_pdk.ports import register_sim_port_types
from orcapen_sc_pdk.tech import (
    coplanar_waveguide,
    coupled_cpw_w7_s6_d3,
    cpw,
    cpw_2dot7_4_2dot7,
    cpw_6_7_6,
    cpw_6_10_6,
    cpw_15_5_15,
    etch,
    etch_only,
    josephson_junction_cross_section_narrow,
    josephson_junction_cross_section_wide,
    launcher_cross_section_big,
    microstrip,
    n_trace_coplanar_waveguide,
    strip,
    strip_metal,
)

_cells = {
    "indium_bump": indium_bump,
    "airbridge": airbridge,
    "indium_ground": indium_ground,
    "flux_trap_holes": flux_trap_holes,
    "ground_fill": ground_fill,
    "resonator": resonator,
    "resonator_hanger": resonator_hanger,
    "resonator_meander": resonator_meander,
    "taper": taper,
    "bend_circular": bend_circular,
    "bend_euler": bend_euler,
    "cpw_t_junction": cpw_t_junction,
    "capacitive_coupling_intrinsic_individual_purcell_filter_readout_resonators": (
        capacitive_coupling_intrinsic_individual_purcell_filter_readout_resonators
    ),
    "n_trace_mtl_section": n_trace_mtl_section,
    "mtl_bend_coupling_section": mtl_bend_coupling_section,
    "mtl_straight_bend_coupling_section": mtl_straight_bend_coupling_section,
    "mtl_straight_bend_transition": mtl_straight_bend_transition,
    "mtl_bend_bend_transition": mtl_bend_bend_transition,
    "dicing_edge": dicing_edge,
    "interdigital_capacitor": interdigital_capacitor,
    "kosen2024_flip_chip_xmon_qubit": kosen2024_flip_chip_xmon_qubit,
    "disk_flip_chip_qubit": disk_flip_chip_qubit,
    "floating_square_pad_qubit": floating_square_pad_qubit,
    "cpw_coupling_bus": cpw_coupling_bus,
    "cpw_t_end": cpw_t_end,
    "launcher": launcher,
    "manhattan_style_junction": manhattan_style_junction,
    "martinis2022_differential_ribbon_capacitor": martinis2022_differential_ribbon_capacitor,
    "cpw_handoff": cpw_handoff,
    "rounded_end_metal_segment": rounded_end_metal_segment,
    "rounded_rectangle": rounded_rectangle,
    "wire_corner": wire_corner,
    "grounded_square_pad_qubit_coupon": grounded_square_pad_qubit_coupon,
    "grounded_circular_pad_qubit_coupon": grounded_circular_pad_qubit_coupon,
    "straight_to_circular_strip": straight_to_circular_strip,
    "interpolation_spline_strip": interpolation_spline_strip,
    "bspline_strip": bspline_strip,
    "flip_chip_pad_coupon": flip_chip_pad_coupon,
    "floating_square_pad_qubit_coupon": floating_square_pad_qubit_coupon,
    "bus_coupled_floating_qubits_coupon": bus_coupled_floating_qubits_coupon,
    "cpw_airbridge_coupon": cpw_airbridge_coupon,
    "cpw_meander_airbridge_lumped_coupon": cpw_meander_airbridge_lumped_coupon,
    "cpw_meander_airbridge_wave_coupon": cpw_meander_airbridge_wave_coupon,
    "finite_ground_cpw_coupon": finite_ground_cpw_coupon,
    "tsv_concentric_signal_coupon": tsv_concentric_signal_coupon,
    "tsv_ground_stitched_cpw": tsv_ground_stitched_cpw,
}

_cross_sections = {
    "coplanar_waveguide": coplanar_waveguide,
    "coupled_cpw_w7_s6_d3": coupled_cpw_w7_s6_d3,
    "cpw": cpw,
    "cpw_2dot7_4_2dot7": cpw_2dot7_4_2dot7,
    "cpw_6_7_6": cpw_6_7_6,
    "cpw_6_10_6": cpw_6_10_6,
    "cpw_15_5_15": cpw_15_5_15,
    "n_trace_coplanar_waveguide": n_trace_coplanar_waveguide,
    "etch": etch,
    "etch_only": etch_only,
    "josephson_junction_cross_section_narrow": josephson_junction_cross_section_narrow,
    "josephson_junction_cross_section_wide": josephson_junction_cross_section_wide,
    "launcher_cross_section_big": launcher_cross_section_big,
    "microstrip": microstrip,
    "strip": strip,
    "strip_metal": strip_metal,
}


@lru_cache
def get_pdk() -> Pdk:
    """Return the open superconducting quantum/RF PDK."""

    register_sim_port_types()
    return Pdk(
        name="orcapen_sc_pdk",
        cells=_cells,
        cross_sections=_cross_sections,
        layers=tech.LAYER,
        layer_stack=tech.LAYER_STACK,
        layer_views=tech.LAYER_VIEWS,
        connectivity=tech.LAYER_CONNECTIVITY,
        routing_strategies=tech.routing_strategies,
    )


PDK = get_pdk()


def activate() -> Pdk:
    """Activate the open PDK and return it."""

    PDK.activate()
    return PDK


def write_layer_properties(path: Path = PATH.lyp) -> Path:
    """Write the KLayout layer properties generated from `layers.yaml`.

    The default path is the bundled `klayout/layers.lyp` that `tech.lyt` loads.
    """

    return tech.LAYER_VIEWS.to_lyp(path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Write the OrcaPen KLayout .lyp file.")
    parser.add_argument("output", nargs="?", type=Path, default=PATH.lyp)
    print(f"Wrote {write_layer_properties(parser.parse_args().output)}")
