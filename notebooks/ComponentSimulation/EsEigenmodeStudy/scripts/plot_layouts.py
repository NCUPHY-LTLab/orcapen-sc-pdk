"""Draw an inspection plate of each study coupon at its default parameters, from the real cell.

The plate follows the Semantic Geometry Inspection Plate (SGIP) layout: the whole die, and the
junction at a closer scale, with each conductor's semantic ID, the layers and a provenance
footer. Everything comes from the registered cell's own polygons (``Component.get_polygons``),
in µm. The cell draws no ground: the PDK recipe makes it the die minus the GROUND_MASK
opening (rule R19), and the plate computes it that way from the same polygons. The inset bands
are cut later by SCGSim and are not drawn.

    python plot_layouts.py [--output ../data]

writes ``<output>/<case>/layout.png`` for each coupon in ``study_setup.COUPONS``.
"""

from __future__ import annotations

import argparse
import importlib.metadata
import inspect
from pathlib import Path
from typing import NamedTuple

import gdsfactory as gf
import klayout.db as kdb
import matplotlib.pyplot as plt
from matplotlib.patches import Patch, PathPatch
from matplotlib.path import Path as MplPath
from study_setup import COUPONS, STUDY_DIR, Coupon

import orcapen_sc_pdk
from orcapen_sc_pdk.tech import LAYER

plt.switch_backend("Agg")  # files only, no window

TEXT = "#191919"
MUTED = "#666666"
# Fill, edge and hatch per drawn role; the hatch tells derived metal from drawn metal without
# relying on colour.
SUBSTRATE = {"facecolor": "#e2e8f0", "edgecolor": "#94a3b8", "linewidth": 0.6}
PADS = {"facecolor": "#0f766e", "edgecolor": "none"}
GROUND = {"facecolor": "#5eaaa3", "edgecolor": "#0f766e", "hatch": "///", "linewidth": 0.4}
SHEET = {"facecolor": "#c0262d", "edgecolor": "none"}
NAME_TAG = {"boxstyle": "round,pad=0.25", "facecolor": TEXT, "alpha": 0.8, "edgecolor": "none"}
NOTE_TAG = {"boxstyle": "round,pad=0.25", "facecolor": "white", "edgecolor": MUTED}
DETAIL_HALF_SIDE_UM = 30.0  # the junction panel shows ±30 µm around the sheet's centre


class Geometry(NamedTuple):
    """The coupon's polygons by role, as KLayout regions in database units."""

    die: kdb.Region
    pads: kdb.Region
    ground: kdb.Region
    sheet: kdb.Region
    dbu: float


class Conductor(NamedTuple):
    """A conductor's semantic ID, its polygons, and where its name goes on the whole-die panel."""

    name: str
    region: kdb.Region
    anchor: tuple[float, float]  # µm


def main() -> None:
    """One plate per study coupon."""
    output = parse_arguments().output
    orcapen_sc_pdk.activate()
    plt.rcParams.update({"font.size": 10, "text.color": TEXT, "axes.labelcolor": TEXT})
    for coupon in COUPONS.values():
        component = gf.get_component(coupon.factory)
        path = output / coupon.case_prefix / "layout.png"
        path.parent.mkdir(parents=True, exist_ok=True)
        draw_plate(coupon, component, path)
        print(f"plate -> {path}")


