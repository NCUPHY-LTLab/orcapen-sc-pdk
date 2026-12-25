"""Prepare an attempt's Eigenmode run for F1 from its finished Electrostatic run, on the same mesh.

1. Resolve the attempt's Electrostatic run; it must be complete, or this stops and says so.
2. From its last pass, C_Σ and the junction inductance L (``junction_inductance.py``).
3. Rebuild the plan with L on the junction sheet and mesh it for Eigenmode. SCGSim has no call
   that hands one simulation another's mesh, and the mesh does not depend on the problem or on
   L, so the rebuild must give the same file: its SHA-256 is compared with the one the
   Electrostatic handoff sealed, and a different mesh stops the step before any config is written.
4. Write the config and a Slurm handoff (SCGSim's ``run_palace.sbatch``): job name
   ``orcapen-<case>-<attempt>-eigenmode``, so Slurm's accounting names the attempt; nodes,
   tasks, CPUs per task, partition and account from the command line, with no default for the
   last two (the Human chooses each); Open MPI over ``ob1`` and TCP on ``ib0``;
   ``srun --mpi=pmix --cpu-bind=cores --cpus-per-task=<threads>`` (srun on F1's Slurm 22.05 does
   not inherit the job's CPUs per task, so without the flag every rank's threads would share one
   core). Before Palace starts, the job checks that Python 3.10 or newer is ``python3`` on
   ``PATH`` (SCGSim's receipt recorder and node check need it) and that
   ``metadata/palace_resource_record.json``, which the archive leaves out, has been put back.
   Then SCGSim's node check measures every rank's node and stops the job when a rank is not as
   allocated or is far slower than the others; each rank needs more than 1 GiB of memory for it.
5. Record ``eigenmode_record.json``: the case and attempt, L, the C_Σ and pass it came from, the
   Electrostatic handoff id, both handoffs' mesh SHA-256, the Slurm request, the approval it was
   submitted under (``--approval``: the approving comment's URL or a short note) and the versions.

    python prepare_eigenmode.py --attempt-root <run root>/<case>/<attempt> \
        --palace-executable <F1 palace-*.bin> --nodes <N> --ntasks <ranks> \
        --cpus-per-task <threads> --partition <partition> --account <account> \
        --approval <URL or note> [--time ...] [--mem ...] [--setup ...]
"""

from __future__ import annotations

import argparse
from datetime import UTC, datetime
from pathlib import Path

from junction_inductance import JunctionInductance, c_sigma_f, inductance_for_f01
from study_runs import CompletedRun, StudyError, completed_run
from study_setup import (
    COUPONS,
    EIGENMODE_RECORD,
    EIGENMODE_RUN,
    ES_RECORD,
    ES_RUN,
    NAME,
    build_plan,
    eigenmode_sim,
    shared_settings,
    versions,
)

# isort: split
# The benchmark's helpers, importable once study_setup has put its scripts folder on the path.
from common import sha256, write_json
from mesh_inspection import inspect_mesh

MESH_INSPECTION = "eigenmode_mesh_inspection.json"
RESOURCE_RECORD = "metadata/palace_resource_record.json"
LAUNCHER = ("srun", "--mpi=pmix", "--cpu-bind=cores")
OPEN_MPI = (
    "export OMPI_MCA_pml=ob1",
    "export OMPI_MCA_btl=self,sm,tcp",
    "export OMPI_MCA_btl_tcp_if_include=ib0",
)
JOB_CHECKS = (
    # env looks python3 up on PATH, as srun does for the node check; a shell function would hide an
    # older one from this check.
    "env python3 -c 'import sys; assert sys.version_info >= (3, 10), "
    '"SCGSim needs Python >= 3.10 as python3 on PATH, found " + sys.version\'',
    f"test -f {RESOURCE_RECORD} || {{ echo 'put palace_resource_record.json, uploaded beside "
    f"the archive, at {RESOURCE_RECORD}' >&2; false; }}",
)


