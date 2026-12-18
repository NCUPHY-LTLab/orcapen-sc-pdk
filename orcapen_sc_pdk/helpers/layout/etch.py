"""Etch-layer construction helpers for public layout components."""

from __future__ import annotations

import gdsfactory as gf
from gdsfactory.typings import LayerSpec


def add_etch_for_component(
    component: gf.Component,
    draw_layer: LayerSpec | None = None,
    mask_layer: LayerSpec | None = None,
    etch_layer: LayerSpec | None = None,
    clean_etch_layer: bool = True,
    hole_layer: LayerSpec | None = None,
) -> gf.Component:
    """Return a copy with ``ETCH = GROUND_MASK - DRAW`` geometry derived.

    Pass the face's ``FLUX_TRAP_HOLE`` layer as ``hole_layer`` to put its
    flux-trap holes into the fabrication etch, ``ETCH = (GROUND_MASK |
    FLUX_TRAP_HOLE) - DRAW``. Without it the holes stay on their own layer only.
    """

    from orcapen_sc_pdk.tech import LAYER

    draw_layer = LAYER.D0_TOP_M1_DRAW if draw_layer is None else draw_layer
    mask_layer = LAYER.D0_TOP_GROUND_MASK if mask_layer is None else mask_layer
    etch_layer = LAYER.D0_TOP_M1_ETCH if etch_layer is None else etch_layer

    result = component.copy()
    temp = component.copy()
    temp.flatten()

    draw_region = temp.get_region(draw_layer, merge=True)
    removed_region = temp.get_region(mask_layer, merge=True)
    if hole_layer is not None:
        removed_region = (removed_region + temp.get_region(hole_layer, merge=True)).merged()
    etch_region = removed_region - draw_region

    if clean_etch_layer:
        result.remove_layers([etch_layer], recursive=False)

    if not etch_region.is_empty():
        result.add_polygon(points=etch_region, layer=etch_layer)

    return result


__all__ = ["add_etch_for_component"]
