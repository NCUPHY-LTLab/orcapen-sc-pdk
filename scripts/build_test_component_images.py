"""Redraw the source-layout images of docs/public-pdk-examples/test-components.md.

Each image is drawn from the registered cell, through the GDSFactory public API
(`Component.get_polygons`), as XY polygons in micrometres: the metal the cell
draws, its die, its ground mask and its locator or bridge layers. A simulation
cell draws no ground, so none is plotted; SCGSim derives it as die minus mask.
The footer carries a digest of the plotted polygons. The script also writes
`SOURCE-PROVENANCE.json` beside the images. Output is deterministic, so
re-running leaves no diff.

    uv run python scripts/build_test_component_images.py [IMAGE ...]
"""

from __future__ import annotations

import hashlib
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

import gdsfactory as gf
import matplotlib
import matplotlib.pyplot as plt
from matplotlib.patches import Patch, PathPatch
from matplotlib.path import Path as MplPath

from orcapen_sc_pdk.pdk import PDK, activate
from orcapen_sc_pdk.tech import LAYER

plt.switch_backend("Agg")

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs/_static/images/test-components"
PROVENANCE = OUTPUT / "SOURCE-PROVENANCE.json"
CELL_DIR = ROOT / "orcapen_sc_pdk/cells/simulation/scgsim"

# Layer name -> (legend text, fill colour, opacity, edge colour, draw order, dashed edge).
# Lower order is drawn first. The die is a pale footprint; the mask is an outline, not metal.
STYLES = {
    "D0_SUBSTRATE_AREA": ("D0 die", "#e2e8f0", 1.0, "#94a3b8", 0, False),
    "D1_SUBSTRATE_AREA": ("D1 die", "#e2e8f0", 1.0, "#94a3b8", 0, False),
    "D0_TOP_GROUND_MASK": ("GROUND_MASK (not metal)", "none", 1.0, "#475569", 5, True),
    "D1_BOTTOM_GROUND_MASK": ("GROUND_MASK (not metal)", "none", 1.0, "#475569", 5, True),
    "D0_TOP_M1_DRAW": ("M1 DRAW", "#0f766e", 1.0, "none", 2, False),
    "D0_TOP_SIM_BOUNDARY": ("junction locator (nonmetal)", "#c0262d", 1.0, "none", 4, False),
    "D0_TOP_AB_DRAW": ("airbridge deck", "#7a4fa3", 0.9, "none", 3, False),
    "D0_TOP_AB_VIA": ("airbridge pier", "#e0a526", 0.9, "#7a4a00", 4, False),
    "D0_D1_INDIUM_BUMP": ("indium bump", "#d99a27", 1.0, "none", 3, False),
    "D0_D1_UNDER_BUMP": ("UBM (source-only)", "none", 1.0, "#9b4f96", 4, True),
}


@dataclass
class Panel:
    title: str
    layers: tuple[str, ...] | None = None  # None: every styled layer
    window: tuple[float, float, float, float] | None = None  # x0, y0, x1, y1; None: fit


@dataclass
class Image:
    key: str
    cell: str
    source_file: str
    settings: dict = field(default_factory=dict)
    panels: tuple[Panel, ...] = ()
    note: str = ""


def pad_detail(half: float = 135.0) -> Panel:
    return Panel("Detail: opening, junction locator", window=(-half, -half, half, half))


def strip_detail(x: float) -> Panel:
    return Panel("Detail: endpoint", window=(x - 40.0, -60.0, x + 40.0, 60.0))


