"""Public technology definitions for the OrcaPen superconducting PDK."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from functools import partial, wraps
from math import isfinite
from typing import Any

import gdsfactory as gf
from doroutes.bundles import add_bundle_astar
from gdsfactory.cross_section import CrossSection
from gdsfactory.technology import DerivedLayer, LayerLevel, LayerMap, LayerStack, LayerViews
from gdsfactory.technology.layer_stack import LogicalLayer
from gdsfactory.typings import ConnectivitySpec, Layer, LayerSpec

from orcapen_sc_pdk.config import PATH
from orcapen_sc_pdk.materials import (
    get_material_alias_records,
    get_material_records,
)

nm = 1e-3


class LayerMapOrpenSCPDK(LayerMap):
    """Die and face aware public layer map for dies D0 to D10.

    A per-die pair is ``(2000 + 100 * n + 50 * [TOP] + code, datatype)`` for
    die ``n``; the datatype selects the sub-function. Codes: M1-M4 1-4 (0 DRAW,
    1 ETCH), AB 10 (0 DRAW, 1 VIA), JJ 20, TSV 30, bump toward the next die 35
    (TOP block only: 0 INDIUM_BUMP, 1 UNDER_BUMP, 2 INDIUM_GROUND_KEEPOUT),
    ALN 40, flux trap 44 (0 FLUX_TRAP_HOLE, 1 FLUX_TRAP_KEEPOUT), GROUND_MASK
    45, M1_DOMAIN 46, SIM_BOUNDARY 47, and 48 for the
    die's SUBSTRATE_AREA (BOTTOM block) or the gap to the next die (TOP block).
    Global layers keep their 1.x pairs.

    Layer names intentionally describe process semantics only. Real private
    qubit, resonator, and chip assemblies should live in layout packs.
    """

    # D0: BOTTOM block 2000, TOP block 2050.
    D0_BOTTOM_M1_DRAW: Layer = (2001, 0)
    D0_BOTTOM_M1_ETCH: Layer = (2001, 1)
    D0_BOTTOM_M2_DRAW: Layer = (2002, 0)
    D0_BOTTOM_M2_ETCH: Layer = (2002, 1)
    D0_BOTTOM_M3_DRAW: Layer = (2003, 0)
    D0_BOTTOM_M3_ETCH: Layer = (2003, 1)
    D0_BOTTOM_M4_DRAW: Layer = (2004, 0)
    D0_BOTTOM_M4_ETCH: Layer = (2004, 1)
    D0_BOTTOM_AB_DRAW: Layer = (2010, 0)
    D0_BOTTOM_AB_VIA: Layer = (2010, 1)
    D0_BOTTOM_JJ_DRAW: Layer = (2020, 0)
    D0_BOTTOM_TSV: Layer = (2030, 0)
    D0_BOTTOM_ALN: Layer = (2040, 0)
    D0_BOTTOM_FLUX_TRAP_HOLE: Layer = (2044, 0)
    D0_BOTTOM_FLUX_TRAP_KEEPOUT: Layer = (2044, 1)
    D0_BOTTOM_GROUND_MASK: Layer = (2045, 0)
    D0_BOTTOM_M1_DOMAIN: Layer = (2046, 0)
    D0_BOTTOM_SIM_BOUNDARY: Layer = (2047, 0)
    D0_SUBSTRATE_AREA: Layer = (2048, 0)
    D0_TOP_M1_DRAW: Layer = (2051, 0)
    D0_TOP_M1_ETCH: Layer = (2051, 1)
    D0_TOP_M2_DRAW: Layer = (2052, 0)
    D0_TOP_M2_ETCH: Layer = (2052, 1)
    D0_TOP_M3_DRAW: Layer = (2053, 0)
    D0_TOP_M3_ETCH: Layer = (2053, 1)
    D0_TOP_M4_DRAW: Layer = (2054, 0)
    D0_TOP_M4_ETCH: Layer = (2054, 1)
    D0_TOP_AB_DRAW: Layer = (2060, 0)
    D0_TOP_AB_VIA: Layer = (2060, 1)
    D0_TOP_JJ_DRAW: Layer = (2070, 0)
    D0_TOP_TSV: Layer = (2080, 0)
    D0_D1_INDIUM_BUMP: Layer = (2085, 0)
    D0_D1_UNDER_BUMP: Layer = (2085, 1)
    D0_D1_INDIUM_GROUND_KEEPOUT: Layer = (2085, 2)
    D0_TOP_ALN: Layer = (2090, 0)
    D0_TOP_FLUX_TRAP_HOLE: Layer = (2094, 0)
    D0_TOP_FLUX_TRAP_KEEPOUT: Layer = (2094, 1)
    D0_TOP_GROUND_MASK: Layer = (2095, 0)
    D0_TOP_M1_DOMAIN: Layer = (2096, 0)
    D0_TOP_SIM_BOUNDARY: Layer = (2097, 0)
    D0_TO_D1_GAP_AREA: Layer = (2098, 0)

    # D1: BOTTOM block 2100, TOP block 2150.
    D1_BOTTOM_M1_DRAW: Layer = (2101, 0)
    D1_BOTTOM_M1_ETCH: Layer = (2101, 1)
    D1_BOTTOM_M2_DRAW: Layer = (2102, 0)
    D1_BOTTOM_M2_ETCH: Layer = (2102, 1)
    D1_BOTTOM_M3_DRAW: Layer = (2103, 0)
    D1_BOTTOM_M3_ETCH: Layer = (2103, 1)
    D1_BOTTOM_M4_DRAW: Layer = (2104, 0)
    D1_BOTTOM_M4_ETCH: Layer = (2104, 1)
    D1_BOTTOM_AB_DRAW: Layer = (2110, 0)
    D1_BOTTOM_AB_VIA: Layer = (2110, 1)
    D1_BOTTOM_JJ_DRAW: Layer = (2120, 0)
    D1_BOTTOM_TSV: Layer = (2130, 0)
    D1_BOTTOM_ALN: Layer = (2140, 0)
    D1_BOTTOM_FLUX_TRAP_HOLE: Layer = (2144, 0)
    D1_BOTTOM_FLUX_TRAP_KEEPOUT: Layer = (2144, 1)
    D1_BOTTOM_GROUND_MASK: Layer = (2145, 0)
    D1_BOTTOM_M1_DOMAIN: Layer = (2146, 0)
    D1_BOTTOM_SIM_BOUNDARY: Layer = (2147, 0)
    D1_SUBSTRATE_AREA: Layer = (2148, 0)
    D1_TOP_M1_DRAW: Layer = (2151, 0)
    D1_TOP_M1_ETCH: Layer = (2151, 1)
    D1_TOP_M2_DRAW: Layer = (2152, 0)
    D1_TOP_M2_ETCH: Layer = (2152, 1)
    D1_TOP_M3_DRAW: Layer = (2153, 0)
    D1_TOP_M3_ETCH: Layer = (2153, 1)
    D1_TOP_M4_DRAW: Layer = (2154, 0)
    D1_TOP_M4_ETCH: Layer = (2154, 1)
    D1_TOP_AB_DRAW: Layer = (2160, 0)
    D1_TOP_AB_VIA: Layer = (2160, 1)
    D1_TOP_JJ_DRAW: Layer = (2170, 0)
    D1_TOP_TSV: Layer = (2180, 0)
    D1_D2_INDIUM_BUMP: Layer = (2185, 0)
    D1_D2_UNDER_BUMP: Layer = (2185, 1)
    D1_D2_INDIUM_GROUND_KEEPOUT: Layer = (2185, 2)
    D1_TOP_ALN: Layer = (2190, 0)
    D1_TOP_FLUX_TRAP_HOLE: Layer = (2194, 0)
    D1_TOP_FLUX_TRAP_KEEPOUT: Layer = (2194, 1)
    D1_TOP_GROUND_MASK: Layer = (2195, 0)
    D1_TOP_M1_DOMAIN: Layer = (2196, 0)
    D1_TOP_SIM_BOUNDARY: Layer = (2197, 0)
    D1_TO_D2_GAP_AREA: Layer = (2198, 0)

    # D2: BOTTOM block 2200, TOP block 2250.
    D2_BOTTOM_M1_DRAW: Layer = (2201, 0)
    D2_BOTTOM_M1_ETCH: Layer = (2201, 1)
    D2_BOTTOM_M2_DRAW: Layer = (2202, 0)
    D2_BOTTOM_M2_ETCH: Layer = (2202, 1)
    D2_BOTTOM_M3_DRAW: Layer = (2203, 0)
    D2_BOTTOM_M3_ETCH: Layer = (2203, 1)
    D2_BOTTOM_M4_DRAW: Layer = (2204, 0)
    D2_BOTTOM_M4_ETCH: Layer = (2204, 1)
    D2_BOTTOM_AB_DRAW: Layer = (2210, 0)
    D2_BOTTOM_AB_VIA: Layer = (2210, 1)
    D2_BOTTOM_JJ_DRAW: Layer = (2220, 0)
    D2_BOTTOM_TSV: Layer = (2230, 0)
    D2_BOTTOM_ALN: Layer = (2240, 0)
    D2_BOTTOM_FLUX_TRAP_HOLE: Layer = (2244, 0)
    D2_BOTTOM_FLUX_TRAP_KEEPOUT: Layer = (2244, 1)
    D2_BOTTOM_GROUND_MASK: Layer = (2245, 0)
    D2_BOTTOM_M1_DOMAIN: Layer = (2246, 0)
    D2_BOTTOM_SIM_BOUNDARY: Layer = (2247, 0)
    D2_SUBSTRATE_AREA: Layer = (2248, 0)
    D2_TOP_M1_DRAW: Layer = (2251, 0)
    D2_TOP_M1_ETCH: Layer = (2251, 1)
    D2_TOP_M2_DRAW: Layer = (2252, 0)
    D2_TOP_M2_ETCH: Layer = (2252, 1)
    D2_TOP_M3_DRAW: Layer = (2253, 0)
    D2_TOP_M3_ETCH: Layer = (2253, 1)
    D2_TOP_M4_DRAW: Layer = (2254, 0)
    D2_TOP_M4_ETCH: Layer = (2254, 1)
    D2_TOP_AB_DRAW: Layer = (2260, 0)
    D2_TOP_AB_VIA: Layer = (2260, 1)
    D2_TOP_JJ_DRAW: Layer = (2270, 0)
    D2_TOP_TSV: Layer = (2280, 0)
    D2_D3_INDIUM_BUMP: Layer = (2285, 0)
    D2_D3_UNDER_BUMP: Layer = (2285, 1)
    D2_D3_INDIUM_GROUND_KEEPOUT: Layer = (2285, 2)
    D2_TOP_ALN: Layer = (2290, 0)
    D2_TOP_FLUX_TRAP_HOLE: Layer = (2294, 0)
    D2_TOP_FLUX_TRAP_KEEPOUT: Layer = (2294, 1)
    D2_TOP_GROUND_MASK: Layer = (2295, 0)
    D2_TOP_M1_DOMAIN: Layer = (2296, 0)
    D2_TOP_SIM_BOUNDARY: Layer = (2297, 0)
    D2_TO_D3_GAP_AREA: Layer = (2298, 0)

    # D3: BOTTOM block 2300, TOP block 2350.
    D3_BOTTOM_M1_DRAW: Layer = (2301, 0)
    D3_BOTTOM_M1_ETCH: Layer = (2301, 1)
    D3_BOTTOM_M2_DRAW: Layer = (2302, 0)
    D3_BOTTOM_M2_ETCH: Layer = (2302, 1)
    D3_BOTTOM_M3_DRAW: Layer = (2303, 0)
    D3_BOTTOM_M3_ETCH: Layer = (2303, 1)
    D3_BOTTOM_M4_DRAW: Layer = (2304, 0)
    D3_BOTTOM_M4_ETCH: Layer = (2304, 1)
    D3_BOTTOM_AB_DRAW: Layer = (2310, 0)
    D3_BOTTOM_AB_VIA: Layer = (2310, 1)
    D3_BOTTOM_JJ_DRAW: Layer = (2320, 0)
    D3_BOTTOM_TSV: Layer = (2330, 0)
    D3_BOTTOM_ALN: Layer = (2340, 0)
    D3_BOTTOM_FLUX_TRAP_HOLE: Layer = (2344, 0)
    D3_BOTTOM_FLUX_TRAP_KEEPOUT: Layer = (2344, 1)
    D3_BOTTOM_GROUND_MASK: Layer = (2345, 0)
    D3_BOTTOM_M1_DOMAIN: Layer = (2346, 0)
    D3_BOTTOM_SIM_BOUNDARY: Layer = (2347, 0)
    D3_SUBSTRATE_AREA: Layer = (2348, 0)
    D3_TOP_M1_DRAW: Layer = (2351, 0)
    D3_TOP_M1_ETCH: Layer = (2351, 1)
    D3_TOP_M2_DRAW: Layer = (2352, 0)
    D3_TOP_M2_ETCH: Layer = (2352, 1)
    D3_TOP_M3_DRAW: Layer = (2353, 0)
    D3_TOP_M3_ETCH: Layer = (2353, 1)
    D3_TOP_M4_DRAW: Layer = (2354, 0)
    D3_TOP_M4_ETCH: Layer = (2354, 1)
    D3_TOP_AB_DRAW: Layer = (2360, 0)
    D3_TOP_AB_VIA: Layer = (2360, 1)
    D3_TOP_JJ_DRAW: Layer = (2370, 0)
    D3_TOP_TSV: Layer = (2380, 0)
    D3_D4_INDIUM_BUMP: Layer = (2385, 0)
    D3_D4_UNDER_BUMP: Layer = (2385, 1)
    D3_D4_INDIUM_GROUND_KEEPOUT: Layer = (2385, 2)
    D3_TOP_ALN: Layer = (2390, 0)
    D3_TOP_FLUX_TRAP_HOLE: Layer = (2394, 0)
    D3_TOP_FLUX_TRAP_KEEPOUT: Layer = (2394, 1)
    D3_TOP_GROUND_MASK: Layer = (2395, 0)
    D3_TOP_M1_DOMAIN: Layer = (2396, 0)
    D3_TOP_SIM_BOUNDARY: Layer = (2397, 0)
    D3_TO_D4_GAP_AREA: Layer = (2398, 0)

    # D4: BOTTOM block 2400, TOP block 2450.
    D4_BOTTOM_M1_DRAW: Layer = (2401, 0)
    D4_BOTTOM_M1_ETCH: Layer = (2401, 1)
    D4_BOTTOM_M2_DRAW: Layer = (2402, 0)
    D4_BOTTOM_M2_ETCH: Layer = (2402, 1)
    D4_BOTTOM_M3_DRAW: Layer = (2403, 0)
    D4_BOTTOM_M3_ETCH: Layer = (2403, 1)
    D4_BOTTOM_M4_DRAW: Layer = (2404, 0)
    D4_BOTTOM_M4_ETCH: Layer = (2404, 1)
    D4_BOTTOM_AB_DRAW: Layer = (2410, 0)
    D4_BOTTOM_AB_VIA: Layer = (2410, 1)
    D4_BOTTOM_JJ_DRAW: Layer = (2420, 0)
    D4_BOTTOM_TSV: Layer = (2430, 0)
    D4_BOTTOM_ALN: Layer = (2440, 0)
    D4_BOTTOM_FLUX_TRAP_HOLE: Layer = (2444, 0)
    D4_BOTTOM_FLUX_TRAP_KEEPOUT: Layer = (2444, 1)
    D4_BOTTOM_GROUND_MASK: Layer = (2445, 0)
    D4_BOTTOM_M1_DOMAIN: Layer = (2446, 0)
    D4_BOTTOM_SIM_BOUNDARY: Layer = (2447, 0)
    D4_SUBSTRATE_AREA: Layer = (2448, 0)
    D4_TOP_M1_DRAW: Layer = (2451, 0)
    D4_TOP_M1_ETCH: Layer = (2451, 1)
    D4_TOP_M2_DRAW: Layer = (2452, 0)
    D4_TOP_M2_ETCH: Layer = (2452, 1)
    D4_TOP_M3_DRAW: Layer = (2453, 0)
    D4_TOP_M3_ETCH: Layer = (2453, 1)
    D4_TOP_M4_DRAW: Layer = (2454, 0)
    D4_TOP_M4_ETCH: Layer = (2454, 1)
    D4_TOP_AB_DRAW: Layer = (2460, 0)
    D4_TOP_AB_VIA: Layer = (2460, 1)
    D4_TOP_JJ_DRAW: Layer = (2470, 0)
    D4_TOP_TSV: Layer = (2480, 0)
    D4_D5_INDIUM_BUMP: Layer = (2485, 0)
    D4_D5_UNDER_BUMP: Layer = (2485, 1)
    D4_D5_INDIUM_GROUND_KEEPOUT: Layer = (2485, 2)
    D4_TOP_ALN: Layer = (2490, 0)
    D4_TOP_FLUX_TRAP_HOLE: Layer = (2494, 0)
    D4_TOP_FLUX_TRAP_KEEPOUT: Layer = (2494, 1)
    D4_TOP_GROUND_MASK: Layer = (2495, 0)
    D4_TOP_M1_DOMAIN: Layer = (2496, 0)
    D4_TOP_SIM_BOUNDARY: Layer = (2497, 0)
    D4_TO_D5_GAP_AREA: Layer = (2498, 0)

    # D5: BOTTOM block 2500, TOP block 2550.
    D5_BOTTOM_M1_DRAW: Layer = (2501, 0)
    D5_BOTTOM_M1_ETCH: Layer = (2501, 1)
    D5_BOTTOM_M2_DRAW: Layer = (2502, 0)
    D5_BOTTOM_M2_ETCH: Layer = (2502, 1)
    D5_BOTTOM_M3_DRAW: Layer = (2503, 0)
    D5_BOTTOM_M3_ETCH: Layer = (2503, 1)
    D5_BOTTOM_M4_DRAW: Layer = (2504, 0)
    D5_BOTTOM_M4_ETCH: Layer = (2504, 1)
    D5_BOTTOM_AB_DRAW: Layer = (2510, 0)
    D5_BOTTOM_AB_VIA: Layer = (2510, 1)
    D5_BOTTOM_JJ_DRAW: Layer = (2520, 0)
    D5_BOTTOM_TSV: Layer = (2530, 0)
    D5_BOTTOM_ALN: Layer = (2540, 0)
    D5_BOTTOM_FLUX_TRAP_HOLE: Layer = (2544, 0)
    D5_BOTTOM_FLUX_TRAP_KEEPOUT: Layer = (2544, 1)
    D5_BOTTOM_GROUND_MASK: Layer = (2545, 0)
    D5_BOTTOM_M1_DOMAIN: Layer = (2546, 0)
    D5_BOTTOM_SIM_BOUNDARY: Layer = (2547, 0)
    D5_SUBSTRATE_AREA: Layer = (2548, 0)
    D5_TOP_M1_DRAW: Layer = (2551, 0)
    D5_TOP_M1_ETCH: Layer = (2551, 1)
    D5_TOP_M2_DRAW: Layer = (2552, 0)
    D5_TOP_M2_ETCH: Layer = (2552, 1)
    D5_TOP_M3_DRAW: Layer = (2553, 0)
    D5_TOP_M3_ETCH: Layer = (2553, 1)
    D5_TOP_M4_DRAW: Layer = (2554, 0)
    D5_TOP_M4_ETCH: Layer = (2554, 1)
    D5_TOP_AB_DRAW: Layer = (2560, 0)
    D5_TOP_AB_VIA: Layer = (2560, 1)
    D5_TOP_JJ_DRAW: Layer = (2570, 0)
    D5_TOP_TSV: Layer = (2580, 0)
    D5_D6_INDIUM_BUMP: Layer = (2585, 0)
    D5_D6_UNDER_BUMP: Layer = (2585, 1)
    D5_D6_INDIUM_GROUND_KEEPOUT: Layer = (2585, 2)
    D5_TOP_ALN: Layer = (2590, 0)
    D5_TOP_FLUX_TRAP_HOLE: Layer = (2594, 0)
    D5_TOP_FLUX_TRAP_KEEPOUT: Layer = (2594, 1)
    D5_TOP_GROUND_MASK: Layer = (2595, 0)
    D5_TOP_M1_DOMAIN: Layer = (2596, 0)
    D5_TOP_SIM_BOUNDARY: Layer = (2597, 0)
    D5_TO_D6_GAP_AREA: Layer = (2598, 0)

    # D6: BOTTOM block 2600, TOP block 2650.
    D6_BOTTOM_M1_DRAW: Layer = (2601, 0)
    D6_BOTTOM_M1_ETCH: Layer = (2601, 1)
    D6_BOTTOM_M2_DRAW: Layer = (2602, 0)
    D6_BOTTOM_M2_ETCH: Layer = (2602, 1)
    D6_BOTTOM_M3_DRAW: Layer = (2603, 0)
    D6_BOTTOM_M3_ETCH: Layer = (2603, 1)
    D6_BOTTOM_M4_DRAW: Layer = (2604, 0)
    D6_BOTTOM_M4_ETCH: Layer = (2604, 1)
    D6_BOTTOM_AB_DRAW: Layer = (2610, 0)
    D6_BOTTOM_AB_VIA: Layer = (2610, 1)
    D6_BOTTOM_JJ_DRAW: Layer = (2620, 0)
    D6_BOTTOM_TSV: Layer = (2630, 0)
    D6_BOTTOM_ALN: Layer = (2640, 0)
    D6_BOTTOM_FLUX_TRAP_HOLE: Layer = (2644, 0)
    D6_BOTTOM_FLUX_TRAP_KEEPOUT: Layer = (2644, 1)
    D6_BOTTOM_GROUND_MASK: Layer = (2645, 0)
    D6_BOTTOM_M1_DOMAIN: Layer = (2646, 0)
    D6_BOTTOM_SIM_BOUNDARY: Layer = (2647, 0)
    D6_SUBSTRATE_AREA: Layer = (2648, 0)
    D6_TOP_M1_DRAW: Layer = (2651, 0)
    D6_TOP_M1_ETCH: Layer = (2651, 1)
    D6_TOP_M2_DRAW: Layer = (2652, 0)
    D6_TOP_M2_ETCH: Layer = (2652, 1)
    D6_TOP_M3_DRAW: Layer = (2653, 0)
    D6_TOP_M3_ETCH: Layer = (2653, 1)
    D6_TOP_M4_DRAW: Layer = (2654, 0)
    D6_TOP_M4_ETCH: Layer = (2654, 1)
    D6_TOP_AB_DRAW: Layer = (2660, 0)
    D6_TOP_AB_VIA: Layer = (2660, 1)
    D6_TOP_JJ_DRAW: Layer = (2670, 0)
    D6_TOP_TSV: Layer = (2680, 0)
    D6_D7_INDIUM_BUMP: Layer = (2685, 0)
    D6_D7_UNDER_BUMP: Layer = (2685, 1)
    D6_D7_INDIUM_GROUND_KEEPOUT: Layer = (2685, 2)
    D6_TOP_ALN: Layer = (2690, 0)
    D6_TOP_FLUX_TRAP_HOLE: Layer = (2694, 0)
    D6_TOP_FLUX_TRAP_KEEPOUT: Layer = (2694, 1)
    D6_TOP_GROUND_MASK: Layer = (2695, 0)
    D6_TOP_M1_DOMAIN: Layer = (2696, 0)
    D6_TOP_SIM_BOUNDARY: Layer = (2697, 0)
    D6_TO_D7_GAP_AREA: Layer = (2698, 0)

    # D7: BOTTOM block 2700, TOP block 2750.
    D7_BOTTOM_M1_DRAW: Layer = (2701, 0)
    D7_BOTTOM_M1_ETCH: Layer = (2701, 1)
    D7_BOTTOM_M2_DRAW: Layer = (2702, 0)
    D7_BOTTOM_M2_ETCH: Layer = (2702, 1)
    D7_BOTTOM_M3_DRAW: Layer = (2703, 0)
    D7_BOTTOM_M3_ETCH: Layer = (2703, 1)
    D7_BOTTOM_M4_DRAW: Layer = (2704, 0)
    D7_BOTTOM_M4_ETCH: Layer = (2704, 1)
    D7_BOTTOM_AB_DRAW: Layer = (2710, 0)
    D7_BOTTOM_AB_VIA: Layer = (2710, 1)
    D7_BOTTOM_JJ_DRAW: Layer = (2720, 0)
    D7_BOTTOM_TSV: Layer = (2730, 0)
    D7_BOTTOM_ALN: Layer = (2740, 0)
    D7_BOTTOM_FLUX_TRAP_HOLE: Layer = (2744, 0)
    D7_BOTTOM_FLUX_TRAP_KEEPOUT: Layer = (2744, 1)
    D7_BOTTOM_GROUND_MASK: Layer = (2745, 0)
    D7_BOTTOM_M1_DOMAIN: Layer = (2746, 0)
    D7_BOTTOM_SIM_BOUNDARY: Layer = (2747, 0)
    D7_SUBSTRATE_AREA: Layer = (2748, 0)
    D7_TOP_M1_DRAW: Layer = (2751, 0)
    D7_TOP_M1_ETCH: Layer = (2751, 1)
    D7_TOP_M2_DRAW: Layer = (2752, 0)
    D7_TOP_M2_ETCH: Layer = (2752, 1)
    D7_TOP_M3_DRAW: Layer = (2753, 0)
    D7_TOP_M3_ETCH: Layer = (2753, 1)
    D7_TOP_M4_DRAW: Layer = (2754, 0)
    D7_TOP_M4_ETCH: Layer = (2754, 1)
    D7_TOP_AB_DRAW: Layer = (2760, 0)
    D7_TOP_AB_VIA: Layer = (2760, 1)
    D7_TOP_JJ_DRAW: Layer = (2770, 0)
    D7_TOP_TSV: Layer = (2780, 0)
    D7_D8_INDIUM_BUMP: Layer = (2785, 0)
    D7_D8_UNDER_BUMP: Layer = (2785, 1)
    D7_D8_INDIUM_GROUND_KEEPOUT: Layer = (2785, 2)
    D7_TOP_ALN: Layer = (2790, 0)
    D7_TOP_FLUX_TRAP_HOLE: Layer = (2794, 0)
    D7_TOP_FLUX_TRAP_KEEPOUT: Layer = (2794, 1)
    D7_TOP_GROUND_MASK: Layer = (2795, 0)
    D7_TOP_M1_DOMAIN: Layer = (2796, 0)
    D7_TOP_SIM_BOUNDARY: Layer = (2797, 0)
    D7_TO_D8_GAP_AREA: Layer = (2798, 0)

    # D8: BOTTOM block 2800, TOP block 2850.
    D8_BOTTOM_M1_DRAW: Layer = (2801, 0)
    D8_BOTTOM_M1_ETCH: Layer = (2801, 1)
    D8_BOTTOM_M2_DRAW: Layer = (2802, 0)
    D8_BOTTOM_M2_ETCH: Layer = (2802, 1)
    D8_BOTTOM_M3_DRAW: Layer = (2803, 0)
    D8_BOTTOM_M3_ETCH: Layer = (2803, 1)
    D8_BOTTOM_M4_DRAW: Layer = (2804, 0)
    D8_BOTTOM_M4_ETCH: Layer = (2804, 1)
    D8_BOTTOM_AB_DRAW: Layer = (2810, 0)
    D8_BOTTOM_AB_VIA: Layer = (2810, 1)
    D8_BOTTOM_JJ_DRAW: Layer = (2820, 0)
    D8_BOTTOM_TSV: Layer = (2830, 0)
    D8_BOTTOM_ALN: Layer = (2840, 0)
    D8_BOTTOM_FLUX_TRAP_HOLE: Layer = (2844, 0)
    D8_BOTTOM_FLUX_TRAP_KEEPOUT: Layer = (2844, 1)
    D8_BOTTOM_GROUND_MASK: Layer = (2845, 0)
    D8_BOTTOM_M1_DOMAIN: Layer = (2846, 0)
    D8_BOTTOM_SIM_BOUNDARY: Layer = (2847, 0)
    D8_SUBSTRATE_AREA: Layer = (2848, 0)
    D8_TOP_M1_DRAW: Layer = (2851, 0)
    D8_TOP_M1_ETCH: Layer = (2851, 1)
    D8_TOP_M2_DRAW: Layer = (2852, 0)
    D8_TOP_M2_ETCH: Layer = (2852, 1)
    D8_TOP_M3_DRAW: Layer = (2853, 0)
    D8_TOP_M3_ETCH: Layer = (2853, 1)
    D8_TOP_M4_DRAW: Layer = (2854, 0)
    D8_TOP_M4_ETCH: Layer = (2854, 1)
    D8_TOP_AB_DRAW: Layer = (2860, 0)
    D8_TOP_AB_VIA: Layer = (2860, 1)
    D8_TOP_JJ_DRAW: Layer = (2870, 0)
    D8_TOP_TSV: Layer = (2880, 0)
    D8_D9_INDIUM_BUMP: Layer = (2885, 0)
    D8_D9_UNDER_BUMP: Layer = (2885, 1)
    D8_D9_INDIUM_GROUND_KEEPOUT: Layer = (2885, 2)
    D8_TOP_ALN: Layer = (2890, 0)
    D8_TOP_FLUX_TRAP_HOLE: Layer = (2894, 0)
    D8_TOP_FLUX_TRAP_KEEPOUT: Layer = (2894, 1)
    D8_TOP_GROUND_MASK: Layer = (2895, 0)
    D8_TOP_M1_DOMAIN: Layer = (2896, 0)
    D8_TOP_SIM_BOUNDARY: Layer = (2897, 0)
    D8_TO_D9_GAP_AREA: Layer = (2898, 0)

    # D9: BOTTOM block 2900, TOP block 2950.
    D9_BOTTOM_M1_DRAW: Layer = (2901, 0)
    D9_BOTTOM_M1_ETCH: Layer = (2901, 1)
    D9_BOTTOM_M2_DRAW: Layer = (2902, 0)
    D9_BOTTOM_M2_ETCH: Layer = (2902, 1)
    D9_BOTTOM_M3_DRAW: Layer = (2903, 0)
    D9_BOTTOM_M3_ETCH: Layer = (2903, 1)
    D9_BOTTOM_M4_DRAW: Layer = (2904, 0)
    D9_BOTTOM_M4_ETCH: Layer = (2904, 1)
    D9_BOTTOM_AB_DRAW: Layer = (2910, 0)
    D9_BOTTOM_AB_VIA: Layer = (2910, 1)
    D9_BOTTOM_JJ_DRAW: Layer = (2920, 0)
    D9_BOTTOM_TSV: Layer = (2930, 0)
    D9_BOTTOM_ALN: Layer = (2940, 0)
    D9_BOTTOM_FLUX_TRAP_HOLE: Layer = (2944, 0)
    D9_BOTTOM_FLUX_TRAP_KEEPOUT: Layer = (2944, 1)
    D9_BOTTOM_GROUND_MASK: Layer = (2945, 0)
    D9_BOTTOM_M1_DOMAIN: Layer = (2946, 0)
    D9_BOTTOM_SIM_BOUNDARY: Layer = (2947, 0)
    D9_SUBSTRATE_AREA: Layer = (2948, 0)
    D9_TOP_M1_DRAW: Layer = (2951, 0)
    D9_TOP_M1_ETCH: Layer = (2951, 1)
    D9_TOP_M2_DRAW: Layer = (2952, 0)
    D9_TOP_M2_ETCH: Layer = (2952, 1)
    D9_TOP_M3_DRAW: Layer = (2953, 0)
    D9_TOP_M3_ETCH: Layer = (2953, 1)
    D9_TOP_M4_DRAW: Layer = (2954, 0)
    D9_TOP_M4_ETCH: Layer = (2954, 1)
    D9_TOP_AB_DRAW: Layer = (2960, 0)
    D9_TOP_AB_VIA: Layer = (2960, 1)
    D9_TOP_JJ_DRAW: Layer = (2970, 0)
    D9_TOP_TSV: Layer = (2980, 0)
    D9_D10_INDIUM_BUMP: Layer = (2985, 0)
    D9_D10_UNDER_BUMP: Layer = (2985, 1)
    D9_D10_INDIUM_GROUND_KEEPOUT: Layer = (2985, 2)
    D9_TOP_ALN: Layer = (2990, 0)
    D9_TOP_FLUX_TRAP_HOLE: Layer = (2994, 0)
    D9_TOP_FLUX_TRAP_KEEPOUT: Layer = (2994, 1)
    D9_TOP_GROUND_MASK: Layer = (2995, 0)
    D9_TOP_M1_DOMAIN: Layer = (2996, 0)
    D9_TOP_SIM_BOUNDARY: Layer = (2997, 0)
    D9_TO_D10_GAP_AREA: Layer = (2998, 0)

    # D10: BOTTOM block 3000, TOP block 3050.
    D10_BOTTOM_M1_DRAW: Layer = (3001, 0)
    D10_BOTTOM_M1_ETCH: Layer = (3001, 1)
    D10_BOTTOM_M2_DRAW: Layer = (3002, 0)
    D10_BOTTOM_M2_ETCH: Layer = (3002, 1)
    D10_BOTTOM_M3_DRAW: Layer = (3003, 0)
    D10_BOTTOM_M3_ETCH: Layer = (3003, 1)
    D10_BOTTOM_M4_DRAW: Layer = (3004, 0)
    D10_BOTTOM_M4_ETCH: Layer = (3004, 1)
    D10_BOTTOM_AB_DRAW: Layer = (3010, 0)
    D10_BOTTOM_AB_VIA: Layer = (3010, 1)
    D10_BOTTOM_JJ_DRAW: Layer = (3020, 0)
    D10_BOTTOM_TSV: Layer = (3030, 0)
    D10_BOTTOM_ALN: Layer = (3040, 0)
    D10_BOTTOM_FLUX_TRAP_HOLE: Layer = (3044, 0)
    D10_BOTTOM_FLUX_TRAP_KEEPOUT: Layer = (3044, 1)
    D10_BOTTOM_GROUND_MASK: Layer = (3045, 0)
    D10_BOTTOM_M1_DOMAIN: Layer = (3046, 0)
    D10_BOTTOM_SIM_BOUNDARY: Layer = (3047, 0)
    D10_SUBSTRATE_AREA: Layer = (3048, 0)
    D10_TOP_M1_DRAW: Layer = (3051, 0)
    D10_TOP_M1_ETCH: Layer = (3051, 1)
    D10_TOP_M2_DRAW: Layer = (3052, 0)
    D10_TOP_M2_ETCH: Layer = (3052, 1)
    D10_TOP_M3_DRAW: Layer = (3053, 0)
    D10_TOP_M3_ETCH: Layer = (3053, 1)
    D10_TOP_M4_DRAW: Layer = (3054, 0)
    D10_TOP_M4_ETCH: Layer = (3054, 1)
    D10_TOP_AB_DRAW: Layer = (3060, 0)
    D10_TOP_AB_VIA: Layer = (3060, 1)
    D10_TOP_JJ_DRAW: Layer = (3070, 0)
    D10_TOP_TSV: Layer = (3080, 0)
    D10_TOP_ALN: Layer = (3090, 0)
    D10_TOP_FLUX_TRAP_HOLE: Layer = (3094, 0)
    D10_TOP_FLUX_TRAP_KEEPOUT: Layer = (3094, 1)
    D10_TOP_GROUND_MASK: Layer = (3095, 0)
    D10_TOP_M1_DOMAIN: Layer = (3096, 0)
    D10_TOP_SIM_BOUNDARY: Layer = (3097, 0)

    # Global layers keep their 1.x numbers.
    DICE: Layer = (70, 0)
    TEXT: Layer = (90, 0)
    LABEL_SETTINGS: Layer = (100, 0)
    LABEL_INSTANCE: Layer = (101, 0)
    WG: Layer = (102, 0)
    DEVICE_KEEPOUT: Layer = (120, 0)
    ROUTING_KEEPOUT: Layer = (120, 1)
    OUTER_VACUUM_AREA: Layer = (201, 3)
    ERROR_PATH: Layer = (1000, 0)


L = LAYER = LayerMapOrpenSCPDK

# OrcaPen 1.x pairs, kept only to migrate layouts drawn before 2.0.0.
LEGACY_LAYER_NUMBERS: dict[str, Layer] = {
    "D0_BOTTOM_M1_DRAW": (3, 0),
    "D0_BOTTOM_M1_ETCH": (3, 1),
    "D0_TOP_M1_DRAW": (1, 0),
    "D0_TOP_M1_ETCH": (1, 1),
    "D1_BOTTOM_M1_DRAW": (2, 0),
    "D1_BOTTOM_M1_ETCH": (2, 1),
    "D1_TOP_M1_DRAW": (4, 0),
    "D1_TOP_M1_ETCH": (4, 1),
    "D0_D1_INDIUM_BUMP": (40, 0),
    "D0_D1_UNDER_BUMP": (40, 1),
    "D1_D2_INDIUM_BUMP": (41, 0),
    "D1_D2_UNDER_BUMP": (41, 1),
    "DEVICE_KEEPOUT": (120, 0),
    "ROUTING_KEEPOUT": (120, 1),
    "D0_D1_INDIUM_GROUND_KEEPOUT": (120, 2),
    "D0_BOTTOM_AB_DRAW": (12, 0),
    "D0_BOTTOM_AB_VIA": (12, 1),
    "D0_TOP_AB_DRAW": (10, 0),
    "D0_TOP_AB_VIA": (10, 1),
    "D1_BOTTOM_AB_DRAW": (11, 0),
    "D1_BOTTOM_AB_VIA": (11, 1),
    "D1_TOP_AB_DRAW": (13, 0),
    "D1_TOP_AB_VIA": (13, 1),
    "D0_BOTTOM_JJ_DRAW": (20, 0),
    "D0_TOP_JJ_DRAW": (21, 0),
    "D1_BOTTOM_JJ_DRAW": (22, 0),
    "D1_TOP_JJ_DRAW": (23, 0),
    "D0_TOP_TSV": (31, 0),
    "D1_BOTTOM_TSV": (31, 1),
    "DICE": (70, 0),
    "D0_BOTTOM_ALN": (81, 0),
    "D0_TOP_ALN": (80, 0),
    "D1_BOTTOM_ALN": (83, 0),
    "D1_TOP_ALN": (82, 0),
    "D0_BOTTOM_GROUND_MASK": (111, 0),
    "D0_TOP_GROUND_MASK": (110, 0),
    "D1_BOTTOM_GROUND_MASK": (110, 1),
    "D1_TOP_GROUND_MASK": (111, 1),
    "TEXT": (90, 0),
    "LABEL_SETTINGS": (100, 0),
    "LABEL_INSTANCE": (101, 0),
    "WG": (102, 0),
    "ERROR_PATH": (1000, 0),
    "D0_BOTTOM_M1_DOMAIN": (200, 0),
    "D0_TOP_M1_DOMAIN": (200, 1),
    "D1_BOTTOM_M1_DOMAIN": (200, 2),
    "D1_TOP_M1_DOMAIN": (200, 3),
    "D0_SUBSTRATE_AREA": (201, 0),
    "D0_TO_D1_GAP_AREA": (201, 1),
    "D1_SUBSTRATE_AREA": (201, 2),
    "OUTER_VACUUM_AREA": (201, 3),
    "D0_BOTTOM_SIM_BOUNDARY": (202, 0),
    "D0_TOP_SIM_BOUNDARY": (202, 1),
    "D1_BOTTOM_SIM_BOUNDARY": (202, 2),
    "D1_TOP_SIM_BOUNDARY": (202, 3),
}
# Every 1.x pair and the 2.0.0 pair of the same layer name.
LEGACY_LAYER_MAP: dict[Layer, Layer] = {
    old: (L[name].layer, L[name].datatype) for name, old in LEGACY_LAYER_NUMBERS.items()
}


def remap_legacy_layers(component: gf.Component) -> gf.Component:
    """Move shapes from OrcaPen 1.x layer numbers to 2.0.0 numbers, in place.

    The move covers the component and every cell it instantiates, so pass an
    unlocked component that owns its hierarchy, for example one returned by
    ``gf.import_gds``. Layers outside ``LEGACY_LAYER_MAP`` stay unchanged.

    Example:
        remap_legacy_layers(gf.import_gds("chip_1x.gds")).write_gds("chip.gds")
    """
    moves = {old: new for old, new in LEGACY_LAYER_MAP.items() if old != new}
    return component.remap_layers(moves, recursive=True)


material_properties = get_material_records()
material_alias_records = get_material_alias_records()
interface_preset_records = {}

SUBSTRATE_THICKNESS_UM = 500.0
METAL_THICKNESS_UM = 100 * nm
# Nominal rectangular-prism model: pier height equals the gap above base metal.
AIRBRIDGE_VIA_THICKNESS_UM = 3.0
AIRBRIDGE_THICKNESS_UM = 300 * nm
# Nominal public metal-to-metal spacing; compressed process heights may be lower.
# Every die pair of a stack uses it unless the builder overrides it.
D0_D1_METAL_FACE_GAP_UM = 8.0
D0_D1_SUBSTRATE_FACE_GAP_UM = D0_D1_METAL_FACE_GAP_UM + 2 * METAL_THICKNESS_UM
OUTER_VACUUM_THICKNESS_UM = 1000.0
INDIUM_BUMP_SIZE_UM = 20.0
UNDER_BUMP_SIZE_UM = 40.0
# Flux-trap holes: a lattice of circular holes in a face's M1 ground plane that
# pins vortices. These values are a neutral preview example so a zero-argument
# build shows the mechanism; they are not a process or published value. A
# design passes its own diameter, lattice and pitches.
FLUX_TRAP_HOLE_DIAMETER_UM = 2.0
FLUX_TRAP_HOLE_LATTICE = "square"
FLUX_TRAP_HOLE_PITCH_UM = 10.0
FLUX_TRAP_HOLE_ROW_PITCH_UM = 10.0

MAX_DIES = 11
_FACES = ("BOTTOM", "TOP")
_METAL_LEVELS = (1, 2, 3, 4)

# Level name -> {"thickness" | "spacing" | "metal_face_gap": value in um}.
LayerStackOverrides = Mapping[str, Mapping[str, float]]

# gdsfactory convention, which SCGSim also follows: in an overlap of one Net,
# the level with the LOWER mesh_order owns the region. M2-M4 own their overlaps
# with airbridges and bumps; overlaps of different Nets are SCGSim errors.
# Each level adds its face index (2 * die + [TOP]) or die index to a base, so
# every level of an 11-die stack has its own value.
_M2_M4_MESH_ORDER_BASE = 1
_MESH_ORDER_BASE = {
    "TSV": 100,
    "AIRBRIDGE_VIA": 130,
    "AIRBRIDGE": 160,
    "INDIUM_BUMP": 190,
    "UNDER_BUMP": 200,
    "M1": 210,
    "SIM_BOUNDARY": 250,
    "SUBSTRATE": 300,
    "GAP": 350,
    "OUTER_VACUUM": 400,
}


@dataclass(frozen=True)
class _Metal:
    """One metal level of a face, measured outward from the substrate face."""

    level: int
    offset_um: float
    thickness_um: float


@dataclass(frozen=True)
class _Face:
    """One die face: its substrate-face Z, outward direction and M1-M4."""

    die: int
    side: str
    z_um: float
    metals: tuple[_Metal, ...]
    has_airbridge: bool = True

    @property
    def name(self) -> str:
        return f"D{self.die}_{self.side}"

    @property
    def outward(self) -> int:
        return 1 if self.side == "TOP" else -1

    @property
    def index(self) -> int:
        return 2 * self.die + (1 if self.side == "TOP" else 0)

    @property
    def m1_thickness_um(self) -> float:
        return self.metals[0].thickness_um

    @property
    def metal_height_um(self) -> float:
        """Distance from the substrate face to the outer surface of M4."""
        top = self.metals[-1]
        return top.offset_um + top.thickness_um


@dataclass(frozen=True)
class _Die:
    index: int
    zmin_um: float
    thickness_um: float
    bottom: _Face
    top: _Face


@dataclass(frozen=True)
class _Gap:
    """The cavity between die ``lower`` and the next die, face to face."""

    lower: int
    metal_face_gap_um: float
    zmin_um: float
    thickness_um: float

    @property
    def name(self) -> str:
        return f"D{self.lower}_TO_D{self.lower + 1}_GAP"


@dataclass(frozen=True)
class _StackPlan:
    dies: tuple[_Die, ...]
    gaps: tuple[_Gap, ...]


def _override_fields(dies: int) -> dict[str, set[str]]:
    """Return what each overridable level of a ``dies``-die stack accepts."""
    fields: dict[str, set[str]] = {}
    for die in range(dies):
        fields[f"D{die}_SUBSTRATE"] = {"thickness"}
        for side in _FACES:
            fields[f"D{die}_{side}_M1"] = {"thickness"}
            for level in _METAL_LEVELS[1:]:
                fields[f"D{die}_{side}_M{level}"] = {"thickness", "spacing"}
            fields[f"D{die}_{side}_AIRBRIDGE"] = {"thickness"}
    for lower in range(dies - 1):
        fields[f"D{lower}_TO_D{lower + 1}_GAP"] = {"metal_face_gap"}
    return fields


_OVERRIDE_HELP = (
    "D{n}_SUBSTRATE: thickness; D{n}_{BOTTOM|TOP}_M1: thickness; "
    "D{n}_{BOTTOM|TOP}_M2..M4: thickness, spacing; D{n}_{BOTTOM|TOP}_AIRBRIDGE: thickness "
    "(0 only); D{n}_TO_D{n+1}_GAP: metal_face_gap"
)


def _is_airbridge(name: str) -> bool:
    return name.endswith("_AIRBRIDGE")


def _can_be_absent(name: str, field: str) -> bool:
    """Return whether thickness 0 marks ``name`` as a level the user does not use."""
    return field == "thickness" and (
        _is_airbridge(name) or not name.endswith(("_M1", "_SUBSTRATE"))
    )


def _override_values(
    overrides: LayerStackOverrides | None, fields: dict[str, set[str]]
) -> dict[tuple[str, str], float]:
    """Check overrides against ``fields`` and return them by (level, field)."""
    values: dict[tuple[str, str], float] = {}
    for name, settings in (overrides or {}).items():
        if name not in fields:
            raise ValueError(
                f"overrides cannot set level {name!r} of this stack; overridable levels "
                f"are {_OVERRIDE_HELP}, for dies in the stack."
            )
        for field, value in settings.items():
            if field not in fields[name]:
                raise ValueError(
                    f"overrides[{name!r}] cannot set {field!r}; it accepts {sorted(fields[name])}."
                )
            if isinstance(value, bool) or not isinstance(value, int | float):
                raise TypeError(f"overrides[{name!r}][{field!r}] must be a number, got {value!r}.")
            number = float(value)
            # A spacing may be zero (metal on metal); sizes must be positive,
            # except that thickness 0 marks an M2-M4 or airbridge as absent.
            may_be_zero = field == "spacing" or _can_be_absent(name, field)
            in_range = number >= 0 if may_be_zero else number > 0
            if not isfinite(number) or not in_range:
                bound = "at least 0" if may_be_zero else "greater than 0"
                raise ValueError(
                    f"overrides[{name!r}][{field!r}] must be finite and {bound} um, got {value!r}."
                )
            if _is_airbridge(name) and number != 0:
                raise ValueError(
                    f"overrides[{name!r}][{field!r}] only accepts 0, which marks the airbridge "
                    f"pier and deck absent; their nominal heights are fixed, got {value!r}."
                )
            values[(name, field)] = number
    return values


def _face_metals(face: str, values: dict[tuple[str, str], float]) -> tuple[_Metal, ...]:
    """Stack M1-M4 outward from the substrate face, each on the one below.

    A level with thickness 0 is absent and left out; only the topmost levels
    may be absent, because a spacing is measured from the level below.
    """
    metals = []
    offset = 0.0
    absent: str | None = None
    for level in _METAL_LEVELS:
        name = f"{face}_M{level}"
        thickness = values.get((name, "thickness"), METAL_THICKNESS_UM)
        if thickness == 0:
            if (name, "spacing") in values:
                raise ValueError(f"overrides[{name!r}] sets a spacing on an absent level.")
            absent = absent or name
            continue
        if absent is not None:
            raise ValueError(
                f"overrides mark {absent} absent but keep {name}; only the topmost metal "
                f"levels can be absent, so mark {name} and every level above it absent too."
            )
        if level > 1:
            offset += values.get((name, "spacing"), 0.0)
        metals.append(_Metal(level=level, offset_um=offset, thickness_um=thickness))
        offset += thickness
    return tuple(metals)


def _stack_plan(dies: int, values: dict[tuple[str, str], float]) -> _StackPlan:
    """Place the dies upward from the D0 top substrate face at z = 0."""
    planned_dies: list[_Die] = []
    gaps: list[_Gap] = []
    top_face_z = 0.0
    for die in range(dies):
        thickness = values.get((f"D{die}_SUBSTRATE", "thickness"), SUBSTRATE_THICKNESS_UM)
        bottom_metals = _face_metals(f"D{die}_BOTTOM", values)
        top_metals = _face_metals(f"D{die}_TOP", values)
        bottom_airbridge = (f"D{die}_BOTTOM_AIRBRIDGE", "thickness") not in values
        top_airbridge = (f"D{die}_TOP_AIRBRIDGE", "thickness") not in values
        if die == 0:
            zmin = top_face_z - thickness
        else:
            lower = planned_dies[-1]
            metal_face_gap = values.get(
                (f"D{die - 1}_TO_D{die}_GAP", "metal_face_gap"), D0_D1_METAL_FACE_GAP_UM
            )
            # The M1-to-M1 gap stays fixed; thicker M1 moves the next die up.
            face_gap = metal_face_gap + (lower.top.m1_thickness_um + bottom_metals[0].thickness_um)
            gaps.append(
                _Gap(
                    lower=die - 1,
                    metal_face_gap_um=metal_face_gap,
                    zmin_um=top_face_z,
                    thickness_um=face_gap,
                )
            )
            zmin = top_face_z + face_gap
        top_face_z = zmin + thickness
        planned_dies.append(
            _Die(
                index=die,
                zmin_um=zmin,
                thickness_um=thickness,
                bottom=_Face(
                    die=die,
                    side="BOTTOM",
                    z_um=zmin,
                    metals=bottom_metals,
                    has_airbridge=bottom_airbridge,
                ),
                top=_Face(
                    die=die,
                    side="TOP",
                    z_um=top_face_z,
                    metals=top_metals,
                    has_airbridge=top_airbridge,
                ),
            )
        )
    return _StackPlan(dies=tuple(planned_dies), gaps=tuple(gaps))


# Numerical-noise tolerance for summed float thicknesses, not a process value:
# metal that ends exactly on the facing substrate face must pass.
_FLOAT_NOISE_UM = 1e-9


def _counted_metals(face: _Face) -> str:
    """Name the M2-M4 levels a face has, for the gap check's messages."""
    upper = [metal.level for metal in face.metals[1:]]
    if not upper:
        return "no M2-M4"
    span = f"M{upper[0]}" if len(upper) == 1 else f"M{upper[0]}-M{upper[-1]}"
    return f"{span} with spacings"