def parse_arguments() -> argparse.Namespace:
    """The folder that holds one subfolder per case; the study's ``data/`` by default."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--output", type=Path, default=STUDY_DIR / "data")
    return parser.parse_args()


def draw_plate(coupon: Coupon, component: gf.Component, path: Path) -> None:
    """The whole die beside the junction, one legend and the provenance footer."""
    geometry = coupon_geometry(component)
    named = conductors(component, geometry)
    centre = geometry.sheet.bbox().to_dtype(geometry.dbu).center()
    half = DETAIL_HALF_SIDE_UM
    detail_window = (centre.x - half, centre.y - half, centre.x + half, centre.y + half)
    figure, (whole, detail) = plt.subplots(1, 2, figsize=(11, 5.8))
    draw_panel(whole, geometry, named, "Whole die")
    draw_panel(detail, geometry, named, "Junction sheet", window=detail_window)
    detail.annotate(
        f"junction sheet {sheet_size(geometry)}",
        xy=(centre.x, centre.y),
        xytext=(centre.x, centre.y + 0.6 * half),
        ha="center",
        bbox=NOTE_TAG,
        arrowprops={"arrowstyle": "->", "color": TEXT, "linewidth": 0.8},
    )
    figure.suptitle(f"{coupon.factory}(): default parameters", fontsize=11)
    figure.legend(
        handles=legend_handles(),
        loc="lower center",
        ncol=2,
        frameon=False,
        bbox_to_anchor=(0.5, 0.075),
    )
    figure.text(0.5, 0.012, provenance(coupon), ha="center", fontsize=7.5, color=MUTED)
    figure.tight_layout(rect=(0, 0.19, 1, 0.95))
    figure.savefig(path, dpi=150, facecolor="white", metadata={"Software": None})
    plt.close(figure)


def coupon_geometry(component: gf.Component) -> Geometry:
    """Die, pads, sheet and the derived ground (die minus the GROUND_MASK opening)."""
    polygons = component.get_polygons(by="tuple")

    def region(layer) -> kdb.Region:
        return kdb.Region(polygons.get(tuple(gf.get_layer_tuple(layer)), []))

    die = region(LAYER.D0_SUBSTRATE_AREA)
    return Geometry(
        die=die,
        pads=region(LAYER.D0_TOP_M1_DRAW),
        ground=die - region(LAYER.D0_TOP_GROUND_MASK),
        sheet=region(LAYER.D0_TOP_SIM_BOUNDARY),
        dbu=component.kcl.dbu,
    )


def conductors(component: gf.Component, geometry: Geometry) -> list[Conductor]:
    """The pads named by the cells' ``component_semantics``, and the ground.

    A pad is the drawn polygon around its region's selector point. A placed cell's regions get
    the placement name in front (``QUBIT/PAD_A``), as the study's nets name them. GROUND has no
    selector point; its name goes halfway between the opening and the die edge.
    """
    found = [pad_conductor(name, point, geometry) for name, point in semantic_points(component, "")]
    for instance in component.insts:
        for name, (x, y) in semantic_points(instance.cell, f"{instance.name}/"):
            moved = instance.dcplx_trans * kdb.DPoint(x, y)
            found.append(pad_conductor(name, (moved.x, moved.y), geometry))
    die = geometry.die.bbox().to_dtype(geometry.dbu)
    opening_top = (geometry.die - geometry.ground).bbox().to_dtype(geometry.dbu).top
    found.append(
        Conductor("GROUND", geometry.ground, (die.center().x, (die.top + opening_top) / 2))
    )
    return found


def semantic_points(cell, prefix: str) -> list[tuple[str, tuple[float, float]]]:
    """Each conductor region with a selector point, as (prefixed ID, point in µm)."""
    semantics = cell.info.get("component_semantics") or {}
    return [
        (prefix + region["semantic_id"], tuple(region["geometry"]["selector_point_um"]))
        for region in semantics.get("conductor_regions", [])
        if "selector_point_um" in region.get("geometry", {})
    ]


def pad_conductor(name: str, point: tuple[float, float], geometry: Geometry) -> Conductor:
    """The drawn pad polygon that holds the selector point."""
    probe = kdb.Region(kdb.DBox(*point, *point).enlarged(0.001).to_itype(geometry.dbu))
    return Conductor(name, geometry.pads.interacting(probe), point)


def draw_panel(axis, geometry: Geometry, named: list[Conductor], title: str, window=None) -> None:
    """Substrate, ground, pads and sheet bottom to top, then the name of each visible conductor.

    On the whole die a name sits at its conductor's anchor. In a window it sits in the middle of
    the conductor's visible part, below the sheet.
    """
    for region, style in (
        (geometry.die, SUBSTRATE),
        (geometry.ground, GROUND),
        (geometry.pads, PADS),
        (geometry.sheet, SHEET),
    ):
        axis.add_patch(PathPatch(region_path(region, geometry.dbu), **style))
    die = geometry.die.bbox().to_dtype(geometry.dbu)
    x0, y0, x1, y1 = window or (die.left, die.bottom, die.right, die.top)
    for conductor in named:
        if window is None:
            position = conductor.anchor
        else:
            position = visible_middle(conductor, window, geometry)
        if position is not None:
            axis.text(
                *position,
                conductor.name.replace("/", "/\n"),
                ha="center",
                va="center",
                fontsize=9,
                color="white",
                bbox=NAME_TAG,
            )
    margin = 0.03 * (x1 - x0)
    axis.set_xlim(x0 - margin, x1 + margin)
    axis.set_ylim(y0 - margin, y1 + margin)
    axis.set_aspect("equal")
    axis.set_title(title, color=TEXT)
    axis.set_xlabel("x (µm)")
    axis.set_ylabel("y (µm)")
    axis.tick_params(colors=MUTED)


def visible_middle(conductor: Conductor, window, geometry: Geometry) -> tuple[float, float] | None:
    """The middle of the conductor's part inside the window, a fifth of the window below its
    centre so the name clears the sheet; None when none of it is inside."""
    x0, y0, x1, y1 = window
    visible = conductor.region & kdb.Region(kdb.DBox(x0, y0, x1, y1).to_itype(geometry.dbu))
    if visible.is_empty():
        return None
    return visible.bbox().to_dtype(geometry.dbu).center().x, (y0 + y1) / 2 - 0.2 * (y1 - y0)


def region_path(region: kdb.Region, dbu: float) -> MplPath:
    """Every polygon of a region, hull first and holes after, in µm, as one path."""
    vertices, codes = [], []
    for polygon in region.each_merged():
        shape = polygon.to_dtype(dbu)
        rings = [list(shape.each_point_hull())]
        rings += [list(shape.each_point_hole(index)) for index in range(shape.holes())]
        for ring in rings:
            points = [(point.x, point.y) for point in ring]
            vertices += points + [points[0]]
            codes += [MplPath.MOVETO] + [MplPath.LINETO] * (len(points) - 1) + [MplPath.CLOSEPOLY]
    return MplPath(vertices, codes)


def sheet_size(geometry: Geometry) -> str:
    """The sheet's length across the gap × its width, in µm, to 0.01 µm.

    The cell lets the sheet overlap each conductor by one database unit, so the drawn length is
    the gap plus 2 nm; rounding shows the gap.
    """
    box = geometry.sheet.bbox().to_dtype(geometry.dbu)
    return f"{round(box.width(), 2):g} × {round(box.height(), 2):g} µm"


def legend_handles() -> list[Patch]:
    """One entry per drawn role, with its GDS layers."""

    def layer(member) -> str:
        number, datatype = gf.get_layer_tuple(member)
        return f"{number}/{datatype}"

    die = layer(LAYER.D0_SUBSTRATE_AREA)
    return [
        Patch(**PADS, label=f"M1 pads, drawn ({layer(LAYER.D0_TOP_M1_DRAW)})"),
        Patch(
            **GROUND, label=f"M1 ground = die {die} − GROUND_MASK {layer(LAYER.D0_TOP_GROUND_MASK)}"
        ),
        Patch(**SUBSTRATE, label=f"bare substrate in the gaps (die {die})"),
        Patch(**SHEET, label=f"junction sheet, not metal ({layer(LAYER.D0_TOP_SIM_BOUNDARY)})"),
    ]


def provenance(coupon: Coupon) -> str:
    """The cell call with its default lengths, and where the polygons came from."""
    parameters = inspect.signature(gf.get_active_pdk().cells[coupon.factory]).parameters
    defaults = ", ".join(
        f"{name}={parameter.default:g}"
        for name, parameter in parameters.items()
        if isinstance(parameter.default, float)
    )
    return (
        f"{coupon.factory}({defaults})\n"
        f"polygons from Component.get_polygons: orcapen-sc-pdk "
        f"{importlib.metadata.version('orcapen-sc-pdk')}, gdsfactory {gf.__version__}; "
        "inset bands are cut by SCGSim and not drawn"
    )


if __name__ == "__main__":
    main()
