"""Dicing-edge keepout ring used by chip-level assemblies."""

import gdsfactory as gf

import orcapen_sc_pdk.curve_sampling as curves
from orcapen_sc_pdk.helpers.layout import check_finite_positive, require_on_grid
from orcapen_sc_pdk.tech import LAYER


@gf.cell(tags=["layout", "dicing"])
def dicing_edge(
    size: tuple[float, float] = (10000.0, 10000.0),
    width: float = 50.0,
    layer: tuple[int, int] = LAYER.D0_TOP_M1_ETCH,
    curve_sampling: curves.CurveSampling = curves.FABRICATION,
) -> gf.Component:
    """Return a rectangular edge ring on the requested layer.

    The ring is authored as outer minus inner rectangles so chip assemblies can
    place it on an ETCH or marker layer without inventing another edge helper.
    The ring is centered at the local origin and has no ports.

    Args:
        size: ``(x, y)`` size of the inner opening, in µm; the chip area the ring
            surrounds. Each entry is finite, at least 2 nm and on the 1 nm grid. Default
            10000 by 10000.
        width: Ring width, in µm, added on every side of ``size``. Finite and
            at least 2 nm and on the 1 nm grid. Default 50.
        layer: Layer of the ring.
        curve_sampling: Recorded on the component; the cell draws no curve.

    Raises:
        ValueError: ``size`` or ``width`` is not finite, under 2 nm or off the 1 nm grid.
    """

    sx, sy = size
    for name, value in (("size[0]", sx), ("size[1]", sy), ("width", width)):
        check_finite_positive(name, value, drawn=True)
        require_on_grid(name, value)

    # Ring: outer rectangle minus the inner opening
    outer = gf.components.rectangle(
        size=(sx + 2 * width, sy + 2 * width), layer=layer, centered=True
    )
    inner = gf.components.rectangle(size=size, layer=layer, centered=True)
    ring = gf.boolean(A=outer, B=inner, operation="A-B", layer=layer)

    curves.record_sampling(ring, curve_sampling)
    return ring


if __name__ == "__main__":
    # Imported here so importing a cell module does not load the preview. The cell
    # declares no component_semantics, so there is nothing to check (H5).
    from orcapen_sc_pdk.pdk import activate
    from orcapen_sc_pdk.preview import show

    activate()
    component = dicing_edge()
    show(component)