def _check_faces_fit_gaps(plan: _StackPlan) -> None:
    """Refuse a face whose M2-M4 or airbridges reach into the facing die's substrate.

    A conductor inside the facing substrate is not an SCGSim error, so the
    stack would otherwise simulate a plausible but wrong geometry. Reaching
    the facing M1 or M2-M4 is allowed: SCGSim resolves those overlaps by Net
    and mesh order. Only levels the stack has count: a level marked absent in
    the overrides is not checked. Airbridge pier and deck stand on M1 at a
    fixed height, so a face counts them whether or not a layout draws them.
    """
    airbridge_reach = AIRBRIDGE_VIA_THICKNESS_UM + AIRBRIDGE_THICKNESS_UM
    for gap in plan.gaps:
        lower, upper = plan.dies[gap.lower], plan.dies[gap.lower + 1]
        for face, other in ((lower.top, upper.bottom), (upper.bottom, lower.top)):
            room = gap.metal_face_gap_um + other.m1_thickness_um
            metal_reach = face.metal_height_um - face.m1_thickness_um
            if metal_reach > room + _FLOAT_NOISE_UM:
                raise ValueError(
                    f"{face.name} {_counted_metals(face)} extend {metal_reach:g} um beyond "
                    f"its M1, past the {other.name} substrate face {room:g} um away "
                    f"({gap.metal_face_gap_um:g} um metal-face gap + {other.name} M1); "
                    f"reduce a {face.name}_M2..M4 thickness or spacing, raise "
                    f"{gap.name} metal_face_gap, or mark levels you do not use absent "
                    f"with thickness 0."
                )
            if face.has_airbridge and airbridge_reach > room + _FLOAT_NOISE_UM:
                raise ValueError(
                    f"{face.name} airbridge pier and deck extend {airbridge_reach:g} um beyond "
                    f"its M1, past the {other.name} substrate face {room:g} um away "
                    f"({gap.metal_face_gap_um:g} um metal-face gap + {other.name} M1); "
                    f"raise {gap.name} metal_face_gap, or mark {face.name}_AIRBRIDGE "
                    f"absent with thickness 0 if you do not use it."
                )


