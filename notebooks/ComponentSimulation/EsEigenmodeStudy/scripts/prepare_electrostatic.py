"""Prepare one study attempt's Electrostatic run: mesh, config and handoff; Palace does not start.

Each attempt of a case gets its own folder, ``<ES_EIGENMODE_STUDY_RUN_ROOT>/<case>/<attempt>``,
named by ``--attempt``; an attempt folder that exists is refused, so a new try never overwrites an
earlier one. It gets the SCGSim run folder ``electrostatic/`` (and its archive beside it), the
benchmark's mesh inspection and ``electrostatic_record.json``: the case and attempt, the handoff
id, the SHA-256 of the initial mesh the Eigenmode run must reuse, the settings, the versions and
the Palace build. The run is for the workstation: 30 MPI x 1 OpenMP through the Palace PR #1123
wrapper, started by the Grounded Square Pad Qubit benchmark's ``launch.sh --bind``, whose command
this script prints.

    export ES_EIGENMODE_STUDY_RUN_ROOT=<folder for the cases>
    export PALACE_EXECUTABLE=<path of the PR #1123 bin/palace>
    export PALACE_SETUP_COMMAND="source <that build's activate.sh>"   # optional
    python prepare_electrostatic.py --coupon floating_square_pad_qubit_coupon --attempt <id>
"""

from __future__ import annotations

import argparse
import time
from datetime import UTC, datetime
from pathlib import Path

from study_setup import (
    BENCHMARK_SCRIPTS,
    COUPONS,
    ES_DECLARED_INDUCTANCE_H,
    ES_RECORD,
    ES_RESOURCES,
    ES_RUN,
    NAME,
    build_plan,
    electrostatic_sim,
    run_root,
    shared_settings,
    versions,
)

# isort: split
# The benchmark's helpers, importable once study_setup has put its scripts folder on the path.
from common import executable_identity, palace_executable, palace_setup_command, write_json
from mesh_inspection import inspect_mesh

MESH_INSPECTION = "electrostatic_mesh_inspection.json"


def main() -> None:
    """Build, mesh, configure and hand off one attempt's Electrostatic run, then record it."""
    arguments = parse_arguments()
    coupon = COUPONS[arguments.coupon]
    case = arguments.case or coupon.case_prefix
    attempt_root = new_attempt_folder(case, arguments.attempt)
    stages: dict[str, float] = {}
    started = time.perf_counter()
    sim = electrostatic_sim(
        coupon, build_plan(coupon, ES_DECLARED_INDUCTANCE_H), attempt_root / ES_RUN
    )
    stages["plan_s"] = time.perf_counter() - started
    mark = time.perf_counter()
    sim.mesh()
    stages["mesh_s"] = time.perf_counter() - mark
    sim.write_config()
    handoff = sim.prepare_handoff(
        profile="direct-local",
        executable=palace_executable(),
        resources=ES_RESOURCES,
        setup_commands=(palace_setup_command(),) if palace_setup_command() else (),
    )
    inspection = inspect_mesh(Path(handoff.run_dir), handoff.handoff_id)
    write_json(attempt_root / MESH_INSPECTION, inspection)
    identity = {"case": case, "attempt": arguments.attempt}
    write_json(attempt_root / ES_RECORD, identity | record(coupon, handoff, inspection, stages))
    print_next_step(attempt_root, handoff, inspection)


def parse_arguments() -> argparse.Namespace:
    """The coupon, the attempt ID, and optionally the case folder's name."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--coupon", choices=tuple(COUPONS), required=True)
    parser.add_argument(
        "--attempt", type=folder_name, required=True, help="this attempt's ID, new for the case"
    )
    parser.add_argument(
        "--case", type=folder_name, help="case folder name (default: the coupon's case prefix)"
    )
    return parser.parse_args()


def folder_name(value: str) -> str:
    """A case or attempt name as ``NAME`` allows it; otherwise the command line says what is."""
    if not NAME.fullmatch(value):
        raise argparse.ArgumentTypeError(
            f"{value!r}: use 1 to 64 of A-Z a-z 0-9 . _ -, starting with a letter or digit"
        )
    return value


def new_attempt_folder(case: str, attempt: str) -> Path:
    """Create ``<run root>/<case>/<attempt>``; an attempt that exists is refused, never reused."""
    attempt_root = run_root() / case / attempt
    if attempt_root.exists():
        raise FileExistsError(f"{attempt_root} exists; choose a new --attempt")
    attempt_root.mkdir(parents=True)
    return attempt_root


def record(coupon, handoff, inspection: dict, stages: dict) -> dict:
    """What was prepared: the handoff, its initial mesh, the settings, versions and the build."""
    return {
        "step": "electrostatic",
        "prepared_utc": datetime.now(UTC).isoformat(),
        "run_folder": ES_RUN,
        "handoff_id": handoff.handoff_id,
        "mesh_sha256": inspection["mesh_sha256"],
        "mesh_is_the_handoff_seal": inspection["verdict"]["mesh_is_the_handoff_seal"],
        "declared_inductance_h": ES_DECLARED_INDUCTANCE_H,
        "declared_inductance_note": "Electrostatic leaves the junction open; SCGSim reads no "
        "value of it, so mesh, config and Cp are the same for any L",
        "settings": shared_settings(coupon),
        "resources": ES_RESOURCES,
        "stage_wall_s": stages,
        "versions": versions(),
        "executable": executable_identity(),
    }


def print_next_step(attempt_root: Path, handoff, inspection: dict) -> None:
    """The run folder, the mesh verdict and the launch command."""
    launch = BENCHMARK_SCRIPTS / "launch.sh"
    print(
        {
            "attempt_root": str(attempt_root),
            "handoff_id": handoff.handoff_id,
            "mesh_sha256": inspection["mesh_sha256"],
            "mesh_verdict": inspection["verdict"],
        }
    )
    print(f"launch (Linux): nohup {launch} {handoff.run_dir} --bind > /dev/null 2>&1 &")


if __name__ == "__main__":
    main()