def main() -> None:
    """Derive L from the finished Electrostatic run, remesh, check the mesh, hand off, record."""
    arguments = parse_arguments()
    attempt_root = arguments.attempt_root
    electrostatic = completed_run(
        attempt_root, ES_RECORD, ES_RUN, "prepare_electrostatic.py, then the Electrostatic run"
    )
    coupon = COUPONS[electrostatic.record["settings"]["coupon"]]
    identity = {key: electrostatic.record[key] for key in ("case", "attempt")}
    name = job_name(**identity)  # before any work: a name the job cannot carry stops here
    run_dir = attempt_root / EIGENMODE_RUN
    if run_dir.exists():
        raise FileExistsError(f"{run_dir} exists; this attempt's Eigenmode run is already prepared")
    last_pass, c_matrix_f = last_capacitance(electrostatic, coupon.terminals)
    inductance = inductance_for_f01(c_sigma_f(coupon.terminals, c_matrix_f, coupon.junction))
    sim = eigenmode_sim(coupon, build_plan(coupon, inductance.inductance_h), run_dir)
    require_same_mesh(sha256(sim.mesh()), electrostatic)
    sim.write_config()
    job = job_request(arguments, name)
    handoff = sim.prepare_handoff(**job)
    inspection = inspect_mesh(Path(handoff.run_dir), handoff.handoff_id)
    write_json(attempt_root / MESH_INSPECTION, inspection)
    require_same_mesh(inspection["mesh_sha256"], electrostatic)
    write_json(
        attempt_root / EIGENMODE_RECORD,
        identity
        | record(
            arguments.approval,
            job,
            electrostatic,
            last_pass,
            c_matrix_f,
            inductance,
            handoff,
            inspection,
        )
        | {"settings": shared_settings(coupon)},
    )
    print_next_step(handoff, inductance)


def parse_arguments() -> argparse.Namespace:
    """The attempt, the F1 request and its approval; partition and account have no default."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--attempt-root", type=Path, required=True, help="<run root>/<case>/<attempt>"
    )
    parser.add_argument(
        "--palace-executable", required=True, help="the F1 path of the PR #1123 palace-*.bin"
    )
    parser.add_argument("--nodes", type=int, required=True)
    parser.add_argument("--ntasks", type=int, required=True, help="MPI ranks in total")
    parser.add_argument("--cpus-per-task", type=int, required=True, help="OpenMP threads per rank")
    parser.add_argument("--partition", required=True)
    parser.add_argument("--account", required=True)
    parser.add_argument(
        "--approval",
        type=approval,
        required=True,
        help="what approved this job: the approving comment's URL, or a short note",
    )
    parser.add_argument("--time", help="Slurm time limit, for example 12:00:00")
    parser.add_argument(
        "--mem",
        help="memory per node; --mem or --mem-per-cpu for 2+ nodes, more than 1 GiB per rank",
    )
    parser.add_argument("--mem-per-cpu")
    parser.add_argument(
        "--setup", action="append", default=[], help="a job setup line, e.g. module load ..."
    )
    return parser.parse_args()


def approval(value: str) -> str:
    """The approval basis as given, on one line; empty or multi-line text is refused."""
    if not value.strip() or "\n" in value:
        raise argparse.ArgumentTypeError("give the approving comment's URL or a one-line note")
    return value.strip()


def last_capacitance(run: CompletedRun, terminals: tuple[str, ...]) -> tuple[int, list]:
    """The last pass's number and its Maxwell C (F) over ``terminals``, from the run's result."""
    last_pass = run.passes()[-1][0]
    matrix = run.resolved.electrostatic_result().capacitance.matrix_f(order=terminals)
    return last_pass, matrix.tolist()


def require_same_mesh(mesh_sha256: str, electrostatic: CompletedRun) -> None:
    """Stop unless the Eigenmode mesh is the one the Electrostatic handoff sealed."""
    sealed = electrostatic.mesh_sha256()
    if mesh_sha256 != sealed:
        raise StudyError(
            f"the Eigenmode mesh (SHA-256 {mesh_sha256}) is not the Electrostatic run's "
            f"({sealed}); "
            "prepare on the host, checkout and environment that prepared the Electrostatic run. "
            "The Eigenmode folder is left for inspection; remove it before trying again."
        )


def job_name(case: str, attempt: str) -> str:
    """``orcapen-<case>-<attempt>-eigenmode``: the attempt is found again from Slurm's records.

    ``record_sacct.sh`` needs the ``orcapen-`` prefix. SCGSim writes the name unquoted into
    ``#SBATCH --job-name=``, so a case or attempt outside ``NAME`` (a hand-edited record) stops.
    """
    for label, value in (("case", case), ("attempt", attempt)):
        if not NAME.fullmatch(value):
            raise StudyError(
                f"the Electrostatic record's {label} {value!r} is not a name the job can carry: "
                "use 1 to 64 of A-Z a-z 0-9 . _ -, starting with a letter or digit"
            )
    return f"orcapen-{case}-{attempt}-eigenmode"


def job_request(arguments: argparse.Namespace, name: str) -> dict:
    """What ``prepare_handoff`` is asked for; both Slurm profiles check the nodes by default."""
    return {
        "profile": "slurm-single-node" if arguments.nodes == 1 else "slurm-multi-node",
        "executable": arguments.palace_executable,
        "resources": slurm_resources(arguments, name),
        "setup_commands": (*arguments.setup, *OPEN_MPI, *JOB_CHECKS),
    }


def slurm_resources(arguments: argparse.Namespace, name: str) -> dict:
    """The ``#SBATCH`` request and launcher SCGSim writes into ``run_palace.sbatch``."""
    optional = {"time": arguments.time, "mem": arguments.mem, "mem_per_cpu": arguments.mem_per_cpu}
    return {
        "job_name": name,
        "nodes": arguments.nodes,
        "ntasks": arguments.ntasks,
        "cpus_per_task": arguments.cpus_per_task,
        "partition": arguments.partition,
        "account": arguments.account,
        **{key: value for key, value in optional.items() if value is not None},
        "launcher": (*LAUNCHER, f"--cpus-per-task={arguments.cpus_per_task}"),
        "command_style": "binary",
    }