def _centered_square(size_um: float) -> tuple[tuple[float, float], ...]:
    half = size_um / 2
    return ((-half, -half), (half, -half), (half, half), (-half, half))


# Who stays out of each keepout class, by layer-name suffix. Indium ground
# bumps take a face's ground plane first, so flux-trap holes also stay out of
# the placed bump bodies and contact pads, exactly as drawn. INDIUM_GROUND_KEEPOUT
# only marks where bumps must not go; a design that wants holes further from a
# bump draws FLUX_TRAP_KEEPOUT.
_KEEPOUT_CONSUMERS = {
    "DEVICE_KEEPOUT": ("routing", "indium_ground_bump", "flux_trap_hole"),
    "ROUTING_KEEPOUT": ("routing",),
    "INDIUM_GROUND_KEEPOUT": ("indium_ground_bump",),
    "FLUX_TRAP_KEEPOUT": ("flux_trap_hole",),
    "INDIUM_BUMP": ("flux_trap_hole",),
    "UNDER_BUMP": ("flux_trap_hole",),
}


def _ground_fill_spec(fill: str, face: str, pair: str | None) -> dict[str, Any]:
    """Return what one ground-plane fill of ``face`` places and what it keeps out of.

    ``fill`` is ``"indium_ground_bump"``, placed first, or ``"flux_trap_hole"``,
    placed in the room the bumps leave. ``pair`` is the die pair ``D{n}_D{n+1}``
    whose bumps stand on the face, or None for an outer face. The hole sizes are
    the preview example above, which ``value_source`` records.
    """
    if fill == "indium_ground_bump":
        placed: dict[str, Any] = {
            "body_layer": tuple(L[f"{pair}_INDIUM_BUMP"]),
            "body_polygon_um": _centered_square(INDIUM_BUMP_SIZE_UM),
            "contact_layer": tuple(L[f"{pair}_UNDER_BUMP"]),
            "contact_polygon_um": _centered_square(UNDER_BUMP_SIZE_UM),
        }
        keepouts = ["DEVICE_KEEPOUT", "ROUTING_KEEPOUT", f"{pair}_INDIUM_GROUND_KEEPOUT"]
    elif fill == "flux_trap_hole":
        placed = {
            "hole_layer": tuple(L[f"{face}_FLUX_TRAP_HOLE"]),
            "hole_shape": "circle",
            "hole_diameter_um": FLUX_TRAP_HOLE_DIAMETER_UM,
            "curve_sampling": "fabrication",
            "lattice": FLUX_TRAP_HOLE_LATTICE,
            "pitch_um": FLUX_TRAP_HOLE_PITCH_UM,
            "row_pitch_um": FLUX_TRAP_HOLE_ROW_PITCH_UM,
            "value_source": "preview_example",
        }
        keepouts = ["DEVICE_KEEPOUT", f"{face}_FLUX_TRAP_KEEPOUT"]
        if pair is not None:
            keepouts += [f"{pair}_INDIUM_BUMP", f"{pair}_UNDER_BUMP"]
    else:
        raise ValueError(f"fill must be 'indium_ground_bump' or 'flux_trap_hole', got {fill!r}.")
    records = []
    for name in keepouts:
        keepout_class = next(suffix for suffix in _KEEPOUT_CONSUMERS if name.endswith(suffix))
        consumers = _KEEPOUT_CONSUMERS[keepout_class]
        records.append({"name": name, "layer": tuple(L[name]), "consumers": consumers})
    return {
        "schema_version": 1,
        **placed,
        "lattice_origin_um": (0.0, 0.0),
        "keepout_records": tuple(records),
    }


