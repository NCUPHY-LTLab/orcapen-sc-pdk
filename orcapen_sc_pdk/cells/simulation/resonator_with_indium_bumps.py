"""Single-resonator chip with keepout-aware indium bump fill."""

import gdsfactory as gf

import orcapen_sc_pdk.curve_sampling as curves
from orcapen_sc_pdk.cells.layout.indium import indium_ground
from orcapen_sc_pdk.helpers.layout import get_keepout_region_from_targets, require_on_grid
from orcapen_sc_pdk.ports import SimulationPortType
from orcapen_sc_pdk.tech import LAYER, Layer


@gf.cell(tags=["simulation", "chip", "resonator", "resonator_with_indium_bumps", "bump"])
def resonator_with_indium_bumps(
    resonator_length: float = 4000.0,
    resonator_meanders: int = 6,
    bump_field_padding: float = 360.0,
    indium_bump_size: float = 20.0,
    indium_bump_gap: float = 40.0,
    indium_margin: float = 90.0,
    indium_keepout_clearance: float = 30.0,
    under_bump_size: float = 40.0,
    include_under_bump: bool = True,
    # Layers
    resonator_draw_layer: Layer = LAYER.D1_BOTTOM_M1_DRAW,
    resonator_etch_layer: Layer = LAYER.D1_BOTTOM_M1_ETCH,
    resonator_ground_mask_layer: Layer = LAYER.D1_BOTTOM_GROUND_MASK,
    indium_bump_layer: Layer = LAYER.D0_D1_INDIUM_BUMP,
    under_bump_layer: Layer = LAYER.D0_D1_UNDER_BUMP,
    curve_sampling: curves.CurveSampling = curves.FABRICATION,
) -> gf.Component:
    """Return one resonator with bumps filling chip padding outside keepout.

    ``bump_field_padding``, the bump sizes and gap, ``indium_margin`` and
    ``indium_keepout_clearance`` are lengths in µm, each on the 1 nm grid.
    ``resonator_length`` is a target the resonator's meander absorbs and is not
    checked.
    """

    if resonator_length <= 0:
        raise ValueError(f"resonator_length must be positive, got {resonator_length!r}.")
    if resonator_meanders <= 0:
        raise ValueError(f"resonator_meanders must be positive, got {resonator_meanders!r}.")
    if bump_field_padding < 0:
        raise ValueError(f"bump_field_padding must be non-negative, got {bump_field_padding!r}.")
    # `resonator_length` is a target the resonator's meander absorbs, so it is not checked.
    for name, value in (
        ("bump_field_padding", bump_field_padding),
        ("indium_bump_size", indium_bump_size),
        ("indium_bump_gap", indium_bump_gap),
        ("indium_margin", indium_margin),
        ("indium_keepout_clearance", indium_keepout_clearance),
        ("under_bump_size", under_bump_size),
    ):
        require_on_grid(name, value)

    c = gf.Component()

    res = c << gf.get_component(
        "resonator",
        length=resonator_length,
        meanders=resonator_meanders,
        coupling_length=200.0,
        hanger_straight_length=160.0,
        hanger_bend_segment2_angle=90,
        cpw_xs="cpw_6_7_6",
        cpw_radius=100.0,
        meander_radius=80.0,
        draw_layer=resonator_draw_layer,
        etch_layer=resonator_etch_layer,
        ground_mask_layer=resonator_ground_mask_layer,
        curve_sampling=curve_sampling,
    )
    res.move(origin=res.center, destination=(0.0, 0.0))
    c.add_ports(port for port in res.ports if str(port.port_type) == str(SimulationPortType.MESH))

    bounds = c.size_info
    bump_field_width = float(bounds.east - bounds.west) + 2 * bump_field_padding
    bump_field_height = float(bounds.north - bounds.south) + 2 * bump_field_padding

    keepout_region = get_keepout_region_from_targets(
        targets=(res,),
        layers=(
            resonator_draw_layer,
            resonator_etch_layer,
            resonator_ground_mask_layer,
        ),
        clearance_um=indium_keepout_clearance,
    )
    c << indium_ground(
        width=bump_field_width,
        height=bump_field_height,
        bump_gap=indium_bump_gap,
        margin=indium_margin,
        indium_bump_size=indium_bump_size,
        under_bump_size=under_bump_size,
        keepout_region=keepout_region,
        indium_bump_layer=indium_bump_layer,
        under_bump_layer=under_bump_layer,
        include_under_bump=include_under_bump,
        curve_sampling=curve_sampling,
    )

    curves.record_sampling(c, curve_sampling)
    return c


__all__ = ["resonator_with_indium_bumps"]


if __name__ == "__main__":
    # Imported here so importing a cell module loads neither the preview nor the PDK activation.
    from orcapen_sc_pdk.pdk import activate
    from orcapen_sc_pdk.preview import show

    activate()
    component = resonator_with_indium_bumps()
    show(component)
