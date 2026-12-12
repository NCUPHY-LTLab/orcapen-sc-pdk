"""The SimplePad benchmark's mesh inspection reads SCGSim's mesh records.

The run folder is written the way SCGSim writes it (mesh manifest, quality report, handoff
metadata, sibling archive); only the mesh bytes are a stand-in, since the inspection hashes the
mesh and never opens it.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import math
import tarfile
from pathlib import Path

import pytest

SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "notebooks/ComponentSimulation/SimplePad/electrostatic_benchmark/scripts/mesh_inspection.py"
)
spec = importlib.util.spec_from_file_location("mesh_inspection", SCRIPT)
mesh_inspection = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mesh_inspection)

MESH_BYTES = b"mesh"
REGIONS = [
    {"dimension": 3, "attribute": 1, "name": "substrate", "element_count": 10},
    {"dimension": 2, "attribute": 7, "name": "pad", "element_count": 4},
]
CONFIG = {
    "Domains": {"Materials": [{"Attributes": [1]}]},
    "Boundaries": {"Ground": {"Attributes": [7]}},
}


def write_json(path: Path, content: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(content))


def sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def prepare_run(tmp_path: Path, *, min_quality: float = 0.04, config: dict | None = None) -> Path:
    run_dir = tmp_path / "palace"
    (run_dir / "mesh").mkdir(parents=True)
    (run_dir / "palace.msh").write_bytes(MESH_BYTES)
    write_json(run_dir / "config.json", CONFIG if config is None else config)
    report = {
        "mesh": {
            "min_quality": min_quality,
            "bad_count": 0,
            "tetrahedra": 10,
            "measured_on": "linear mesh before elevation",
        }
    }
    write_json(run_dir / "mesh/model.quality.json", report)
    pinned = sha256((run_dir / "mesh/model.quality.json").read_bytes())
    write_json(
        run_dir / "metadata/mesh_manifest.json",
        {
            "meshing": {
                "quality_measure": "minSICN",
                "threshold": 0.01,
                "stop": "clean",
                "quality_report": {"path": "mesh/model.quality.json", "sha256": pinned},
                "statistics": {"physical_regions": REGIONS},
            }
        },
    )
    write_json(
        run_dir / "metadata/palace_handoff_metadata.json",
        {
            "hashes": [
                {"path": "palace.msh", "sha256": sha256(MESH_BYTES)},
                {
                    "path": "metadata/mesh_manifest.json",
                    "sha256": sha256((run_dir / "metadata/mesh_manifest.json").read_bytes()),
                },
            ]
        },
    )
    with tarfile.open(tmp_path / "palace.tar.gz", "w:gz") as archive:
        archive.add(run_dir / "palace.msh", arcname="palace/palace.msh")
    return run_dir


def test_a_clean_run_folder_may_be_submitted(tmp_path: Path) -> None:
    inspection = mesh_inspection.inspect_mesh(prepare_run(tmp_path), "handoff-1")
    assert inspection["verdict"]["submit"] is True
    assert inspection["scgsim_quality"]["min_sicn"] == 0.04
    assert inspection["scgsim_quality"]["threshold"] == 0.01
    assert inspection["mesh_sha256"] == sha256(MESH_BYTES)


@pytest.mark.parametrize("min_quality", [0.0, -0.2, math.nan, math.inf])
def test_a_min_sicn_that_is_not_positive_and_finite_blocks_submission(
    tmp_path: Path, min_quality: float
) -> None:
    run_dir = prepare_run(tmp_path, min_quality=min_quality)
    verdict = mesh_inspection.inspect_mesh(run_dir, "handoff-1")["verdict"]
    assert verdict["min_sicn_positive_and_finite"] is False
    assert verdict["submit"] is False


def test_a_config_attribute_that_is_not_a_group_blocks_submission(tmp_path: Path) -> None:
    config = {"Domains": {"Materials": [{"Attributes": [1, 2]}]}, "Boundaries": {}}
    inspection = mesh_inspection.inspect_mesh(prepare_run(tmp_path, config=config), "handoff-1")
    assert inspection["config_attributes"]["missing"] == [{"section": "Domains", "attribute": 2}]
    assert inspection["verdict"]["submit"] is False


def test_a_boundary_attribute_must_be_a_surface_group(tmp_path: Path) -> None:
    config = {"Domains": {}, "Boundaries": {"Ground": {"Attributes": [1]}}}
    inspection = mesh_inspection.inspect_mesh(prepare_run(tmp_path, config=config), "handoff-1")
    assert inspection["config_attributes"]["missing"] == [{"section": "Boundaries", "attribute": 1}]


def test_a_mesh_changed_after_the_handoff_blocks_submission(tmp_path: Path) -> None:
    run_dir = prepare_run(tmp_path)
    (run_dir / "palace.msh").write_bytes(b"changed")
    verdict = mesh_inspection.inspect_mesh(run_dir, "handoff-1")["verdict"]
    assert verdict["mesh_is_the_handoff_seal"] is False
    assert verdict["archive_holds_this_mesh"] is False
    assert verdict["submit"] is False


def test_a_quality_report_that_is_not_the_manifest_pin_blocks_submission(tmp_path: Path) -> None:
    run_dir = prepare_run(tmp_path)
    write_json(
        run_dir / "mesh/model.quality.json",
        {
            "mesh": {
                "min_quality": 0.9,
                "bad_count": 0,
                "tetrahedra": 1,
                "measured_on": "linear mesh before elevation",
            }
        },
    )
    verdict = mesh_inspection.inspect_mesh(run_dir, "handoff-1")["verdict"]
    assert verdict["quality_report_is_the_manifest_pin"] is False
    assert verdict["submit"] is False


def test_a_manifest_and_report_replaced_together_block_submission(tmp_path: Path) -> None:
    run_dir = prepare_run(tmp_path)
    report = {
        "mesh": {
            "min_quality": 0.9,
            "bad_count": 0,
            "tetrahedra": 1,
            "measured_on": "linear mesh before elevation",
        }
    }
    write_json(run_dir / "mesh/model.quality.json", report)
    manifest = read_json(run_dir / "metadata/mesh_manifest.json")
    manifest["meshing"]["quality_report"]["sha256"] = sha256(
        (run_dir / "mesh/model.quality.json").read_bytes()
    )
    write_json(run_dir / "metadata/mesh_manifest.json", manifest)
    verdict = mesh_inspection.inspect_mesh(run_dir, "handoff-1")["verdict"]
    assert verdict["quality_report_is_the_manifest_pin"] is True
    assert verdict["mesh_manifest_is_the_handoff_seal"] is False
    assert verdict["submit"] is False


def read_json(path: Path) -> dict:
    return json.loads(path.read_text())