def _zmin_from_face(*, face_z: float, outward: int, offset: float, thickness: float) -> float:
    if outward not in {-1, 1}:
        raise ValueError(f"outward must be -1 or +1, got {outward!r}.")
    if outward > 0:
        return face_z + offset
    return face_z - offset - thickness


def _derived_m1_layer(
    *,
    domain_layer: Layer,
    etch_layer: Layer,
    hole_layer: Layer,
    draw_layer: Layer,
) -> DerivedLayer:
    """Return DOMAIN - ((ETCH | FLUX_TRAP_HOLE) - DRAW).

    Flux-trap holes remove metal as the etch does, and DRAW protects drawn
    metal from both. With no hole polygons the region is DOMAIN - (ETCH - DRAW).
    """
    return DerivedLayer(
        layer1=LogicalLayer(layer=domain_layer),
        layer2=DerivedLayer(
            layer1=DerivedLayer(
                layer1=LogicalLayer(layer=etch_layer),
                layer2=LogicalLayer(layer=hole_layer),
                operation="or",
            ),
            layer2=LogicalLayer(layer=draw_layer),
            operation="not",
        ),
        operation="not",
    )


def _with_physical_layer(
    level: LayerLevel,
    *,
    physical_layer_id: str,
    gds_pair: Layer,
    feature_kind: str,
    attachment_face: str | None = None,
) -> LayerLevel:
    """Attach source-owned plain physical facts without importing a runtime."""
    film = feature_kind in {"stack_film", "local_film"}
    dimensions = (
        {"normal_thickness_um": level.thickness, "axis_in_layer_stack_frame": [0, 0, 1]}
        if film
        else {"axial_span_um": level.thickness}
    )
    contact_facts: dict[str, Any] = {"layer_attachment_face": attachment_face}
    if attachment_face is not None:
        contact_facts.update(
            geometric_face_normal_in_layer_stack_frame=(
                [0, 0, -1] if attachment_face == "lower" else [0, 0, 1]
            ),
            plane_endpoint=(
                "source_interval_um[0]" if attachment_face == "lower" else "source_interval_um[1]"
            ),
        )
    level.info["physical_layer"] = {
        "physical_layer_id": physical_layer_id,
        "source_level_id": level.name,
        "source_level_and_gds_pair": {"positive_or_logical_output_pair": list(gds_pair)},
        "source_interval_um": [level.zmin, level.zmin + level.thickness],
        "material_id": level.material,
        "feature_kind": feature_kind,
        "physical_dimensions": dimensions,
        "source_contact_facts": contact_facts,
        "actual_entity_contact_graph": None,
    }
    return level


