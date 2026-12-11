"""Inspect the freshly written ``palace.msh`` before it is run.

Bound to the mesh's SHA-256 and the handoff ID. It checks that every node coordinate is finite,
that every tetrahedron has a positive signed volume, and that every attribute the Palace
``config.json`` names is a physical group of the mesh of the right dimension; it records the
physical groups, the volume and minSICN (minimum signed inverse condition number) extrema, and
confirms the inspected mesh is the one the handoff archive packs. No cell is removed or healed and
no acceptance threshold is set beyond "positive and finite"; the record is the evidence.

It does not establish AMR mesh quality, field convergence or physical validity. Junction
contacts are not checked: this Electrostatic run uses no junction sheet.
"""

from __future__ import annotations

import hashlib
import json
import tarfile
from pathlib import Path
from typing import Any, BinaryIO

import gmsh
import numpy as np

TETRAHEDRON = 4  # Gmsh element type of a 4-node tetrahedron


def inspect_mesh(run_dir: Path, handoff_id: str) -> dict[str, Any]:
    """Inspect ``run_dir/palace.msh`` against its config and handoff archive."""
    mesh_path = run_dir / "palace.msh"
    config = json.loads((run_dir / "config.json").read_text())
    gmsh.initialize()
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.open(str(mesh_path))
        nodes = node_check()
        tetrahedra = tetrahedron_check()
        groups = physical_groups()
    finally:
        gmsh.finalize()
    attributes = config_attribute_check(config, groups)
    archive = archive_check(run_dir, mesh_path)
    verdict = {
        "finite_coordinates": nodes["finite"],
        "positive_volumes": tetrahedra["nonpositive_volume_count"] == 0,
        "config_attributes_are_groups": not attributes["missing"],
        "archive_holds_this_mesh": archive["matches"],
    }
    return {
        "handoff_id": handoff_id,
        "mesh_path": str(mesh_path),
        "mesh_sha256": file_sha256(mesh_path),
        "verdict": {**verdict, "submit": all(verdict.values())},
        "nodes": nodes,
        "tetrahedra": tetrahedra,
        "physical_groups": groups,
        "config_attributes": attributes,
        "archive": archive,
    }


def node_check() -> dict[str, Any]:
    """Node count, whether every coordinate is finite, and the bounding box in the mesh's units."""
    _, coordinates, _ = gmsh.model.mesh.getNodes()
    xyz = coordinates.reshape(-1, 3)
    return {
        "count": int(len(xyz)),
        "finite": bool(np.isfinite(xyz).all()),
        "bounding_box": [xyz.min(axis=0).tolist(), xyz.max(axis=0).tolist()],
    }


def tetrahedron_check() -> dict[str, Any]:
    """Signed volumes and minSICN of every tetrahedron; other 3D element types are counted."""
    types, tags, node_tags = gmsh.model.mesh.getElements(dim=3)
    other = {int(t): int(len(g)) for t, g in zip(types, tags, strict=True) if t != TETRAHEDRON}
    position = list(types).index(TETRAHEDRON)
    element_tags = tags[position]
    corners = node_tags[position].reshape(-1, 4)
    all_tags, coordinates, _ = gmsh.model.mesh.getNodes()
    order = np.argsort(all_tags)
    xyz = coordinates.reshape(-1, 3)[order]
    points = xyz[np.searchsorted(all_tags[order], corners)]
    edges = points[:, 1:, :] - points[:, :1, :]
    volumes = np.linalg.det(edges) / 6.0
    quality = np.asarray(gmsh.model.mesh.getElementQualities(element_tags, "minSICN"))
    return {
        "count": int(len(element_tags)),
        "other_3d_element_types": other,
        "nonpositive_volume_count": int(np.count_nonzero(volumes <= 0)),
        "volume_min": float(volumes.min()),
        "volume_max": float(volumes.max()),
        "min_sicn": float(quality.min()),
        "min_sicn_percentiles": {
            str(p): float(np.percentile(quality, p)) for p in (0.01, 0.1, 1, 50)
        },
    }


def physical_groups() -> list[dict[str, Any]]:
    """Every physical group: dimension, tag, name and how many model entities it holds."""
    return [
        {
            "dim": int(dim),
            "tag": int(tag),
            "name": gmsh.model.getPhysicalName(dim, tag),
            "entities": len(gmsh.model.getEntitiesForPhysicalGroup(dim, tag)),
        }
        for dim, tag in gmsh.model.getPhysicalGroups()
    ]


def config_attribute_check(config: dict[str, Any], groups: list[dict[str, Any]]) -> dict[str, Any]:
    """Every ``Attributes`` list of the config's Domains (3D) and Boundaries (2D) vs the mesh."""
    present = {(group["dim"], group["tag"]) for group in groups}
    named = {
        "Domains": sorted(set(attributes_in(config.get("Domains", {})))),
        "Boundaries": sorted(set(attributes_in(config.get("Boundaries", {})))),
    }
    missing = [
        {"section": section, "attribute": tag}
        for section, dim in (("Domains", 3), ("Boundaries", 2))
        for tag in named[section]
        if (dim, tag) not in present
    ]
    return {"named": named, "missing": missing}


def attributes_in(node: Any) -> list[int]:
    """Every integer of every ``Attributes`` list below ``node``."""
    if isinstance(node, dict):
        found = []
        for key, value in node.items():
            if key == "Attributes":
                found.extend(int(tag) for tag in value)
            else:
                found.extend(attributes_in(value))
        return found
    if isinstance(node, list):
        return [tag for item in node for tag in attributes_in(item)]
    return []


def archive_check(run_dir: Path, mesh_path: Path) -> dict[str, Any]:
    """Whether a handoff archive beside or inside the run folder packs this exact ``palace.msh``."""
    expected = file_sha256(mesh_path)
    archives = sorted(run_dir.parent.glob("*.tar.gz")) + sorted(run_dir.glob("**/*.tar.gz"))
    for archive in archives:
        with tarfile.open(archive) as bundle:
            member = next(
                (item for item in bundle.getmembers() if item.name.endswith("palace.msh")), None
            )
            if member is None:
                continue
            return {
                "archive": str(archive),
                "member": member.name,
                "matches": stream_sha256(bundle.extractfile(member)) == expected,
            }
    return {"archive": None, "member": None, "matches": False}


def file_sha256(path: Path) -> str:
    """The SHA-256 of one file."""
    with path.open("rb") as handle:
        return stream_sha256(handle)


def stream_sha256(handle: BinaryIO) -> str:
    """The SHA-256 of an open binary stream, read in 16 MiB blocks (the mesh is large)."""
    digest = hashlib.sha256()
    while block := handle.read(1 << 24):
        digest.update(block)
    return digest.hexdigest()