def record(
    approval: str,
    job: dict,
    electrostatic: CompletedRun,
    last_pass: int,
    c_matrix_f: list,
    inductance: JunctionInductance,
    handoff,
    inspection: dict,
) -> dict:
    """L and where it came from, the shared mesh, the handoff and the job as it was requested."""
    return {
        "step": "eigenmode",
        "prepared_utc": datetime.now(UTC).isoformat(),
        "run_folder": EIGENMODE_RUN,
        "handoff_id": handoff.handoff_id,
        "mesh_sha256": inspection["mesh_sha256"],
        "mesh_is_the_handoff_seal": inspection["verdict"]["mesh_is_the_handoff_seal"],
        "electrostatic": {
            "handoff_id": electrostatic.record["handoff_id"],
            "mesh_sha256": electrostatic.mesh_sha256(),
            "pass": last_pass,
            "stop": electrostatic.stop(),
            "capacitance_matrix_f": c_matrix_f,
        },
        "same_initial_mesh": inspection["mesh_sha256"] == electrostatic.mesh_sha256(),
        "inductance_rule": "C_Σ from the last Electrostatic pass; f01 = √(8 E_J E_C) − E_C",
        "inductance": inductance.to_payload(),
        "approval": approval,
        "palace_executable": job["executable"],
        "setup_commands": list(job["setup_commands"]),
        "resources": job["resources"],
        "script": str(Path(handoff.script_path).relative_to(Path(handoff.run_dir).parent)),
        "archive": Path(handoff.archive_path).name,
        "versions": versions(),
    }


def print_next_step(handoff, inductance: JunctionInductance) -> None:
    """L, and what to upload to F1."""
    print(
        {
            "handoff_id": handoff.handoff_id,
            "inductance_nh": inductance.inductance_h * 1e9,
            "c_sigma_ff": inductance.c_sigma_f * 1e15,
            "linear_frequency_ghz": inductance.linear_frequency_hz / 1e9,
        }
    )
    print(f"upload: {handoff.archive_path} and {handoff.resource_record_path}")
    print(f"job script for approval: {handoff.script_path}")


if __name__ == "__main__":
    try:
        main()
    except StudyError as error:
        raise SystemExit(f"stopped: {error}") from None