_FEATURE_KINDS = frozenset({"finite_volume", "stack_film", "local_film"})
_ATTACHMENT_FACES = frozenset({"lower", "upper"})


def custom_layer_level(
    name: str,
    *,
    gds_pair: Layer,
    zmin: float,
    thickness: float,
    material: str,
    mesh_order: int,
    feature_kind: str = "finite_volume",
    attachment_face: str | None = None,
    physical_layer_id: str | None = None,
    info: Mapping[str, Any] | None = None,
) -> LayerLevel:
    """Return a user-defined level with the same ``physical_layer`` facts as M1-M4.

    ``zmin`` and ``thickness`` set both the level and
    ``info["physical_layer"]["source_interval_um"]``, so they cannot disagree.
    ``info`` carries the other typed fields the level needs (for example
    ``simulation_role``); it must not contain ``physical_layer``.
    """
    if not isfinite(zmin):
        raise ValueError(f"zmin must be finite, got {zmin!r}.")
    if not isfinite(thickness) or thickness <= 0:
        raise ValueError(f"thickness must be a positive finite number, got {thickness!r}.")
    if feature_kind not in _FEATURE_KINDS:
        raise ValueError(
            f"feature_kind must be one of {sorted(_FEATURE_KINDS)}, got {feature_kind!r}."
        )
    if attachment_face is not None and attachment_face not in _ATTACHMENT_FACES:
        raise ValueError(
            f"attachment_face must be 'lower', 'upper' or None, got {attachment_face!r}."
        )
    level_info = dict(info or {})
    if "physical_layer" in level_info:
        raise ValueError("info must not contain 'physical_layer'; custom_layer_level builds it.")
    level = LayerLevel(
        name=name,
        layer=LogicalLayer(layer=gds_pair),
        zmin=zmin,
        thickness=thickness,
        material=material,
        mesh_order=mesh_order,
        info=level_info,
    )
    return _with_physical_layer(
        level,
        physical_layer_id=physical_layer_id or f"custom:{name}",
        gds_pair=gds_pair,
        feature_kind=feature_kind,
        attachment_face=attachment_face,
    )


