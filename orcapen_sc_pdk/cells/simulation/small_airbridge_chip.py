"""Small launcher-to-launcher CPW chip with airbridges.

SCGSim's Palace Driven acceptance uses this chip with ``airbridge_count=0``
(Issue #67): its two launcher sheets are the lumped ports.
"""

import gdsfactory as gf
from gdsfactory.typings import CrossSectionSpec

import orcapen_sc_pdk.curve_sampling as curves
from orcapen_sc_pdk.cells.layout.airbridge import airbridge
from orcapen_sc_pdk.helpers.layout import conductor_region, require_on_grid
from orcapen_sc_pdk.ports import add_net_ports
from orcapen_sc_pdk.tech import LAYER, Layer


@gf.cell(tags=["simulation", "chip", "cpw", "small_airbridge_chip"])
def small_airbridge_chip(
    chip_width: float = 2200.0,
    chip_height: float = 900.0,
    launcher_spacing: float = 900.0,
    airbridge_count: int = 3,
    airbridge_pitch: float = 260.0,
    airbridge_span: float = 84.0,
    airbridge_width: float = 12.0,
    airbridge_via_size: float = 14.0,
    cpw_xs: CrossSectionSpec = "cpw_6_7_6",
    cpw_radius: float = 60.0,
    # Layers
    draw_layer: Layer = LAYER.D0_TOP_M1_DRAW,
    etch_layer: Layer = LAYER.D0_TOP_M1_ETCH,
    ground_mask_layer: Layer = LAYER.D0_TOP_GROUND_MASK,
    sim_boundary_layer: Layer = LAYER.D0_TOP_SIM_BOUNDARY,
    airbridge_draw_layer: Layer = LAYER.D0_TOP_AB_DRAW,
    airbridge_via_layer: Layer = LAYER.D0_TOP_AB_VIA,
    curve_sampling: curves.CurveSampling = curves.FABRICATION,
) -> gf.Component:
    """Return a small symmetric CPW chip with airbridge geometry.

    ``o_left`` and ``o_right`` are the launcher pads' route ports.
    ``o_lumped_left`` and ``o_lumped_right`` are the launchers' lumped-port
    sheets, which join each pad to the ground across its end gap.

    With the default D0_TOP layers the chip draws its die on
    ``D0_SUBSTRATE_AREA`` and declares ``component_semantics`` v2: the
    ``SIGNAL`` conductor (both launchers and the line), the ``GROUND`` (the
    die face minus the ground mask) and the two sheets as
    ports. The bridges declare their own deck and piers; each is the named
    reference ``AIRBRIDGE_<index>``, listed in ``info["airbridge_instance_names"]``
    so a ``GeometryPlan`` can register it. Other layers leave the chip
    layout-only, as ``airbridge`` does.

    ``chip_width``, ``chip_height``, ``launcher_spacing``, ``airbridge_pitch``
    and the three airbridge sizes are lengths in µm, each on the 1 nm grid.
    """

    if chip_width <= 0 or chip_height <= 0:
        raise ValueError("chip_width and chip_height must be positive.")
    if launcher_spacing <= 0:
        raise ValueError(f"launcher_spacing must be positive, got {launcher_spacing!r}.")
    if airbridge_count < 0:
        raise ValueError(f"airbridge_count must be non-negative, got {airbridge_count!r}.")
    for name, value in (
        ("chip_width", chip_width),
        ("chip_height", chip_height),
        ("launcher_spacing", launcher_spacing),
        ("airbridge_pitch", airbridge_pitch),
        ("airbridge_span", airbridge_span),
        ("airbridge_width", airbridge_width),
        ("airbridge_via_size", airbridge_via_size),
    ):
        require_on_grid(name, value)

    # The semantics name the D0_TOP_M1 level, so they hold only for its layers.
    semantic_layers = (draw_layer, ground_mask_layer, sim_boundary_layer)
    d0_top_layers = (LAYER.D0_TOP_M1_DRAW, LAYER.D0_TOP_GROUND_MASK, LAYER.D0_TOP_SIM_BOUNDARY)
    on_d0_top = [tuple(layer) for layer in semantic_layers] == [
        tuple(layer) for layer in d0_top_layers
    ]

    c = gf.Component()
    # The dicing street is etched. The ground mask carries the same frame, so
    # ETCH = GROUND_MASK - DRAW holds at the chip edge as it does elsewhere.
    for frame_layer in (etch_layer, ground_mask_layer):
        c << gf.get_component(
            "dicing_edge",
            size=(chip_width, chip_height),
            layer=frame_layer,
            curve_sampling=curve_sampling,
        )
    if on_d0_top:
        # The die, which the D0_TOP_M1 recipe cuts the ground mask from: the
        # chip with its dicing street, the outline the frame draws.
        frame = c.dbbox()
        c << gf.components.rectangle(
            size=(frame.width(), frame.height()), centered=True, layer=LAYER.D0_SUBSTRATE_AREA
        )

    xs = gf.get_cross_section(
        cpw_xs,
        draw_layer=draw_layer,
        etch_layer=etch_layer,
        ground_mask_layer=ground_mask_layer,
        radius=cpw_radius,
    )
    launcher = gf.get_component(
        "launcher",
        cpw_xs=cpw_xs,
        draw_layer=draw_layer,
        etch_layer=etch_layer,
        ground_mask_layer=ground_mask_layer,
        sim_boundary_layer=sim_boundary_layer,
        curve_sampling=curve_sampling,
    )

    left = c << launcher
    left.move(origin=left.ports["o_neck"].center, destination=(-launcher_spacing / 2, 0.0))
    right = c << launcher
    right.rotate(180)
    right.move(origin=right.ports["o_neck"].center, destination=(launcher_spacing / 2, 0.0))

    line = c << gf.components.straight(length=launcher_spacing, cross_section=xs)
    line.move(origin=line.ports["o1"].center, destination=left.ports["o_neck"].center)

    bridge_names = tuple(f"AIRBRIDGE_{index}" for index in range(airbridge_count))
    start_x = -((airbridge_count - 1) * airbridge_pitch) / 2
    for index, name in enumerate(bridge_names):
        bridge = c << airbridge(
            bridge_span=airbridge_span,
            bridge_width=airbridge_width,
            via_size=airbridge_via_size,
            airbridge_draw_layer=airbridge_draw_layer,
            airbridge_via_layer=airbridge_via_layer,
            curve_sampling=curve_sampling,
        )
        # A bridge declares its own semantics, so a GeometryPlan must register
        # its reference; the name is how a caller finds it.
        bridge.name = name
        bridge.move((start_x + index * airbridge_pitch, 0.0))

    c.add_port(name="o_left", port=left.ports["o_pad"])
    c.add_port(name="o_right", port=right.ports["o_pad"])
    c.add_port(name="o_lumped_left", port=left.ports["o_lumped"])
    c.add_port(name="o_lumped_right", port=right.ports["o_lumped"])
    c.info["airbridge_instance_names"] = bridge_names

    if on_d0_top:
        c.info["component_semantics"] = {
            "schema_version": 2,
            "conductor_regions": [
                # The line's middle; the launchers and the line are one polygon.
                conductor_region("SIGNAL", "D0_TOP_M1", draw_layer, (0.0, 0.0)),
                {
                    # No geometry: SCGSim cuts the ground mask from the die face,
                    # as the D0_TOP_M1 level's recipe says.
                    "semantic_id": "GROUND",
                    "level": "D0_TOP_M1",
                    "gds_layer": tuple(ground_mask_layer),
                },
            ],
            "ports": [
                {"name": name, "layer": tuple(sim_boundary_layer), "target_layer": "D0_TOP_M1"}
                for name in ("o_lumped_left", "o_lumped_right")
            ],
        }
    add_net_ports(c)
    curves.record_sampling(c, curve_sampling)
    return c


__all__ = ["small_airbridge_chip"]


if __name__ == "__main__":
    # Imported here so importing a cell module loads neither the preview nor the check.
    from orcapen_sc_pdk.checks import check_simulation_drc
    from orcapen_sc_pdk.pdk import activate
    from orcapen_sc_pdk.preview import show

    RUN_SIMULATION_DRC = False

    activate()
    component = small_airbridge_chip()
    show(component)
    if RUN_SIMULATION_DRC:
        check_simulation_drc(component)
