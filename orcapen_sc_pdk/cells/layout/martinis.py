"""Public Martinis benchmark cells ported with AI assistance using GDSFactory+ MCP."""

import gdsfactory as gf

import orcapen_sc_pdk.curve_sampling as curves
from orcapen_sc_pdk.helpers.layout import check_finite_positive, require_on_grid
from orcapen_sc_pdk.ports import add_mesh_port
from orcapen_sc_pdk.tech import LAYER, Layer


@gf.cell(tags=["layout", "capacitor", "martinis2022"])
def martinis2022_differential_ribbon_capacitor(
    a_um: float = 50.0,
    b_um: float = 100.0,
    ell_r_um: float = 1391.0,
    # Layers
    draw_layer: Layer = LAYER.D0_TOP_M1_DRAW,
    curve_sampling: curves.CurveSampling = curves.FABRICATION,
) -> gf.Component:
    """Return the Martinis 2022 Fig. 7 differential ribbon capacitor layout.

    Two parallel ribbon electrodes, mirror images about the Y axis, each running
    from ``y = -ell_r_um / 2`` to ``y = +ell_r_um / 2``. The negative electrode
    spans ``x = a_um`` to ``b_um`` and the positive one ``x = -b_um`` to
    ``-a_um``, so the gap between them is ``2 * a_um`` and each ribbon is
    ``b_um - a_um`` wide. Both are drawn on ``draw_layer``; there is no ETCH.

    Args:
        a_um: Distance from the symmetry axis to each electrode's inner edge, in
            µm; half the gap between the electrodes. Finite, at least 2 nm and on the 1 nm
            grid. Default 50.
        b_um: Distance from the symmetry axis to each electrode's outer edge, in
            µm. Finite, on the 1 nm grid and greater than ``a_um``. Default 100.
        ell_r_um: Ribbon length along Y, in µm. Finite, at least 2 nm and on the 1 nm grid.
            Default 1391.
        draw_layer: Layer of both electrodes.
        curve_sampling: Recorded on the component; the cell draws no curve.

    Raises:
        ValueError: A length is not finite, under 2 nm or off the 1 nm grid, or ``b_um`` is not
            greater than ``a_um``.

    Ports: ``o_mesh_positive_electrode`` and ``o_mesh_negative_electrode``, mesh
    markers at the middle of each ribbon; they are not route ports.
    """

    for name, value in (("a_um", a_um), ("b_um", b_um), ("ell_r_um", ell_r_um)):
        check_finite_positive(name, value, drawn=True)
        require_on_grid(name, value)
    if b_um <= a_um:
        raise ValueError(f"b_um must be greater than a_um, got b_um={b_um!r}, a_um={a_um!r}.")

    c = gf.Component()

    half_length_um = ell_r_um / 2
    ribbon_width_um = b_um - a_um

    # Electrodes

    positive_electrode = [
        (-b_um, -half_length_um),
        (-a_um, -half_length_um),
        (-a_um, half_length_um),
        (-b_um, half_length_um),
    ]
    negative_electrode = [
        (a_um, -half_length_um),
        (b_um, -half_length_um),
        (b_um, half_length_um),
        (a_um, half_length_um),
    ]

    c.add_polygon(points=positive_electrode, layer=draw_layer)
    c.add_polygon(points=negative_electrode, layer=draw_layer)

    # Mesh markers at the middle of each ribbon
    pos_center = (-(a_um + b_um) / 2, 0)
    neg_center = ((a_um + b_um) / 2, 0)

    add_mesh_port(
        c,
        name="o_mesh_positive_electrode",
        center=pos_center,
        layer=draw_layer,
        width=ribbon_width_um,
        orientation=180,
    )
    add_mesh_port(
        c,
        name="o_mesh_negative_electrode",
        center=neg_center,
        layer=draw_layer,
        width=ribbon_width_um,
        orientation=0,
    )

    curves.record_sampling(c, curve_sampling)
    return c


__all__ = ["martinis2022_differential_ribbon_capacitor"]


if __name__ == "__main__":
    # Imported here so importing a cell module does not load the preview. The cell
    # declares no component_semantics, so there is nothing to check (H5).
    from orcapen_sc_pdk.pdk import activate
    from orcapen_sc_pdk.preview import show

    activate()
    component = martinis2022_differential_ribbon_capacitor()
    show(component)
