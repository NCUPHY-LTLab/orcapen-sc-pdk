"""Record the surface bands SCGSim cuts on each study coupon, for the report's band map.

SCGSim builds each coupon's geometry from the study's own plan (``study_setup.build_plan``), the
way ``mesh()`` does, and stops before meshing: no mesh is made and no solver runs. The bands are
read from the SGB sidecar that build writes, which lists every face as it goes to the mesher,
with its surface group and band. Each face becomes a polygon in µm, arcs sampled every 5°.

- **SA** bands lie on the substrate–vacuum interface in the gaps.
- **MA** and **MS** bands lie on the top and bottom of the metal. On Route B the two faces have
  the same outline; the script checks that and keeps one set of metal bands for both.
- Band 0 is the strip within the first margin (0.5 µm) of the nearest distance origin, band 1
  lies between the two margins and band 2 beyond the second (1.0 µm). The origins are the gap
  edges and the edges of the lumped junction sheet (SCGSim ``geometry/sgb/bands/inset.py``).

Each coupon's record goes to ``<output>/<case>/band_geometry.json`` with the versions that cut it;
``plot_comparison.py`` draws the band map from that file alone.

    python record_band_geometry.py [--output ../data]
"""

from __future__ import annotations

import argparse
import json
import math
import tempfile
from collections import defaultdict
from pathlib import Path
from typing import Any, NamedTuple

from shapely import unary_union
from shapely.geometry import MultiPolygon, Polygon
from shapely.geometry.polygon import orient
from study_setup import (
    COUPONS,
    ES_DECLARED_INDUCTANCE_H,
    STUDY_DIR,
    Coupon,
    build_plan,
    electrostatic_sim,
    versions,
)

ARC_STEP_RAD = math.radians(5.0)
DECIMALS = 4  # 0.1 nm; SCGSim's grid is 1 nm
# A polygon must reproduce the area SCGSim wrote for its face; sampled arcs lose a little.
AREA_TOLERANCE = 1e-3
METAL = ("MA", "MS")


def main() -> None:
    """One band record per study coupon."""
    output = parse_arguments().output
    for coupon in COUPONS.values():
        path = output / coupon.case_prefix / "band_geometry.json"
        path.write_text(json.dumps(band_record(coupon), indent=1, ensure_ascii=False) + "\n")
        print(f"bands -> {path}")


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--output", type=Path, default=STUDY_DIR / "data")
    return parser.parse_args()


def band_record(coupon: Coupon) -> dict[str, Any]:
    """The coupon's bands, conductors and junction sheet as polygons, with what cut them."""
    sidecar = built_sidecar(coupon)
    faces = horizontal_faces(sidecar)
    regions = [
        {"surface": "SA", "interfaces": ["SA"], "band": band, "polygons": rings(shape)}
        for band, shape in sorted(union_by_band(faces, "SA").items())
    ] + [
        {"surface": "metal", "interfaces": list(METAL), "band": band, "polygons": rings(shape)}
        for band, shape in sorted(metal_bands(faces).items())
    ]
    return {
        "case": coupon.case_prefix,
        "coupon": coupon.factory,
        "margins_um": band_margins(sidecar),
        "source": {
            "versions": versions(),
            "sgb_model": sidecar["model"]["identity_digest"],
            "route": sidecar["model"]["route"],
            "grid_um": sidecar["model"]["grid_um"],
            "built": "SCGSim geometry build of the study plan, stopped before meshing",
        },
        "regions": regions,
        "conductors": {
            entity: rings(shape) for entity, shape in sorted(conductor_outlines(faces).items())
        },
        "junction_sheet": rings(
            unary_union([face.shape for face in faces if face.interface == "PORT"])
        ),
    }


def built_sidecar(coupon: Coupon) -> dict[str, Any]:
    """SCGSim's sidecar of the coupon's Route B geometry, built in a temporary folder."""
    plan = build_plan(coupon, ES_DECLARED_INDUCTANCE_H)
    with tempfile.TemporaryDirectory(prefix="band-geometry-") as folder:
        sim = electrostatic_sim(coupon, plan, Path(folder) / "run")
        # SCGSim 3.0.0rc6 has no public call that stops after the geometry build and keeps the
        # sidecar: simulation_drc builds the same geometry and deletes it. _build_geometry is the
        # step mesh() and simulation_drc share, so the bands are the ones the runs were meshed on.
        geometry = sim._build_geometry(Path(folder) / "geometry")  # noqa: SLF001
        return json.loads(geometry.artifacts.sidecar.read_text())


class Face(NamedTuple):
    """One horizontal face SCGSim wrote: its interface, band, conductors and polygon."""

    interface: str  # SA, MA, MS, or PORT for the junction sheet
    band: int | None
    entities: list[str]
    shape: Polygon