def _volume_level(
    *,
    name: str,
    layer: Layer,
    zmin: float,
    thickness: float,
    material: str,
    mesh_order: int,
    info: dict[str, Any],
) -> LayerLevel:
    """Return a finite-volume level whose GDS pair is ``layer``."""
    level = LayerLevel(
        name=name,
        layer=layer,
        thickness=thickness,
        zmin=zmin,
        material=material,
        mesh_order=mesh_order,
        info=info,
    )
    return _with_physical_layer(
        level,
        physical_layer_id=f"orcapen_sc_pdk:{name}",
        gds_pair=layer,
        feature_kind="finite_volume",
    )


def _metal_level(face: _Face, metal: _Metal, info: dict[str, Any]) -> LayerLevel:
    """Return M1 as DOMAIN - ((ETCH | FLUX_TRAP_HOLE) - DRAW), or M2-M4 as DRAW - ETCH."""
    name = f"{face.name}_M{metal.level}"
    draw_layer = L[f"{name}_DRAW"]
    etch_layer = L[f"{name}_ETCH"]
    if metal.level == 1:
        layer: DerivedLayer = _derived_m1_layer(
            domain_layer=L[f"{face.name}_M1_DOMAIN"],
            etch_layer=etch_layer,
            hole_layer=L[f"{face.name}_FLUX_TRAP_HOLE"],
            draw_layer=draw_layer,
        )
        mesh_order = _MESH_ORDER_BASE["M1"] + face.index
        # Route A collapses this film to a sheet; Route B keeps a finite shell.
        feature_kind = "stack_film"
        attachment_face: str | None = "lower" if face.outward == 1 else "upper"
    else:
        layer = DerivedLayer(
            layer1=LogicalLayer(layer=draw_layer),
            layer2=LogicalLayer(layer=etch_layer),
            operation="not",
        )
        mesh_order = _M2_M4_MESH_ORDER_BASE + 3 * face.index + metal.level - 2
        # A finite volume keeps its thickness in every SCGSim route.
        feature_kind = "finite_volume"
        attachment_face = None
    level = LayerLevel(
        name=name,
        layer=layer,
        derived_layer=LogicalLayer(layer=draw_layer),
        thickness=metal.thickness_um,
        zmin=_zmin_from_face(
            face_z=face.z_um,
            outward=face.outward,
            offset=metal.offset_um,
            thickness=metal.thickness_um,
        ),
        material="Al",
        mesh_order=mesh_order,
        info=info,
    )
    return _with_physical_layer(
        level,
        physical_layer_id=f"orcapen_sc_pdk:{name}",
        gds_pair=draw_layer,
        feature_kind=feature_kind,
        attachment_face=attachment_face,
    )


def _face_layer_level(
    *,
    name: str,
    layer: Layer,
    face_z: float,
    outward: int,
    offset: float,
    thickness: float,
    material: str,
    physical_layer_id: str,
    feature_kind: str,
    attachment_face: str | None,
    mesh_order: int,
    info: dict[str, Any],
) -> LayerLevel:
    level = LayerLevel(
        name=name,
        layer=layer,
        thickness=thickness,
        zmin=_zmin_from_face(
            face_z=face_z,
            outward=outward,
            offset=offset,
            thickness=thickness,
        ),
        material=material,
        mesh_order=mesh_order,
        info=info,
    )
    return _with_physical_layer(
        level,
        physical_layer_id=physical_layer_id,
        gds_pair=layer,
        feature_kind=feature_kind,
        attachment_face=attachment_face,
    )


def _airbridge_levels(face: _Face) -> dict[str, LayerLevel]:
    """Return the airbridge pier and deck of a face."""
    prefix = face.name
    m1_thickness = face.m1_thickness_um
    levels: dict[str, LayerLevel] = {}
    airbridge_process = {
        "model": "nominal_rectangular_prisms",
        "gap_above_base_metal_um": AIRBRIDGE_VIA_THICKNESS_UM,
        "deck_thickness_um": AIRBRIDGE_THICKNESS_UM,
        "base_metal_thickness_um": m1_thickness,
        "material_id": "Al",
        "die": f"D{face.die}",
        "face": face.side,
        "outward": face.outward,
        "placement_authority": "human_selected_nominal_gap_above_base_metal",
        "source_doi": "10.1063/1.4863745",
        "source_url": "https://clelandlab.uchicago.edu/pdf/chen%20airbridges%20apl%202014.pdf",
        "supplement_url": "https://web.physics.ucsb.edu/~martinisgroup/papers/Chen2013supp.pdf",
        "source_scope": "3 um scaffold/separation and 300 nm Al; not footprint or arch geometry",
    }
    levels[f"{prefix}_AIRBRIDGE_VIA"] = _face_layer_level(
        name=f"{prefix}_AIRBRIDGE_VIA",
        layer=L[f"{prefix}_AB_VIA"],
        face_z=face.z_um,
        outward=face.outward,
        offset=m1_thickness,
        thickness=AIRBRIDGE_VIA_THICKNESS_UM,
        material="Al",
        physical_layer_id=f"orcapen_sc_pdk:{prefix}_AIRBRIDGE_VIA",
        feature_kind="finite_volume",
        attachment_face=None,
        mesh_order=_MESH_ORDER_BASE["AIRBRIDGE_VIA"] + face.index,
        info={
            "simulation_role": "conductor",
            "layer_type": "via",
            "part_role": "airbridge_post",
            "airbridge_part": "pier",
            "geometry": {"geometry_source": "gds_polygon"},
            "airbridge_process": airbridge_process,
        },
    )
    levels[f"{prefix}_AIRBRIDGE"] = _face_layer_level(
        name=f"{prefix}_AIRBRIDGE",
        layer=L[f"{prefix}_AB_DRAW"],
        face_z=face.z_um,
        outward=face.outward,
        offset=m1_thickness + AIRBRIDGE_VIA_THICKNESS_UM,
        thickness=AIRBRIDGE_THICKNESS_UM,
        material="Al",
        physical_layer_id=f"orcapen_sc_pdk:{prefix}_AIRBRIDGE",
        feature_kind="local_film",
        attachment_face="lower" if face.side == "TOP" else "upper",
        mesh_order=_MESH_ORDER_BASE["AIRBRIDGE"] + face.index,
        info={
            "simulation_role": "conductor",
            "layer_type": "conductor",
            "part_role": "airbridge_deck",
            "airbridge_part": "deck",
            "geometry": {"geometry_source": "gds_polygon"},
            "airbridge_process": airbridge_process,
        },
    )
    return levels


def _face_layer_levels(face: _Face, gap: _Gap | None) -> dict[str, LayerLevel]:
    """Return a face's M1-M4, airbridge pier and deck, and locator sheet.

    ``gap`` is the cavity the face looks into, or None for an outer face. M1
    of a face toward another die carries the face-ground-mask recipe; SCGSim
    reads typed LayerLevel.info, and names are display-only. The recipe's
    ground is the die face minus the face's ground mask; SCGSim cuts no
    terminal or other conductor out of it, and its Simulation DRC refuses one
    that overlaps it. Every face's M1 carries the fill spec of its flux-trap
    holes.
    """
    prefix = face.name
    m1_thickness = face.m1_thickness_um
    levels: dict[str, LayerLevel] = {}
    for metal in face.metals:
        info: dict[str, Any] = {}
        if metal.level == 1 and gap is not None:
            info = {
                "simulation_role": "conductor",
                "layer_type": "conductor",
                "part_role": "face_metal",
                "host_void_semantic_id": gap.name,
                "geometry": {
                    "geometry_source": "die_face_minus_ground_mask",
                    "plane_bounds_ref": f"D{face.die}_SUBSTRATE",
                    # The pair SCGSim reads the holes from; whether a
                    # simulation cuts them from the plane is its option.
                    "flux_trap_hole_layer": tuple(L[f"{prefix}_FLUX_TRAP_HOLE"]),
                },
            }
        elif metal.level > 1:
            info = {
                "simulation_role": "conductor",
                "layer_type": "conductor",
                "part_role": "face_metal",
                **({"host_void_semantic_id": gap.name} if gap is not None else {}),
                "geometry": {"geometry_source": "gds_polygon"},
            }
        if metal.level == 1:
            pair = None if gap is None else f"D{gap.lower}_D{gap.lower + 1}"
            info["flux_trap_hole_fill_spec"] = _ground_fill_spec("flux_trap_hole", prefix, pair)
        levels[f"{prefix}_M{metal.level}"] = _metal_level(face, metal, info)

    # Airbridges stand on the M1 surface; M2-M4 below a pier do not raise the deck.
    if face.has_airbridge:
        levels.update(_airbridge_levels(face))
    levels[f"{prefix}_SIM_BOUNDARY"] = LayerLevel(
        name=f"{prefix}_SIM_BOUNDARY",
        layer=L[f"{prefix}_SIM_BOUNDARY"],
        thickness=0.0,
        zmin=face.z_um + face.outward * m1_thickness / 2,
        material="vacuum",
        mesh_order=_MESH_ORDER_BASE["SIM_BOUNDARY"] + face.index,
    )
    return levels


def _tsv_level(die: _Die, side: str) -> LayerLevel:
    name = f"D{die.index}_{side}_TSV"
    face = die.top if side == "TOP" else die.bottom
    return _volume_level(
        name=name,
        layer=L[name],
        zmin=die.zmin_um,
        thickness=die.thickness_um,
        material="TiN",
        mesh_order=_MESH_ORDER_BASE["TSV"] + face.index,
        info={
            "simulation_role": "conductor",
            "layer_type": "via",
            "die": f"D{die.index}",
            "substrate_level_id": f"D{die.index}_SUBSTRATE",
            "contact_level_ids": [f"D{die.index}_BOTTOM_M1", f"D{die.index}_TOP_M1"],
            "physical_model": "finite_through_substrate_solid",
        },
    )


def _bump_levels(gap: _Gap, lower: _Die) -> dict[str, LayerLevel]:
    """Return the bump body from M1 to the facing M1, and its excluded UBM."""
    pair = f"D{gap.lower}_D{gap.lower + 1}"
    m1_thickness = lower.top.m1_thickness_um
    return {
        f"{pair}_INDIUM_BUMP": _volume_level(
            name=f"{pair}_INDIUM_BUMP",
            layer=L[f"{pair}_INDIUM_BUMP"],
            zmin=gap.zmin_um + m1_thickness,
            thickness=gap.metal_face_gap_um,
            material="In",
            mesh_order=_MESH_ORDER_BASE["INDIUM_BUMP"] + gap.lower,
            info={
                "simulation_role": "conductor",
                "layer_type": "via",
                "part_role": "bump_body",
                "host_void_semantic_id": gap.name,
                "geometry": {
                    "geometry_source": "gds_polygon",
                    "split_polygons_as_entities": True,
                },
                "ground_bump_fill_spec": _ground_fill_spec(
                    "indium_ground_bump", f"D{gap.lower}_TOP", pair
                ),
            },
        ),
        # Typed bump stays finite shell in Route A/B.
        # UBM is explicitly excluded and emits no SGB entity.
        f"{pair}_UNDER_BUMP": LayerLevel(
            name=f"{pair}_UNDER_BUMP",
            layer=L[f"{pair}_UNDER_BUMP"],
            thickness=m1_thickness,
            zmin=gap.zmin_um,
            material="In",
            mesh_order=_MESH_ORDER_BASE["UNDER_BUMP"] + gap.lower,
            info={
                "exclude_from_simulation": True,
            },
        ),
    }