IMAGES = (
    Image(
        "01",
        "grounded_square_pad_qubit_coupon",
        "grounded_pad_qubit_coupon.py",
        panels=(Panel("Die and pad"), pad_detail()),
    ),
    Image(
        "02",
        "grounded_circular_pad_qubit_coupon",
        "grounded_pad_qubit_coupon.py",
        panels=(Panel("Die and disk"), pad_detail()),
    ),
    Image(
        "03",
        "grounded_circular_pad_qubit_coupon",
        "grounded_pad_qubit_coupon.py",
        {"inner_radius_um": 80.0},
        (Panel("Die and annulus"), pad_detail()),
    ),
    Image(
        "04a",
        "straight_to_circular_strip",
        "grounded_pad_qubit_coupon.py",
        panels=(Panel("Die and strip"), strip_detail(0.0)),
    ),
    Image(
        "04b",
        "interpolation_spline_strip",
        "spline_strip.py",
        panels=(Panel("Die and strip"), strip_detail(-200.0)),
    ),
    Image(
        "04c",
        "bspline_strip",
        "spline_strip.py",
        panels=(Panel("Die and strip"), strip_detail(-200.0)),
    ),
    Image(
        "05",
        "finite_ground_cpw_coupon",
        "cpw_coupons.py",
        panels=(
            Panel("Die, signal and mask"),
            Panel("Detail: signal and gaps", window=(-40, -30, 40, 30)),
        ),
    ),
    Image(
        "06",
        "flip_chip_pad_coupon",
        "test_components.py",
        panels=(
            Panel(
                "Lower die (D0_TOP) and four bumps",
                (
                    "D0_SUBSTRATE_AREA",
                    "D0_TOP_M1_DRAW",
                    "D0_TOP_GROUND_MASK",
                    "D0_TOP_SIM_BOUNDARY",
                    "D0_D1_INDIUM_BUMP",
                    "D0_D1_UNDER_BUMP",
                ),
            ),
            Panel(
                "Upper die (D1_BOTTOM): empty mask, nothing drawn",
                ("D1_SUBSTRATE_AREA", "D1_BOTTOM_GROUND_MASK"),
            ),
            Panel(
                "Detail: lower-left bump",
                ("D0_TOP_M1_DRAW", "D0_D1_INDIUM_BUMP", "D0_D1_UNDER_BUMP"),
                (-285, -285, -215, -215),
            ),
        ),
    ),
    Image(
        "07",
        "cpw_airbridge_coupon",
        "test_components.py",
        panels=(
            Panel("Die, signal, mask and airbridge"),
            Panel("Detail: upper pier and deck overlap", window=(-25, 25, 25, 60)),
        ),
    ),
)

FILES = {image.key: f"{image.key}-source.png" for image in IMAGES}


def layer_names() -> dict[tuple[int, int], str]:
    return {tuple(gf.get_layer_tuple(member)): member.name for member in LAYER}


def to_path(polygon, dbu: float) -> MplPath:
    """One polygon, hull first and holes after, in micrometres."""
    dpolygon = polygon.to_dtype(dbu)
    rings = [list(dpolygon.each_point_hull())]
    rings += [list(dpolygon.each_point_hole(i)) for i in range(dpolygon.holes())]
    vertices, codes = [], []
    for ring in rings:
        points = [(point.x, point.y) for point in ring]
        vertices += points + [points[0]]
        codes += [MplPath.MOVETO] + [MplPath.LINETO] * (len(points) - 1) + [MplPath.CLOSEPOLY]
    return MplPath(vertices, codes)


def styled_layers(component, names, wanted):
    """Styled layers the cell draws, bottom to top: (order, layer, name, shapes)."""
    found = []
    for layer, shapes in component.get_polygons(by="tuple").items():
        name = names.get(tuple(layer))
        if name in STYLES and (wanted is None or name in wanted):
            found.append((STYLES[name][4], tuple(layer), name, shapes))
    return sorted(found, key=lambda item: (item[0], item[1]))


def polygon_digest(component, names) -> str:
    """SHA-256 of every styled polygon's integer-nanometre points, in layer order."""
    digest = hashlib.sha256()
    for _, layer, name, shapes in styled_layers(component, names, None):
        digest.update(f"{name}/{layer}".encode())
        for shape in sorted(shapes, key=lambda s: (s.bbox().left, s.bbox().bottom)):
            points = [(p.x, p.y) for p in shape.each_point_hull()]
            digest.update(repr(points).encode())
    return digest.hexdigest()