def horizontal_faces(sidecar: dict[str, Any]) -> list[Face]:
    """The banded faces and the junction sheet; walls and unbanded faces are not drawn."""
    faces = []
    for record in sidecar["face"].values():
        if record["kind"] != "horizontal" or record["group"] is None:
            continue
        group = sidecar["group"][record["group"]]
        if group["band"] is not None or group["interface_type"] == "PORT":
            band = group["band"]["index"] if group["band"] else None
            shape = face_polygon(sidecar, record)
            faces.append(Face(group["interface_type"], band, group["entities"], shape))
    return faces


def face_polygon(sidecar: dict[str, Any], record: dict[str, Any]) -> Polygon:
    """The face's wires as one polygon: the largest ring outside, the others its holes."""
    loops = sorted(
        (loop_points(sidecar, loop) for loop in record["loops"]),
        key=lambda points: Polygon(points).area,
        reverse=True,
    )
    shape = Polygon(loops[0], loops[1:])
    if not math.isclose(shape.area, record["area_um2"], rel_tol=AREA_TOLERANCE):
        raise ValueError(
            f"face of {record['group']}: polygon area {shape.area} µm² against SCGSim's "
            f"{record['area_um2']} µm²"
        )
    return shape


def loop_points(sidecar: dict[str, Any], loop: dict[str, Any]) -> list[tuple[float, float]]:
    """A written wire as points in µm, each edge travelled the way the loop says."""
    points: list[tuple[float, float]] = []
    for edge_id, backwards in zip(loop["edges"], loop["reversed"], strict=True):
        edge = sidecar["edge"][edge_id]
        start, end = (tuple(sidecar["vertex"][v]["position_um"][:2]) for v in edge["vertices"])
        path = arc_points(start, end, edge["arc"]) if edge["arc"] else [start, end]
        points.extend((path[::-1] if backwards else path)[:-1])
    return points


def arc_points(
    start: tuple[float, float], end: tuple[float, float], arc: dict[str, Any]
) -> list[tuple[float, float]]:
    """Points on the circle from start to end, in the arc's own direction, every 5° or closer."""
    (cx, cy), radius = arc["centre_um"], arc["radius_um"]
    first = math.atan2(start[1] - cy, start[0] - cx)
    last = math.atan2(end[1] - cy, end[0] - cx)
    sweep = (last - first) % math.tau if arc["ccw"] else -((first - last) % math.tau)
    steps = max(1, math.ceil(abs(sweep) / ARC_STEP_RAD))
    inner = [
        (
            cx + radius * math.cos(first + sweep * k / steps),
            cy + radius * math.sin(first + sweep * k / steps),
        )
        for k in range(1, steps)
    ]
    return [start, *inner, end]


def union_by_band(faces: list[Face], interface: str) -> dict[int, Polygon | MultiPolygon]:
    """One shape per band of an interface, over all its faces."""
    shapes = defaultdict(list)
    for face in faces:
        if face.interface == interface and face.band is not None:
            shapes[face.band].append(face.shape)
    return {band: unary_union(parts) for band, parts in shapes.items()}


def metal_bands(faces: list[Face]) -> dict[int, Polygon | MultiPolygon]:
    """MA's bands, after checking that MS (the metal's bottom face) has the same ones."""
    top, bottom = (union_by_band(faces, interface) for interface in METAL)
    if top.keys() != bottom.keys() or any(
        top[band].symmetric_difference(bottom[band]).area > AREA_TOLERANCE * top[band].area
        for band in top
    ):
        raise ValueError("MA and MS bands differ in outline; the band map draws them as one")
    return top


def conductor_outlines(faces: list[Face]) -> dict[str, Polygon | MultiPolygon]:
    """Each conductor's footprint: the union of its MA bands."""
    shapes = defaultdict(list)
    for face in faces:
        if face.interface == "MA":
            for entity in face.entities:
                shapes[entity].append(face.shape)
    return {entity: unary_union(parts) for entity, parts in shapes.items()}


def band_margins(sidecar: dict[str, Any]) -> list[float]:
    """The margins every band family was cut at, in µm (the study sets one pair for all)."""
    margins = {tuple(family["margins_um"]) for family in sidecar["band_family"].values()}
    if len(margins) != 1:
        raise ValueError(f"band families were cut at different margins: {sorted(margins)}")
    return list(margins.pop())


def rings(shape: Polygon | MultiPolygon) -> list[list[list[list[float]]]]:
    """Polygons as rings of [x, y] in µm: outside counter-clockwise first, then holes clockwise."""
    polygons = shape.geoms if isinstance(shape, MultiPolygon) else [shape]
    return [
        [
            [[round(x, DECIMALS), round(y, DECIMALS)] for x, y in ring.coords]
            for ring in (oriented.exterior, *oriented.interiors)
        ]
        for oriented in (orient(polygon, sign=1.0) for polygon in polygons)
    ]


if __name__ == "__main__":
    main()