def _solution_region_info(*, include: bool = True) -> dict[str, Any]:
    return {"simulation_role": "solution_region", "include_in_component_simulation": include}


def _stack_levels(plan: _StackPlan) -> dict[str, LayerLevel]:
    """Return every level of ``plan``: regions, faces, TSVs, then bumps."""
    last = plan.dies[-1]
    levels = {
        f"D{die.index}_SUBSTRATE": _volume_level(
            name=f"D{die.index}_SUBSTRATE",
            layer=L[f"D{die.index}_SUBSTRATE_AREA"],
            zmin=die.zmin_um,
            thickness=die.thickness_um,
            material="Si",
            mesh_order=_MESH_ORDER_BASE["SUBSTRATE"] + die.index,
            info=_solution_region_info(),
        )
        for die in plan.dies
    }
    for gap in plan.gaps:
        levels[gap.name] = _volume_level(
            name=gap.name,
            layer=L[f"{gap.name}_AREA"],
            zmin=gap.zmin_um,
            thickness=gap.thickness_um,
            material="vacuum",
            mesh_order=_MESH_ORDER_BASE["GAP"] + gap.lower,
            info=_solution_region_info(),
        )
    levels["OUTER_VACUUM"] = _volume_level(
        name="OUTER_VACUUM",
        layer=L.OUTER_VACUUM_AREA,
        zmin=last.top.z_um,
        thickness=OUTER_VACUUM_THICKNESS_UM,
        material="vacuum",
        mesh_order=_MESH_ORDER_BASE["OUTER_VACUUM"],
        info={**_solution_region_info(include=False), "is_airbox": True},
    )
    for die in plan.dies:
        below = plan.gaps[die.index - 1] if die.index > 0 else None
        above = plan.gaps[die.index] if die.index < len(plan.gaps) else None
        levels.update(_face_layer_levels(die.bottom, below))
        levels.update(_face_layer_levels(die.top, above))
    # A die carries a TSV level on each face toward another die.
    for die in plan.dies:
        for side, gap_index in (("TOP", die.index), ("BOTTOM", die.index - 1)):
            if 0 <= gap_index < len(plan.gaps):
                levels[f"D{die.index}_{side}_TSV"] = _tsv_level(die, side)
    for gap in plan.gaps:
        levels.update(_bump_levels(gap, plan.dies[gap.lower]))
    return levels


def get_layer_stack(dies: int = 2, *, overrides: LayerStackOverrides | None = None) -> LayerStack:
    """Return the die and face aware stack of D0 to D(dies - 1).

    Each face carries M1-M4, airbridge pier and deck, and a locator sheet; each
    die pair has a vacuum gap, an indium bump body and its UBM. ``overrides``
    sets thickness (M1-M4, substrate), spacing (M2-M4, above the level below)
    and the M1-to-M1 metal_face_gap of a die pair; the builder moves every
    level above and keeps each level's physical_layer facts consistent.
    Thickness 0 marks an M2-M4 level, or the whole airbridge (pier and deck,
    key D{n}_{BOTTOM|TOP}_AIRBRIDGE), as absent: it is left out of the stack
    and of the gap check. M2-M4 can be absent only from the top down (M4, or
    M3 and M4, or M2-M4). Defaults are the nominal D0/D1 values for every die.
    A face whose present M2-M4 or airbridge reach past the facing substrate
    face (metal_face_gap plus the facing M1) is an error.

    Example:
        get_layer_stack(3, overrides={"D0_TOP_M2": {"thickness": 4.0}})
    """
    if isinstance(dies, bool) or not isinstance(dies, int) or not 2 <= dies <= MAX_DIES:
        raise ValueError(
            f"dies must be an integer from 2 to {MAX_DIES}, got {dies!r}; "
            "use get_single_die_layer_stack() for one die."
        )
    plan = _stack_plan(dies, _override_values(overrides, _override_fields(dies)))
    _check_faces_fit_gaps(plan)
    return LayerStack(layers=_stack_levels(plan))


def get_layer_views() -> LayerViews:
    """Return package layer views from the YAML layer-display source."""

    return LayerViews(PATH.lyp_yaml)


LAYER_STACK = get_layer_stack()
LAYER_VIEWS = get_layer_views()
LAYER_CONNECTIVITY: list[ConnectivitySpec] = [
    ("D0_BOTTOM_M1_DRAW", "D0_TOP_TSV", "D0_TOP_M1_DRAW"),
    ("D1_BOTTOM_M1_DRAW", "D1_BOTTOM_TSV", "D1_TOP_M1_DRAW"),
    ("D0_TOP_M1_DRAW", "D0_D1_INDIUM_BUMP", "D1_BOTTOM_M1_DRAW"),
    ("D0_TOP_M1_DRAW", "D0_TOP_AB_DRAW", "D0_TOP_M1_DRAW"),
    ("D1_BOTTOM_M1_DRAW", "D1_BOTTOM_AB_DRAW", "D1_BOTTOM_M1_DRAW"),
]


def get_two_die_flip_chip_layer_stack() -> LayerStack:
    """Return the explicit two-die flip-chip stack."""

    return LAYER_STACK


_SINGLE_DIE_METALS = tuple(f"D0_TOP_M{level}" for level in _METAL_LEVELS)


def get_single_die_layer_stack(
    *,
    include_airbridges: bool = False,
    overrides: LayerStackOverrides | None = None,
) -> LayerStack:
    """Select the public D0 substrate, top M1-M4 and locator sheet for one die.

    Physical dimensions and materials remain the PDK facts. There is no upper
    die or interdie cavity: SCGSim owns the surrounding vacuum envelope.
    Opt in to the nominal D0 top airbridge pier and deck levels. ``overrides``
    accepts the D0_SUBSTRATE and D0_TOP_M1-M4 settings of get_layer_stack();
    with no upper die, the metal height has no gap limit. Returned levels are
    new objects.
    """
    fields = {
        name: accepted
        for name, accepted in _override_fields(1).items()
        if name == "D0_SUBSTRATE" or name in _SINGLE_DIE_METALS or name == "D0_TOP_AIRBRIDGE"
    }
    plan = _stack_plan(2, _override_values(overrides, fields))
    stack_levels = _stack_levels(plan)
    metals = [f"D0_TOP_M{metal.level}" for metal in plan.dies[0].top.metals]
    names = ["D0_SUBSTRATE", *metals, "D0_TOP_SIM_BOUNDARY"]
    if include_airbridges and plan.dies[0].top.has_airbridge:
        names += ["D0_TOP_AIRBRIDGE_VIA", "D0_TOP_AIRBRIDGE"]
    levels = {name: stack_levels[name] for name in names}
    for name in metals:
        levels[name].info.pop("host_void_semantic_id", None)
    return LayerStack(layers=levels)


LAYER_STACK_FLIP_CHIP = get_two_die_flip_chip_layer_stack()

cross_sections: dict[str, Callable[..., CrossSection]] = {}
_cross_section_default_names: dict[str, str] = {}


def xsection(func: Callable[..., CrossSection]) -> Callable[..., CrossSection]:
    """Register a public cross-section with stable default naming."""

    default_cross_section = func()
    _cross_section_default_names[default_cross_section.name] = func.__name__

    @wraps(func)
    def decorated_cross_section(**kwargs: Any) -> CrossSection:
        cross_section = func(**kwargs)
        if cross_section.name in _cross_section_default_names:
            cross_section._name = _cross_section_default_names[cross_section.name]
        return cross_section

    cross_sections[func.__name__] = decorated_cross_section
    return decorated_cross_section


CPW_ETCH_NEG = "cpw_etch_neg"
CPW_DRAW = "cpw_draw"
CPW_ETCH_POS = "cpw_etch_pos"
CPW_GROUND_MASK = "cpw_ground_mask"


@xsection
def coplanar_waveguide(
    width: float = 10.0,
    gap: float = 6.0,
    draw_layer: LayerSpec = LAYER.D0_TOP_M1_DRAW,
    etch_layer: LayerSpec = LAYER.D0_TOP_M1_ETCH,
    ground_mask_layer: LayerSpec = LAYER.D0_TOP_GROUND_MASK,
    radius: float | None = 100.0,
) -> CrossSection:
    """Return the public CPW cross-section with named DRAW/ETCH/MASK sections."""

    if width <= 0:
        raise ValueError(f"width must be positive, got {width!r}.")
    if gap <= 0:
        raise ValueError(f"gap must be positive, got {gap!r}.")

    etch_offset = width / 2 + gap / 2
    ground_mask_width = width + 2 * gap

    etch_neg = gf.Section(
        width=gap,
        offset=-etch_offset,
        layer=etch_layer,
        name=CPW_ETCH_NEG,
    )
    etch_pos = gf.Section(
        width=gap,
        offset=etch_offset,
        layer=etch_layer,
        name=CPW_ETCH_POS,
    )
    ground_mask = gf.Section(
        width=ground_mask_width,
        offset=0.0,
        layer=ground_mask_layer,
        name=CPW_GROUND_MASK,
    )

    return gf.cross_section.cross_section(
        width=width,
        layer=draw_layer,
        main_section_name=CPW_DRAW,
        sections=(etch_neg, etch_pos, ground_mask),
        radius=radius,
    )


