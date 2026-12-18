"""Entries of a cell's `component_semantics`, written in one place.

`component_semantics` is the record in `c.info` that tells SCGSim which
polygons of a cell are conductors (schema version 2). This module writes the
entry that cells repeat, so a change to its format is made here. The cell still
decides which conductors it names, at which points, and the record's other
sections. SCGSim owns the schema.
"""

from collections.abc import Mapping
from typing import Any

from gdsfactory.typings import Layer

from orcapen_sc_pdk.helpers.layout.geometry import Point


def conductor_region(
    semantic_id: str,
    level: str,
    layer: Layer,
    selector_point_um: Point,
    metadata: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Return one `conductor_regions` entry: the polygon on `layer` under the selector point.

    `level` is the PDK stack level of the conductor, such as `"D0_TOP_M1"`, and
    `layer` its drawn GDS layer. `metadata`, when given, is the entry's
    `metadata`, for example `{"physical_net": "Disk"}`; without it the entry has
    none.

    Example:
        c.info["component_semantics"] = {
            "schema_version": 2,
            "conductor_regions": [
                conductor_region("PAD", "D0_TOP_M1", LAYER.D0_TOP_M1_DRAW, (0.0, 0.0)),
            ],
        }
    """

    region = {
        "semantic_id": semantic_id,
        "level": level,
        "gds_layer": tuple(int(value) for value in layer),
        "geometry": {"geometry_source": "gds_polygon", "selector_point_um": selector_point_um},
    }
    if metadata is not None:
        region["metadata"] = dict(metadata)
    return region


__all__ = ["conductor_region"]
