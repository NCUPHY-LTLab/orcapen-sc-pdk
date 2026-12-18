"""Manhattan-style Josephson junction with a straight simulation port sheet."""

import math
from typing import Literal

import gdsfactory as gf

import orcapen_sc_pdk.curve_sampling as curves
from orcapen_sc_pdk.helpers.layout import check_finite_positive, require_on_grid
from orcapen_sc_pdk.helpers.layout.geometry import Point, rotate_point
from orcapen_sc_pdk.ports import add_junction_lumped_port
from orcapen_sc_pdk.tech import LAYER, Layer


def _path_orientation(start: Point, end: Point) -> float:
    """Direction of the path from ``start`` to ``end``, in degrees from 0 up to 360."""
    return math.degrees(math.atan2(end[1] - start[1], end[0] - start[0])) % 360


@gf.cell(tags=["layout", "junction", "manhattan"])
def manhattan_style_junction(
    width: float = 0.09,
    length: float = 5.0,
    cross_center: Point = (4.0, 4.0),
    open_side: Literal["left-bottom", "right-bottom", "right-top", "left-top"] = "left-bottom",
    sim_anchor_start: Point | None = None,
    sim_anchor_end: Point | None = None,
    draw_layer: Layer = LAYER.D0_TOP_JJ_DRAW,
    sim_port_layer: Layer = LAYER.D0_TOP_SIM_BOUNDARY,
    with_fabrication_geometry: bool = True,
    curve_sampling: curves.CurveSampling = curves.FABRICATION,
) -> gf.Component:
    """Return a Manhattan junction plus a straight FEM lumped-port surrogate.

    The fabrication geometry is the Manhattan overlap cross on ``draw_layer``.
    The simulation geometry is the straight sheet on ``sim_port_layer`` with a
    junction lumped port. Palace should interpret that sheet as a branch between
    two circuit nodes, not as the microscopic tunnel-current path.

    The junction lumped port is the named sheet locator for SCGSim. Do not add a
    separate mesh marker for this junction: the fabrication cross and the
    simulation sheet are intentionally different semantic geometries.

    The cross is drawn for ``open_side="left-bottom"``: the horizontal arm runs
    along X from ``-cross_center[0]`` to ``length - cross_center[0]`` and the
    vertical arm along Y from ``-cross_center[1]`` to ``length - cross_center[1]``,
    so the arms overlap at the origin when ``length`` exceeds both. Other
    ``open_side`` values rotate the whole component about the origin.

    Args:
        width: Arm width, in µm. Finite, at least 2 nm and on the 1 nm grid. Default 0.09.
        length: Arm length, in µm. Finite, at least 2 nm and on the 1 nm grid. Default 5.
        cross_center: ``(x, y)`` distances in µm from each arm's start to the
            origin, where the arms cross, each on the 1 nm grid; also sets the default simulation
            anchors. Default ``(4, 4)``.
        open_side: Rotation of the whole component about the origin: left-bottom
            0, right-bottom 90, right-top 180, left-top 270 degrees.
        sim_anchor_start: Start of the simulation sheet, in µm, in the unrotated
            frame, each coordinate on the 1 nm grid. ``None`` gives
            ``(-cross_center[0], 0)``.
        sim_anchor_end: End of the simulation sheet, in µm, in the unrotated
            frame, each coordinate on the 1 nm grid. ``None`` gives
            ``(0, -cross_center[1])``. It differs from the start.
        draw_layer: Layer of the cross.
        sim_port_layer: Layer of the simulation sheet, ``3 * width`` wide so it
            meshes reliably.
        with_fabrication_geometry: Draw the cross; ``False`` leaves the sheet and
            ports only.
        curve_sampling: Recorded on the component; the cell draws no curve.

    Raises:
        ValueError: ``width`` or ``length`` is not finite, under 2 nm or off the 1 nm grid, or the
            simulation anchors coincide.

    Ports: ``o_junction_lumped`` at the sheet's middle, and ``o_arm1`` and
    ``o_arm2`` at the sheet's start and end.
    """

    check_finite_positive("width", width, drawn=True)
    check_finite_positive("length", length, drawn=True)
    for name, value in (("width", width), ("length", length)):
        require_on_grid(name, value)
    positions = {"cross_center": cross_center}
    if sim_anchor_start is not None:
        positions["sim_anchor_start"] = sim_anchor_start
    if sim_anchor_end is not None:
        positions["sim_anchor_end"] = sim_anchor_end
    for name, (x, y) in positions.items():
        require_on_grid(f"{name}[0]", x)
        require_on_grid(f"{name}[1]", y)

    open_side_rotation = {
        "left-bottom": 0.0,
        "right-bottom": 90.0,
        "right-top": 180.0,
        "left-top": 270.0,
    }[open_side]

    if sim_anchor_start is None:
        sim_anchor_start = (-float(cross_center[0]), 0.0)
    if sim_anchor_end is None:
        sim_anchor_end = (0.0, -float(cross_center[1]))
    if sim_anchor_start == sim_anchor_end:
        raise ValueError("Simulation junction anchors must not coincide.")
    sim_anchor_start = rotate_point(sim_anchor_start, open_side_rotation)
    sim_anchor_end = rotate_point(sim_anchor_end, open_side_rotation)

    c = gf.Component()

    # Fabrication cross: both arms in one frame, then rotated once about the origin
    if with_fabrication_geometry:
        arms = gf.Component()
        horizontal = arms << gf.components.rectangle(size=(length, width), layer=draw_layer)
        horizontal.move((-cross_center[0], -width / 2))
        vertical = arms << gf.components.rectangle(size=(width, length), layer=draw_layer)
        vertical.move((-width / 2, -cross_center[1]))
        cross = c << arms
        cross.rotate(open_side_rotation)

    # Simulation sheet
    sim_sheet = gf.Path([sim_anchor_start, sim_anchor_end]).extrude(
        width=width
        * 3,  # Otherwise the sheet is too narrow to reliably mesh with typical meshing settings.
        layer=sim_port_layer,
    )
    sim_sheet.flatten()
    _ = c << sim_sheet
    center = (
        (sim_anchor_start[0] + sim_anchor_end[0]) / 2,
        (sim_anchor_start[1] + sim_anchor_end[1]) / 2,
    )
    orientation = _path_orientation(sim_anchor_start, sim_anchor_end)

    add_junction_lumped_port(
        c,
        name="o_junction_lumped",
        center=center,
        width=width,
        orientation=orientation,
        layer=sim_port_layer,
    )

    c.add_port(
        name="o_arm1",
        center=sim_anchor_start,
        width=width,
        orientation=(orientation + 180) % 360,
        layer=draw_layer,
    )
    c.add_port(
        name="o_arm2",
        center=sim_anchor_end,
        width=width,
        orientation=orientation,
        layer=draw_layer,
    )

    curves.record_sampling(c, curve_sampling)
    return c


if __name__ == "__main__":
    # Imported here so importing a cell module does not load the preview. The cell
    # declares no component_semantics, so there is nothing to check (H5).
    from orcapen_sc_pdk.pdk import activate
    from orcapen_sc_pdk.preview import show

    activate()
    component = manhattan_style_junction()
    show(component)