def n_trace_coplanar_waveguide(
    trace_widths: tuple[float, ...] = (7.0, 7.0),
    trace_gaps: tuple[float, ...] = (6.0, 6.0),
    inter_trace_ground_widths: tuple[float, ...] = (3.0,),
    *,
    trace_names: tuple[str, ...] | None = None,
    draw_layer: LayerSpec = LAYER.D0_TOP_M1_DRAW,
    etch_layer: LayerSpec = LAYER.D0_TOP_M1_ETCH,
    ground_mask_layer: LayerSpec = LAYER.D0_TOP_GROUND_MASK,
    radius: float | None = 100.0,
) -> CrossSection:
    """Return a multi-trace coplanar-waveguide cross-section with named traces."""

    n_traces = len(trace_widths)
    if n_traces < 2:
        raise ValueError(
            f"n_trace_coplanar_waveguide requires at least two traces, got {n_traces!r}."
        )
    if len(trace_gaps) != n_traces:
        raise ValueError(
            "trace_widths and trace_gaps must have the same length, "
            f"got {n_traces!r} and {len(trace_gaps)!r}."
        )
    if len(inter_trace_ground_widths) != n_traces - 1:
        raise ValueError(
            "inter_trace_ground_widths must contain exactly one value between traces, "
            f"got {len(inter_trace_ground_widths)!r} for {n_traces!r} traces."
        )

    trace_widths_f = tuple(float(value) for value in trace_widths)
    trace_gaps_f = tuple(float(value) for value in trace_gaps)
    inter_trace_ground_widths_f = tuple(float(value) for value in inter_trace_ground_widths)
    for label, values in (
        ("trace_widths", trace_widths_f),
        ("trace_gaps", trace_gaps_f),
        ("inter_trace_ground_widths", inter_trace_ground_widths_f),
    ):
        for index, value in enumerate(values):
            if not isfinite(value) or value <= 0:
                raise ValueError(
                    f"{label}[{index}] must be finite and greater than 0, got {value!r}."
                )
    if radius is not None and (not isfinite(radius) or radius <= 0):
        raise ValueError(f"radius must be finite and greater than 0, got {radius!r}.")

    if trace_names is None:
        trace_names = tuple(f"t{i + 1}" for i in range(n_traces))
    else:
        trace_names = tuple(trace_names)
    if len(trace_names) != n_traces:
        raise ValueError(
            f"trace_names must contain exactly {n_traces} names, got {len(trace_names)!r}."
        )
    for trace_name in trace_names:
        if not isinstance(trace_name, str) or not trace_name.strip():
            raise ValueError("trace_names must be non-empty strings.")
    if len(set(trace_names)) != n_traces:
        raise ValueError("trace_names must be unique.")

    total_footprint_width = (
        2 * sum(trace_gaps_f) + sum(trace_widths_f) + sum(inter_trace_ground_widths_f)
    )
    section_centers = -total_footprint_width / 2

    first_trace_name = trace_names[0]
    first_left_gap = trace_gaps_f[0]
    first_trace_width = trace_widths_f[0]
    sections: list[gf.Section] = [
        gf.Section(
            width=first_left_gap,
            offset=-(section_centers + first_left_gap / 2),
            layer=etch_layer,
            name=f"{first_trace_name}_s_neg",
        )
    ]
    section_centers += first_left_gap
    first_trace_offset = -(section_centers + first_trace_width / 2)
    section_centers += first_trace_width
    sections.append(
        gf.Section(
            width=first_trace_width + 2 * first_left_gap,
            offset=first_trace_offset,
            layer=ground_mask_layer,
            name=CPW_GROUND_MASK,
        )
    )
    sections.append(
        gf.Section(
            width=first_left_gap,
            offset=-(section_centers + first_left_gap / 2),
            layer=etch_layer,
            name=f"{first_trace_name}_s_pos",
        )
    )
    section_centers += first_left_gap
    if n_traces > 1:
        section_centers += inter_trace_ground_widths_f[0]

    for trace_index in range(1, n_traces):
        left_gap = trace_gaps_f[trace_index]
        trace_width = trace_widths_f[trace_index]
        trace_name = trace_names[trace_index]
        sections.append(
            gf.Section(
                width=left_gap,
                offset=-(section_centers + left_gap / 2),
                layer=etch_layer,
                name=f"{trace_name}_s_neg",
            )
        )
        section_centers += left_gap
        sections.append(
            gf.Section(
                width=trace_width,
                offset=-(section_centers + trace_width / 2),
                layer=draw_layer,
                name=trace_name,
                port_names=(f"{trace_name}_o1", f"{trace_name}_o2"),
            )
        )
        trace_offset = -(section_centers + trace_width / 2)
        sections.append(
            gf.Section(
                width=trace_width + 2 * left_gap,
                offset=trace_offset,
                layer=ground_mask_layer,
                name=f"{trace_name}_ground_mask",
            )
        )
        section_centers += trace_width
        sections.append(
            gf.Section(
                width=left_gap,
                offset=-(section_centers + left_gap / 2),
                layer=etch_layer,
                name=f"{trace_name}_s_pos",
            )
        )
        section_centers += left_gap
        if trace_index < n_traces - 1:
            inter_ground = inter_trace_ground_widths_f[trace_index]
            section_centers += inter_ground
    return gf.cross_section.cross_section(
        width=trace_widths_f[0],
        layer=draw_layer,
        offset=first_trace_offset,
        main_section_name=trace_names[0],
        port_names=(f"{trace_names[0]}_o1", f"{trace_names[0]}_o2"),
        sections=tuple(sections),
        radius=radius,
    )


cross_sections["n_trace_coplanar_waveguide"] = n_trace_coplanar_waveguide

cpw = coplanar_waveguide
etch = etch_only = partial(
    coplanar_waveguide,
    draw_layer=LAYER.D0_TOP_M1_ETCH,
    etch_layer=LAYER.D0_TOP_M1_ETCH,
    ground_mask_layer=LAYER.D0_TOP_M1_ETCH,
)


@xsection
def cpw_2dot7_4_2dot7(
    width: float = 4.0,
    draw_layer: LayerSpec = LAYER.D0_TOP_M1_DRAW,
    etch_layer: LayerSpec = LAYER.D0_TOP_M1_ETCH,
    ground_mask_layer: LayerSpec = LAYER.D0_TOP_GROUND_MASK,
    radius: float | None = 100.0,
) -> CrossSection:
    """Return a symmetric CPW cross-section with 2.7-4-2.7 widths."""

    return coplanar_waveguide(
        width=width,
        gap=2.7,
        draw_layer=draw_layer,
        etch_layer=etch_layer,
        ground_mask_layer=ground_mask_layer,
        radius=radius,
    )


@xsection
def cpw_6_10_6(
    width: float = 10.0,
    draw_layer: LayerSpec = LAYER.D0_TOP_M1_DRAW,
    etch_layer: LayerSpec = LAYER.D0_TOP_M1_ETCH,
    ground_mask_layer: LayerSpec = LAYER.D0_TOP_GROUND_MASK,
    radius: float | None = 100.0,
) -> CrossSection:
    """Return a symmetric CPW cross-section with 6-10-6 widths."""

    return coplanar_waveguide(
        width=width,
        gap=6.0,
        draw_layer=draw_layer,
        etch_layer=etch_layer,
        ground_mask_layer=ground_mask_layer,
        radius=radius,
    )


@xsection
def cpw_6_7_6(
    width: float = 7.0,
    draw_layer: LayerSpec = LAYER.D0_TOP_M1_DRAW,
    etch_layer: LayerSpec = LAYER.D0_TOP_M1_ETCH,
    ground_mask_layer: LayerSpec = LAYER.D0_TOP_GROUND_MASK,
    radius: float | None = 100.0,
) -> CrossSection:
    """Return a symmetric CPW cross-section with 6-7-6 widths."""

    return coplanar_waveguide(
        width=width,
        gap=6.0,
        draw_layer=draw_layer,
        etch_layer=etch_layer,
        ground_mask_layer=ground_mask_layer,
        radius=radius,
    )


@xsection
def coupled_cpw_w7_s6_d3(
    *,
    trace_names: tuple[str, ...] | None = None,
    draw_layer: LayerSpec = LAYER.D0_TOP_M1_DRAW,
    etch_layer: LayerSpec = LAYER.D0_TOP_M1_ETCH,
    ground_mask_layer: LayerSpec = LAYER.D0_TOP_GROUND_MASK,
    radius: float | None = 100.0,
) -> CrossSection:
    """Return a thin two-trace coupled-coplanar-waveguide cross-section."""

    return n_trace_coplanar_waveguide(
        trace_widths=(7.0, 7.0),
        trace_gaps=(6.0, 6.0),
        inter_trace_ground_widths=(3.0,),
        trace_names=trace_names,
        draw_layer=draw_layer,
        etch_layer=etch_layer,
        ground_mask_layer=ground_mask_layer,
        radius=radius,
    )


@xsection
def cpw_15_5_15(
    width: float = 5.0,
    gap: float = 15.0,
    draw_layer: LayerSpec = LAYER.D1_BOTTOM_M1_DRAW,
    etch_layer: LayerSpec = LAYER.D1_BOTTOM_M1_ETCH,
    ground_mask_layer: LayerSpec = LAYER.D1_BOTTOM_GROUND_MASK,
    radius: float | None = 100.0,
) -> CrossSection:
    """Return the floating-coupler CPW cross-section with 15-5-15 widths."""

    return coplanar_waveguide(
        width=width,
        gap=gap,
        draw_layer=draw_layer,
        etch_layer=etch_layer,
        ground_mask_layer=ground_mask_layer,
        radius=radius,
    )


@xsection
def launcher_cross_section_big() -> CrossSection:
    """Return a large CPW cross-section for launcher geometry."""

    return coplanar_waveguide(
        width=200.0,
        gap=110.0,
        etch_layer=LAYER.D0_TOP_M1_ETCH,
    )


@xsection
def josephson_junction_cross_section_wide() -> CrossSection:
    """Return the wide Josephson junction wire cross-section."""

    return gf.cross_section.cross_section(
        width=0.2,
        layer=LAYER.D0_TOP_JJ_DRAW,
    )


@xsection
def josephson_junction_cross_section_narrow() -> CrossSection:
    """Return the narrow Josephson junction wire cross-section."""

    return gf.cross_section.cross_section(
        width=0.09,
        layer=LAYER.D0_TOP_JJ_DRAW,
    )


@xsection
def microstrip(
    width: float = 10.0,
    layer: LayerSpec = "D0_TOP_M1_DRAW",
) -> CrossSection:
    """Return an additive metal cross-section."""

    return gf.cross_section.cross_section(
        width=width,
        layer=layer,
    )


strip = strip_metal = microstrip

# GDSFactory's routers default to a cell named "straight", which this PDK no
# longer has (#103), so the strategies that use it bind GDSFactory's own straight.
# The s-bend and all-angle strategies likewise bind GDSFactory's `bend_s` and
# `straight_all_angle` and `bend_circular_all_angle`, which the PDK lacks (#168).
route_single = route_single_cpw = partial(
    gf.routing.route_single,
    cross_section=cpw,
    bend="bend_circular",
    straight=partial(gf.components.straight, cross_section=cpw),
)
route_bundle = route_bundle_cpw = partial(
    gf.routing.route_bundle,
    cross_section="coplanar_waveguide",
    bend="bend_circular",
    straight=partial(gf.components.straight, cross_section="coplanar_waveguide"),
)
route_single_sbend = route_single_sbend_cpw = partial(
    gf.routing.route_single_sbend,
    cross_section=cpw,
    bend_s=partial(gf.components.bend_s, cross_section=cpw),
)
route_bundle_all_angle = route_bundle_all_angle_cpw = partial(
    gf.routing.route_bundle_all_angle,
    cross_section=cpw,
    separation=3,
    bend=partial(gf.components.bend_circular_all_angle, cross_section=cpw),
    straight=partial(gf.components.straight_all_angle, cross_section=cpw),
)
route_bundle_sbend = route_bundle_sbend_cpw = partial(
    gf.routing.route_bundle_sbend,
    cross_section=cpw,
    bend_s=partial(gf.components.bend_s, cross_section=cpw),
)
route_astar = route_astar_cpw = partial(
    add_bundle_astar,
    layers=["D0_TOP_M1_ETCH"],
    bend="bend_circular",
    straight=partial(gf.components.straight, cross_section="cpw_6_7_6"),
    grid_unit=500,
    spacing=3,
)
routing_strategies: dict[str, Callable[..., object]] = {
    "route_single": route_single,
    "route_single_cpw": route_single_cpw,
    "route_single_sbend": route_single_sbend,
    "route_bundle": route_bundle,
    "route_bundle_cpw": route_bundle_cpw,
    "route_bundle_all_angle": route_bundle_all_angle,
    "route_bundle_all_angle_cpw": route_bundle_all_angle_cpw,
    "route_bundle_sbend": route_bundle_sbend,
    "route_bundle_sbend_cpw": route_bundle_sbend_cpw,
    "route_astar": route_astar,
    "route_astar_cpw": route_astar_cpw,
}

gf.CONF.layer_error_path = L.ERROR_PATH

__all__ = [
    "CPW_DRAW",
    "CPW_ETCH_NEG",
    "CPW_ETCH_POS",
    "CPW_GROUND_MASK",
    "L",
    "LAYER",
    "LAYER_CONNECTIVITY",
    "LAYER_STACK",
    "LAYER_STACK_FLIP_CHIP",
    "LAYER_VIEWS",
    "LEGACY_LAYER_MAP",
    "LEGACY_LAYER_NUMBERS",
    "Layer",
    "LayerMapOrpenSCPDK",
    "LayerSpec",
    "LayerStackOverrides",
    "coplanar_waveguide",
    "n_trace_coplanar_waveguide",
    "coupled_cpw_w7_s6_d3",
    "cpw_15_5_15",
    "cpw_2dot7_4_2dot7",
    "cpw_6_10_6",
    "cpw_6_7_6",
    "cpw",
    "cross_sections",
    "custom_layer_level",
    "etch",
    "etch_only",
    "get_layer_stack",
    "get_layer_views",
    "get_two_die_flip_chip_layer_stack",
    "get_single_die_layer_stack",
    "josephson_junction_cross_section_narrow",
    "josephson_junction_cross_section_wide",
    "launcher_cross_section_big",
    "interface_preset_records",
    "material_alias_records",
    "material_properties",
    "microstrip",
    "remap_legacy_layers",
    "route_astar",
    "route_astar_cpw",
    "route_bundle",
    "route_bundle_all_angle",
    "route_bundle_all_angle_cpw",
    "route_bundle_cpw",
    "route_bundle_sbend",
    "route_bundle_sbend_cpw",
    "route_single",
    "route_single_cpw",
    "route_single_sbend",
    "route_single_sbend_cpw",
    "routing_strategies",
    "strip",
    "strip_metal",
    "xsection",
]
