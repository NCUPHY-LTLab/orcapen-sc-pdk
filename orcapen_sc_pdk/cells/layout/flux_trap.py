"""Flux-trap holes: a lattice of circular holes cut into a face's M1 ground plane.

The holes pin vortices in the ground plane. The PDK owns each face's hole and
keepout layers and the fill spec on the face's M1 level (``tech.py``); a chip
assembly chooses the area and builds the keepout region. Every physical stack
derives M1 as ``DOMAIN - ((ETCH | FLUX_TRAP_HOLE) - DRAW)``, so a hole drawn
here is a gap in the metal.
"""

from math import hypot, isfinite
from typing import Literal

import gdsfactory as gf

import orcapen_sc_pdk.curve_sampling as curves
from orcapen_sc_pdk.tech import (
    FLUX_TRAP_HOLE_DIAMETER_UM,
    FLUX_TRAP_HOLE_LATTICE,
    FLUX_TRAP_HOLE_PITCH_UM,
    FLUX_TRAP_HOLE_ROW_PITCH_UM,
    LAYER,
    Layer,
)

_LATTICES = ("square", "triangular")


@gf.cell(tags=["layout", "ground", "flux_trap"])
def flux_trap_holes(
    width: float = 100.0,
    height: float = 100.0,
    hole_diameter: float = FLUX_TRAP_HOLE_DIAMETER_UM,
    lattice: Literal["square", "triangular"] = FLUX_TRAP_HOLE_LATTICE,
    pitch: float = FLUX_TRAP_HOLE_PITCH_UM,
    row_pitch: float = FLUX_TRAP_HOLE_ROW_PITCH_UM,
    lattice_origin: tuple[float, float] = (0.0, 0.0),
    keepout_region: gf.Region | None = None,
    # Layers
    hole_layer: Layer = LAYER.D0_TOP_FLUX_TRAP_HOLE,
    curve_sampling: curves.CurveSampling = curves.FABRICATION,
) -> gf.Component:
    """Return circular flux-trap holes on a lattice inside a centered area.

    Site ``(i, j)`` lies at ``lattice_origin + (i * pitch, j * row_pitch)``. On
    a ``"triangular"`` lattice odd rows shift by ``pitch / 2``; a ``row_pitch``
    of ``pitch * sqrt(3) / 2`` on the grid gives near-equilateral triangles.
    A site gets a hole when the hole's bounding box lies inside the ``width`` x
    ``height`` area centered on the origin and touches no polygon of
    ``keepout_region``. The caller builds that region from the keepout classes
    of the face's fill spec, grown by the clearance it chooses; ``ground_fill``
    places indium ground bumps first and these holes in the room left.

    Lengths are positive, in um and on the 1 nm grid; ``width``, ``height``
    and, on a triangular lattice, ``pitch`` are whole numbers of 2 nm so the
    area edges and shifted rows stay on the grid. The nearest-neighbour
    distance must exceed ``hole_diameter``, and the holes as drawn, with their
    vertices on the grid, must stay at least 1 nm apart. The defaults are the
    PDK's preview example, not a process value.
    """

    # Inputs
    lengths = {
        "width": width,
        "height": height,
        "hole_diameter": hole_diameter,
        "pitch": pitch,
        "row_pitch": row_pitch,
    }
    for name, value in lengths.items():
        if not isfinite(value) or value <= 0:
            raise ValueError(f"{name} must be finite and greater than 0 um, got {value!r}.")
    if lattice not in _LATTICES:
        raise ValueError(f"lattice must be 'square' or 'triangular', got {lattice!r}.")
    # Grid steps in nm. The area edges sit at half the width and height, and a
    # triangular lattice shifts odd rows by half the pitch. gf.snap.is_on_grid
    # rejects some on-grid floats such as 5.1, so the check counts DBU here.
    positions = {
        **lengths,
        "lattice_origin[0]": lattice_origin[0],
        "lattice_origin[1]": lattice_origin[1],
    }
    steps = dict.fromkeys(positions, 1) | {"width": 2, "height": 2}
    if lattice == "triangular":
        steps["pitch"] = 2
    for name, value in positions.items():
        units = value / (steps[name] * gf.kcl.dbu)
        if abs(units - round(units)) > 1e-6:
            raise ValueError(
                f"{name} must be a whole number of {steps[name]} nm, got {value!r} um."
            )
    # The closest sites: along a row, in the next row and, on a triangular
    # lattice, two rows apart, where the shift repeats at the same x.
    if lattice == "square":
        nearest = min(pitch, row_pitch)
    else:
        nearest = min(pitch, hypot(pitch / 2, row_pitch), 2 * row_pitch)
    if nearest <= hole_diameter:
        raise ValueError(
            f"neighbouring holes {nearest:g} um apart would touch holes {hole_diameter:g} um "
            "wide; raise pitch or row_pitch, or lower hole_diameter."
        )

    # One hole, which every site places
    hole = curves.circle(radius=hole_diameter / 2, layer=hole_layer, sampling=curve_sampling)
    # KLayout regions count DBU; the cell's own lengths are um.
    dbu, to_dbu = gf.kcl.dbu, gf.kcl.to_dbu
    hole_box = hole.dbbox().to_itype(dbu)
    pitch_dbu, row_pitch_dbu = to_dbu(pitch), to_dbu(row_pitch)

    # Holes as drawn: snapping the circle's vertices to the grid can close a gap
    # the nominal check allows, so each nearby site's hole must stay 1 nm away.
    hole_shape = hole.get_region(hole_layer, merge=True)
    for row in (0, 1, 2):
        row_shift = pitch_dbu // 2 if lattice == "triangular" and row % 2 == 1 else 0
        for column in range(-2, 3):
            if row == 0 and column <= 0:
                continue
            offset = (column * pitch_dbu + row_shift, row * row_pitch_dbu)
            neighbour = hole_shape.moved(*offset)
            touching = not hole_shape.interacting(neighbour).is_empty()
            if touching or not hole_shape.separation_check(neighbour, 1).is_empty():
                raise ValueError(
                    f"holes {hole_diameter:g} um wide, drawn on the 1 nm grid, come closer "
                    f"than 1 nm to the hole at ({offset[0] * dbu:g}, {offset[1] * dbu:g}) um; "
                    "raise pitch or row_pitch, or lower hole_diameter."
                )

    # Lattice sites whose centers lie in the area, as hole bounding boxes in DBU
    area = gf.kdb.Box(
        -to_dbu(width / 2), -to_dbu(height / 2), to_dbu(width / 2), to_dbu(height / 2)
    )
    origin_x, origin_y = to_dbu(lattice_origin[0]), to_dbu(lattice_origin[1])
    site_boxes = gf.kdb.Region()
    # Judge each box on its own, even where two boxes touch.
    site_boxes.merged_semantics = False
    first_row = -((origin_y - area.bottom) // row_pitch_dbu)
    last_row = (area.top - origin_y) // row_pitch_dbu
    for row in range(first_row, last_row + 1):
        shifted = lattice == "triangular" and row % 2 == 1
        row_x = origin_x + (pitch_dbu // 2 if shifted else 0)
        first_column = -((row_x - area.left) // pitch_dbu)
        last_column = (area.right - row_x) // pitch_dbu
        for column in range(first_column, last_column + 1):
            site_boxes.insert(
                hole_box.moved(row_x + column * pitch_dbu, origin_y + row * row_pitch_dbu)
            )

    # A site whose box leaves the area or touches a keepout gets no hole
    kept = site_boxes.inside(gf.kdb.Region(area))
    if keepout_region is not None:
        kept = kept.not_interacting(keepout_region)

    # Holes, in row order
    c = gf.Component()
    boxes = sorted(
        (polygon.bbox() for polygon in kept.each()), key=lambda box: (box.bottom, box.left)
    )
    for box in boxes:
        site = ((box.left - hole_box.left) * dbu, (box.bottom - hole_box.bottom) * dbu)
        (c << hole).dmove(site)
    curves.record_sampling(c, curve_sampling)
    return c


if __name__ == "__main__":
    # Imported here so importing a cell module loads neither the preview nor the check.
    from orcapen_sc_pdk.checks import check_simulation_drc
    from orcapen_sc_pdk.pdk import activate
    from orcapen_sc_pdk.preview import show

    RUN_SIMULATION_DRC = False

    activate()
    component = flux_trap_holes()
    show(component)
    if RUN_SIMULATION_DRC:
        check_simulation_drc(component)
