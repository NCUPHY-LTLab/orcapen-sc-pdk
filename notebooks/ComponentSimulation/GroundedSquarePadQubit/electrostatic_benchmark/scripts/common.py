"""Shared paths, file names and helpers of the Grounded Square Pad Qubit Electrostatic benchmark scripts.

Nothing here knows a host: the run root, the Palace install and the data folder come from
environment variables (or the command line of each script).

    GROUNDED_SQUARE_PAD_QUBIT_RUN_ROOT      folder that holds one case folder per run (prepare writes there)
    GROUNDED_SQUARE_PAD_QUBIT_DATA_DIR      folder of the result tables (default: ../data next to scripts/)
    PALACE_EXECUTABLE       path of the Palace wrapper (the PR #1123 build)
    PALACE_SETUP_COMMAND    shell command that sets up that build's environment (optional)
    PALACE_LABEL            free-text identity of the build, written to the prepare record
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from pathlib import Path

RECIPE_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("GROUNDED_SQUARE_PAD_QUBIT_DATA_DIR", RECIPE_DIR.parent / "data"))

RUN_FOLDER = "palace"  # the Palace run folder under a case folder
PREPARE_RECORD_FILE = "prepare_record.json"
MESH_INSPECTION_FILE = "mesh_inspection.json"

PALACE_LABEL = os.environ.get("PALACE_LABEL", "awslabs/palace PR #1123 head 1736ad557ec9")


def run_root() -> Path:
    """The folder that holds the case folders, from ``GROUNDED_SQUARE_PAD_QUBIT_RUN_ROOT``."""
    value = os.environ.get("GROUNDED_SQUARE_PAD_QUBIT_RUN_ROOT")
    if not value:
        raise SystemExit("set GROUNDED_SQUARE_PAD_QUBIT_RUN_ROOT to the folder that should hold the run folders")
    return Path(value)


def palace_executable() -> str:
    """The Palace wrapper's path, from ``PALACE_EXECUTABLE``."""
    value = os.environ.get("PALACE_EXECUTABLE")
    if not value:
        raise SystemExit("set PALACE_EXECUTABLE to the Palace PR #1123 wrapper (bin/palace)")
    return value


def palace_setup_command() -> str:
    """The environment setup command of the Palace build (may be empty)."""
    return os.environ.get("PALACE_SETUP_COMMAND", "")


def executable_identity() -> dict:
    """The wrapper and the ``palace-*.bin`` it starts: resolved path, SHA-256, ``--version``."""
    wrapper = Path(palace_executable()).resolve()
    binary = next(wrapper.parent.glob("palace-*.bin")).resolve()
    setup = palace_setup_command()
    prefix = f"{setup} && " if setup else ""
    version = subprocess.run(
        ["bash", "-c", f'{prefix}"$0" --version', str(binary)],
        capture_output=True,
        text=True,
        check=True,
    )
    return {
        "label": PALACE_LABEL,
        "setup_command": setup,
        "wrapper_path": str(wrapper),
        "wrapper_sha256": sha256(wrapper),
        "binary_path": str(binary),
        "binary_sha256": sha256(binary),
        "version_output": version.stdout.strip(),
    }


def plain_summary(summary) -> dict:
    """The SCGSim mesh summary as JSON values."""
    if hasattr(summary, "to_payload"):
        return summary.to_payload()
    return json.loads(json.dumps(summary, default=str))


def sha256(path: Path) -> str:
    """The SHA-256 of one file, read in blocks (the mesh is large)."""
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 24), b""):
            digest.update(block)
    return digest.hexdigest()


def write_json(path: Path, value) -> None:
    """One JSON file, indented, ending in a newline."""
    path.write_text(json.dumps(value, indent=2, default=str) + "\n")
