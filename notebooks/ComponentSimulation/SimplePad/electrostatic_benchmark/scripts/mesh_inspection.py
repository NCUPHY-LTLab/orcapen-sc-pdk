"""Inspect the freshly prepared run folder before it is submitted.

The mesh quality is SCGSim's: ``mesh()`` checks the minSICN (minimum signed inverse condition
number) of every tetrahedron and writes a quality report to ``mesh/``. The mesh manifest pins that
report and records the physical groups read back from the written ``palace.msh``. This module reads
those records and does not open the mesh. It adds only what SCGSim does not record: that every
attribute the Palace ``config.json`` names is a physical group of the right dimension, and that the
handoff archive packs this exact ``palace.msh``.

No cell is removed or healed and no acceptance threshold is set beyond "positive and finite": the
minSICN of a mesh SCGSim delivered must be a positive, finite number (a negative minSICN is an
inverted element). SCGSim's own threshold is recorded, not reapplied. Junction contacts are not
checked: this Electrostatic run uses no junction sheet.

It does not establish AMR mesh quality, field convergence or physical validity.
"""

from __future__ import annotations

import hashlib
import json
import math
import tarfile
from pathlib import Path
from typing import Any, BinaryIO

MESH_MANIFEST = "metadata/mesh_manifest.json"
HANDOFF_METADATA = "metadata/palace_handoff_metadata.json"
MESH_FILE = "palace.msh"
CONFIG_SECTIONS = (("Domains", 3), ("Boundaries", 2))  # config section and the dimension it names


def inspect_mesh(run_dir: Path, handoff_id: str) -> dict[str, Any]:
    """Inspect ``run_dir`` from SCGSim's mesh records, its config and its handoff archive."""
    mesh_path = run_dir / MESH_FILE
    mesh_sha256 = file_sha256(mesh_path)
    manifest = read_json(run_dir / MESH_MANIFEST)["meshing"]
    manifest_sha256 = file_sha256(run_dir / MESH_MANIFEST)
    report_check = quality_report_check(run_dir, manifest)
    quality = report_check["report"]["mesh"]
    groups = physical_groups(manifest)
    attributes = config_attribute_check(read_json(run_dir / "config.json"), groups)
    sealed = sealed_sha256(run_dir, MESH_FILE)
    sealed_manifest = sealed_sha256(run_dir, MESH_MANIFEST)
    archive = archive_check(run_dir, mesh_sha256)
    verdict = {
        "mesh_manifest_is_the_handoff_seal": sealed_manifest == manifest_sha256,
        "quality_report_is_the_manifest_pin": report_check["matches_manifest"],
        "min_sicn_positive_and_finite": positive_and_finite(quality["min_quality"]),
        "config_attributes_are_groups": not attributes["missing"],
        "mesh_is_the_handoff_seal": sealed == mesh_sha256,
        "archive_holds_this_mesh": archive["matches"],
    }
    return {
        "handoff_id": handoff_id,
        "mesh_path": str(mesh_path),
        "mesh_sha256": mesh_sha256,
        "verdict": {**verdict, "submit": all(verdict.values())},
        "scgsim_quality": {
            "report": report_check["path"],
            "report_sha256": report_check["sha256"],
            "measure": manifest["quality_measure"],
            "threshold": manifest["threshold"],
            "stop": manifest["stop"],
            "measured_on": quality["measured_on"],
            "tetrahedra": quality["tetrahedra"],
            "min_sicn": quality["min_quality"],
            "below_threshold": quality["bad_count"],
        },
        "physical_groups": groups,
        "config_attributes": attributes,
        "handoff_seal_sha256": sealed,
        "mesh_manifest_sha256": manifest_sha256,
        "archive": archive,
    }


def quality_report_check(run_dir: Path, manifest: dict[str, Any]) -> dict[str, Any]:
    """SCGSim's quality report, and whether it is the file the mesh manifest pins by SHA-256."""
    pin = manifest["quality_report"]
    path = run_dir / pin["path"]
    sha256 = file_sha256(path)
    return {
        "path": pin["path"],
        "sha256": sha256,
        "matches_manifest": sha256 == pin["sha256"],
        "report": read_json(path),
    }


def positive_and_finite(value: float) -> bool:
    """Whether ``value`` is a finite number above zero."""
    return math.isfinite(value) and value > 0


def physical_groups(manifest: dict[str, Any]) -> list[dict[str, Any]]:
    """The physical groups SCGSim read back from the written mesh (dim, tag, name, size)."""
    return [
        {
            "dim": region["dimension"],
            "tag": region["attribute"],
            "name": region["name"],
            "elements": region["element_count"],
        }
        for region in manifest["statistics"]["physical_regions"]
    ]


def config_attribute_check(config: dict[str, Any], groups: list[dict[str, Any]]) -> dict[str, Any]:
    """Every ``Attributes`` list of the config's Domains (3D) and Boundaries (2D) vs the mesh."""
    present = {(group["dim"], group["tag"]) for group in groups}
    named = {
        section: sorted(set(attributes_in(config.get(section, {}))))
        for section, _ in CONFIG_SECTIONS
    }
    missing = [
        {"section": section, "attribute": tag}
        for section, dim in CONFIG_SECTIONS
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


def sealed_sha256(run_dir: Path, relative: str) -> str | None:
    """The SHA-256 the handoff sealed for ``relative`` when it was prepared."""
    hashes = read_json(run_dir / HANDOFF_METADATA)["hashes"]
    return next((entry["sha256"] for entry in hashes if entry["path"] == relative), None)


def archive_check(run_dir: Path, expected_sha256: str) -> dict[str, Any]:
    """Whether a handoff archive beside or inside the run folder packs this exact ``palace.msh``."""
    archives = sorted(run_dir.parent.glob("*.tar.gz")) + sorted(run_dir.glob("**/*.tar.gz"))
    for archive in archives:
        with tarfile.open(archive) as bundle:
            member = next(
                (item for item in bundle.getmembers() if item.name.endswith(MESH_FILE)), None
            )
            if member is None:
                continue
            return {
                "archive": str(archive),
                "member": member.name,
                "matches": stream_sha256(bundle.extractfile(member)) == expected_sha256,
            }
    return {"archive": None, "member": None, "matches": False}


def read_json(path: Path) -> Any:
    """The parsed JSON file at ``path``."""
    return json.loads(path.read_text())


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
