"""CPW taper primitive with explicit ground-mask and etch derivation."""

import gdsfactory as gf

import orcapen_sc_pdk.curve_sampling as curves
from orcapen_sc_pdk.helpers.layout import (
    add_etch_for_component,
    check_finite_positive,
    require_on_grid,
)
from orcapen_sc_pdk.tech import LAYER, Layer


@gf.cell(tags=["layout", "primitive", "taper"])
def taper(
    width1: float = 10.0,
    width2: float = 7.0,
    gap1: float = 6.0,
    gap2: float = 6.0,
    length: float = 100.0,
    # Layers
    draw_layer: Layer = LAYER.D0_TOP_M1_DRAW,
    etch_layer: Layer = LAYER.D0_TOP_M1_ETCH,
    ground_mask_layer: Layer = LAYER.D0_TOP_GROUND_MASK,
    curve_sampling: curves.CurveSampling = curves.FABRICATION,
) -> gf.Component:
    """Return a DRAW taper plus its local CPW clearance and derived ETCH.

    Use this when chip assemblies need a compact transition between two CPW
    widths while keeping route ports on the center conductor DRAW layer. The
    taper runs along +X from ``(0, 0)`` to ``(length, 0)``.

    Args:
        width1: Center-conductor width at the input end, in µm. Finite and
            at least 2 nm and on the 1 nm grid. Default 10.
        width2: Center-conductor width at the output end, in µm. Finite and
            at least 2 nm and on the 1 nm grid. Default 7.
        gap1: Ground clearance on each side of the conductor at the input end,
            in µm. Finite, at least 2 nm and on the 1 nm grid. Default 6.
        gap2: The same at the output end, in µm. Finite, at least 2 nm and on the 1 nm
            grid. Default 6.
        length: Taper length along X, in µm. Finite, at least 2 nm and on the 1 nm grid.
            Default 100.
        draw_layer: Layer of the center conductor.
        etch_layer: Layer of the derived etch, ``ground_mask_layer`` minus
            ``draw_layer``.
        ground_mask_layer: Layer of the clearance outline.
        curve_sampling: Recorded on the component; the cell draws no curve.

    Raises:
        ValueError: A width, gap or the length is not finite, under 2 nm or off the 1 nm grid.

    Ports: ``o_taper_in`` (180°, width ``width1``) and ``o_taper_out`` (0°, width
    ``width2``), both on ``draw_layer``.
    """

    for name, value in (
        ("width1", width1),
        ("width2", width2),
        ("gap1", gap1),
        ("gap2", gap2),
        ("length", length),
    ):
        check_finite_positive(name, value, drawn=True)
        require_on_grid(name, value)

    c = gf.Component()

    # Center conductor
    c << gf.components.taper(width1=width1, width2=width2, length=length, layer=draw_layer)

    # Clearance outline: the conductor widened by the gap on each side
    c << gf.components.taper(
        width1=width1 + 2 * gap1,
        width2=width2 + 2 * gap2,
        length=length,
        layer=ground_mask_layer,
    )

    # Route ports sit on the DRAW conductor, not on the derived ETCH gap
    c.add_port(
        name="o_taper_in",
        center=(0, 0),
        width=width1,
        orientation=180,
        layer=draw_layer,
    )
    c.add_port(
        name="o_taper_out",
        center=(length, 0),
        width=width2,
        orientation=0,
        layer=draw_layer,
    )

    # Derived ETCH
    c = add_etch_for_component(
        c, draw_layer=draw_layer, mask_layer=ground_mask_layer, etch_layer=etch_layer
    )

    curves.record_sampling(c, curve_sampling)
    return c


if __name__ == "__main__":
    # Imported here so importing a cell module does not load the preview. The cell
    # declares no component_semantics, so there is nothing to check (H5).
    from orcapen_sc_pdk.pdk import activate
    from orcapen_sc_pdk.preview import show

    activate()
    component = taper()
    show(component)