def draw_panel(axes, component, names, panel: Panel):
    handles, seen = [], set()
    for _, layer, name, shapes in styled_layers(component, names, panel.layers):
        text, fill, opacity, edge, order, dashed = STYLES[name]
        compound = MplPath.make_compound_path(*(to_path(s, component.kcl.dbu) for s in shapes))
        face = matplotlib.colors.to_rgba(fill, opacity) if fill != "none" else "none"
        axes.add_patch(
            PathPatch(
                compound,
                facecolor=face,
                edgecolor=edge,
                linewidth=0.9 if dashed else 0.4,
                linestyle="--" if dashed else "-",
                zorder=order,
            )
        )
        if text not in seen:
            seen.add(text)
            handles.append(
                Patch(
                    facecolor=face,
                    edgecolor=edge,
                    linestyle="--" if dashed else "-",
                    label=f"{text} {layer[0]}/{layer[1]}",
                )
            )
    axes.autoscale_view()
    if panel.window:
        x0, y0, x1, y1 = panel.window
        axes.set_xlim(x0, x1)
        axes.set_ylim(y0, y1)
    else:
        axes.margins(0.05)
    axes.set_aspect("equal")
    axes.set_title(panel.title, fontsize=10)
    axes.set_xlabel("X (µm)")
    axes.set_ylabel("Y (µm)")
    return handles


def draw_image(image: Image, names) -> dict:
    component = PDK.get_component(image.cell, **image.settings)
    digest = polygon_digest(component, names)
    count = len(image.panels)
    figure, axes_list = plt.subplots(1, count, figsize=(5.6 * count, 5.2), squeeze=False)
    handles: dict[str, Patch] = {}
    for axes, panel in zip(axes_list[0], image.panels, strict=True):
        for handle in draw_panel(axes, component, names, panel):
            handles.setdefault(handle.get_label(), handle)
    figure.suptitle(
        f"{image.key}  {image.cell}  (source XY polygons, micrometres; "
        "ground is derived by SCGSim, not drawn)",
        fontsize=10,
    )
    figure.legend(
        handles=list(handles.values()),
        loc="lower center",
        bbox_to_anchor=(0.5, 0.035),
        ncol=min(len(handles), 4),
        frameon=False,
    )
    figure.text(
        0.5,
        0.012,
        f"source: {image.cell}({', '.join(f'{k}={v}' for k, v in image.settings.items())}) "
        f"| polygon sha256 {digest[:16]} | not native lowering or solver evidence",
        ha="center",
        fontsize=7,
    )
    figure.tight_layout(rect=(0, 0.16, 1, 0.95))
    path = OUTPUT / FILES[image.key]
    figure.savefig(path, dpi=150, bbox_inches="tight", pad_inches=0.15, metadata={"Software": None})
    plt.close(figure)
    return {
        "filename": path.name,
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "source_binding": {
            "factory": image.cell,
            "settings": image.settings,
            "polygon_sha256": digest,
            "layers": {
                f"{layer[0]}/{layer[1]}": {"name": name, "polygons": len(shapes)}
                for _, layer, name, shapes in styled_layers(component, names, None)
            },
        },
        "panels": [
            {"title": p.title, "window_um": list(p.window) if p.window else "fit to polygons"}
            for p in image.panels
        ],
    }


def main(keys: list[str]) -> None:
    activate()
    names = layer_names()
    selected = [image for image in IMAGES if not keys or image.key in keys]
    records = {image.key: draw_image(image, names) for image in selected}
    if PROVENANCE.exists():
        previous = {r["filename"]: r for r in json.loads(PROVENANCE.read_text())["images"]}
    else:
        previous = {}
    for key, record in records.items():
        previous[FILES[key]] = record
    sources = {
        image.source_file: hashlib.sha256((CELL_DIR / image.source_file).read_bytes()).hexdigest()
        for image in IMAGES
    }
    document = {
        "classification": "PUBLIC_DOCUMENTATION_SOURCE_IMAGES",
        "units": "micrometres",
        "generator": "scripts/build_test_component_images.py",
        "method": "Component.get_polygons(by='tuple') of the registered cell; no GDS, native or "
        "solver output. Ground is not drawn: SCGSim derives it as die minus mask (R19).",
        "factory_sources": [
            {"path": f"orcapen_sc_pdk/cells/simulation/scgsim/{name}", "sha256": sha}
            for name, sha in sorted(sources.items())
        ],
        "images": [previous[name] for name in sorted(previous)],
    }
    PROVENANCE.write_text(json.dumps(document, indent=2) + "\n")
    for image in selected:
        print(OUTPUT / FILES[image.key])


if __name__ == "__main__":
    main(sys.argv[1:])
