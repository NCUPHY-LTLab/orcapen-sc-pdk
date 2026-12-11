"""Ground-plane fill of one face: indium ground bumps first, then flux-trap holes.

Both fills follow the fill specs in ``tech.py``. Bumps take the ground plane
first; holes go only where the placed bumps and the hole keepouts leave room.
Either fill can be turned off, so one cell gives bumps only, holes only or both.
Whether a simulation cuts the holes is SCGSim's option, not this cell's.
"""

from typing import Literal

import gdsfactory as gf

import orcapen_sc_pdk.curve_sampling as curves
from orcapen_sc_pdk.cells.layout.flux_trap import flux_trap_holes
from orcapen_sc_pdk.cells.layout.indium import indium_ground
from orcapen_sc_pdk.tech import (
    FLUX_TRAP_HOLE_DIAMETER_UM,
    FLUX_TRAP_HOLE_LATTICE,
    FLUX_TRAP_HOLE_PITCH_UM,
    FLUX_TRAP_HOLE_ROW_PITCH_UM,
    INDIUM_BUMP_SIZE_UM,
    LAYER,
    UNDER_BUMP_SIZE_UM,
    Layer,
)


@gf.cell(tags=["layout", "ground", "bump", "indium", "flux_trap"])
def ground_fill(
    width: float = 400.0,
    height: float = 400.0,
    include_indium_bumps: bool = True,
    include_flux_trap_holes: bool = True,
    bump_keepout_region: gf.Region | None = None,
    hole_keepout_region: gf.Region | None = None,
    # Indium ground bumps
    bump_gap: float = 40.0,
    margin: float = 90.0,
    indium_bump_size: float = INDIUM_BUMP_SIZE_UM,
    under_bump_size: float = UNDER_BUMP_SIZE_UM,
    include_under_bump: bool = True,
    # Flux-trap holes
    hole_diameter: float = FLUX_TRAP_HOLE_DIAMETER_UM,
    lattice: Literal["square", "triangular"] = FLUX_TRAP_HOLE_LATTICE,
    pitch: float = FLUX_TRAP_HOLE_PITCH_UM,
    row_pitch: float = FLUX_TRAP_HOLE_ROW_PITCH_UM,
    lattice_origin: tuple[float, float] = (0.0, 0.0),
    # Layers
    indium_bump_layer: Layer = LAYER.D0_D1_INDIUM_BUMP,
    under_bump_layer: Layer = LAYER.D0_D1_UNDER_BUMP,
    hole_layer: Layer = LAYER.D0_TOP_FLUX_TRAP_HOLE,
    curve_sampling: curves.CurveSampling = curves.FABRICATION,
) -> gf.Component:
    """Return a face's ground fill in a centered area: bumps, then holes in the room left.

    The bumps are ``indium_ground`` with the bump settings and
    ``bump_keepout_region``, unchanged by the holes. The holes are
    ``flux_trap_holes`` with the hole settings; a site is skipped when its hole's
    bounding box touches a placed bump body or contact pad, as drawn and with no
    added clearance, or ``hole_keepout_region``. Build each keepout region from
    the records of the fill spec whose consumers name that fill, grown by the
    clearance the design chooses; FLUX_TRAP_KEEPOUT drawn around a bump keeps
    holes further from it.

    Turn ``include_indium_bumps`` or ``include_flux_trap_holes`` off to leave
    that fill out. The defaults are a preview; the bump and hole settings follow
    the two cells, and the hole sizes are the PDK's preview example.
    """

    c = gf.Component()

    # Indium ground bumps, which take the ground plane first
    placed_bumps = gf.kdb.Region()
    if include_indium_bumps:
        bumps = indium_ground(
            width=width,
            height=height,
            bump_gap=bump_gap,
            margin=margin,
            indium_bump_size=indium_bump_size,
            under_bump_size=under_bump_size,
            keepout_region=bump_keepout_region,
            indium_bump_layer=indium_bump_layer,
            under_bump_layer=under_bump_layer,
            include_under_bump=include_under_bump,
            curve_sampling=curve_sampling,
        )
        c << bumps
        placed_bumps = bumps.get_region(indium_bump_layer, merge=True)
        placed_bumps += bumps.get_region(under_bump_layer, merge=True)

    # Flux-trap holes, in the room the bumps and the hole keepouts leave
    if include_flux_trap_holes:
        hole_keepout = placed_bumps.merged()
        if hole_keepout_region is not None:
            hole_keepout += hole_keepout_region
        c << flux_trap_holes(
            width=width,
            height=height,
            hole_diameter=hole_diameter,
            lattice=lattice,
            pitch=pitch,
            row_pitch=row_pitch,
            lattice_origin=lattice_origin,
            keepout_region=hole_keepout,
            hole_layer=hole_layer,
            curve_sampling=curve_sampling,
        )

    curves.record_sampling(c, curve_sampling)
    return c


if __name__ == "__main__":
    # Imported here so importing a cell module loads neither the preview nor the check.
    from orcapen_sc_pdk.checks import check_simulation_drc
    from orcapen_sc_pdk.pdk import activate
    from orcapen_sc_pdk.preview import show

    RUN_SIMULATION_DRC = False

    activate()
    component = ground_fill()
    show(component)
    if RUN_SIMULATION_DRC:
        check_simulation_drc(component)
