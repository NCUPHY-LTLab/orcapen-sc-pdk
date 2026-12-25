"""Compare an attempt's finished Electrostatic and Eigenmode runs, pass by pass, into tables.

Each Electrostatic (ES) pass gives its mode SPR (surface participation ratio of the qubit mode)
by the benchmark's chain: SCGSim's Maxwell C → an SCNSim circuit with the case's L across the
junction → the mode's terminal voltages v → SCGSim's ``energies(v)``. Each Eigenmode pass gives
the mode's frequency and Palace's surface participations. Both are split into the same bands
(``circuit_mode_spr.band_split``). The quantities, ES against Eigenmode:

- ``c_sigma_ff``: ES C_Σ; for Eigenmode the C_Σ that its frequency implies with L.
- ``frequency_ghz``: the ES circuit's linear mode at L; Eigenmode's mode.
- ``inductance_nh``: L_ES, the L that puts the ES mode on the Eigenmode frequency; L itself.
- ``mode_spr``: MA, MS and SA, bands 0, 1, 2, 1+2 and the whole surface, absolute.
- ``q2d_w10``, ``q2d_w20``: band 2 + F·band 1 with OrcaPen's w = g = 10 µm and 20 µm F
  records; beside the ES value, SCGSim's own corrected total of the same record
  (``es_scgsim``; SCGSim corrects Electrostatic runs only).

``error`` is (ES − Eigenmode)/Eigenmode. Rows compare equal pass numbers (``comparison`` =
``pass``) and each run's last pass (``last``). Written to ``<attempt>/analysis`` unless ``--out``:
``comparison.csv``; ``values.csv``, every pass of each run on its own (a run may have more passes
than the other); ``passes.csv``, the size, error indicator, time and memory of every pass; and
``comparison.json``, the identities, L, stop reasons, versions, the approval and what each run
cost. ``plot_comparison.py`` draws the charts from these tables.

The Eigenmode run is read from ``<attempt>/returned/eigenmode``, what F1 returned, never from the
prepared ``eigenmode/``. Its cost is the F1 job's core-hours: the parent job's CPUTimeRAW / 3600
from ``returned/eigenmode_sacct_<job>.txt`` (``record_sacct.sh``), for the job the returned
receipt names. The Electrostatic run is local: Palace's total wall time and its processes ×
threads.

    python compare_runs.py --attempt-root <run root>/<case>/<attempt>
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from dataclasses import dataclass
from importlib.resources import as_file, files
from pathlib import Path
from typing import Any

from junction_inductance import c_sigma_f, inductance_for_frequency
from scgsim.semantics import read_surface_epr_correction
from study_runs import CompletedRun, StudyError, completed_run
from study_setup import (
    ANALYSIS,
    COUPONS,
    EIGENMODE_RECORD,
    EIGENMODE_RUN,
    ES_RECORD,
    ES_RUN,
    RETURNED,
    Coupon,
)

# isort: split
# The benchmark's circuit and band split; study_setup has put its folder on the path.
from circuit_mode_spr import SurfaceShare, band_split, electrostatic_shares, linear_mode

F_RECORDS = {
    "w10": "literature_central_w10um_g10um.json",
    "w20": "literature_central_w20um_g20um.json",
}
KINDS = ("MA", "MS", "SA")
EIGENMODE_MODE = 1  # the one mode the Eigenmode run solves for
COLUMNS = (
    "case", "attempt", "comparison", "es_pass", "eig_pass", "quantity", "interface", "band",
    "es", "eig", "error", "es_scgsim",
)  # fmt: skip
VALUE_COLUMNS = ("solver", "pass", "quantity", "interface", "band", "value")
PASS_COLUMNS = (
    "solver", "pass", "elements", "unknowns", "error_indicator", "elapsed_total_s",
    "peak_node_memory_mb",
)  # fmt: skip


@dataclass(frozen=True)
class PassValues:
    """One pass of one solver in the quantities the study compares."""

    pass_number: int
    c_sigma_f: float
    frequency_hz: float
    bands: dict[tuple[str, str], float]
    q2d: dict[tuple[str, str], float]  # (record, interface) → band 2 + F·band 1
    scgsim_q2d: dict[tuple[str, str], float] | None  # ES only: SCGSim's corrected total


def main() -> None:
    """Read both runs of the attempt, compare them pass by pass, and write the tables."""
    arguments = parse_arguments()
    attempt_root = arguments.attempt_root
    # The Eigenmode run comes back last, so it is the one most likely missing: read it first.
    eigenmode = completed_run(
        attempt_root,
        EIGENMODE_RECORD,
        f"{RETURNED}/{EIGENMODE_RUN}",
        "prepare_eigenmode.py, then its F1 run returned to returned/",
    )
    electrostatic = completed_run(
        attempt_root, ES_RECORD, ES_RUN, "prepare_electrostatic.py and its run"
    )
    require_one_case(electrostatic, eigenmode)
    compute = {
        "electrostatic": electrostatic_compute(electrostatic),
        "eigenmode": eigenmode_compute(attempt_root, eigenmode),
    }
    coupon = COUPONS[electrostatic.record["settings"]["coupon"]]
    inductance_h = eigenmode.record["inductance"]["inductance_h"]
    records = correction_records()
    es_passes = [
        electrostatic_pass(electrostatic, coupon, number, iteration, inductance_h, records)
        for number, iteration in electrostatic.passes()
    ]
    eig_passes = [
        eigenmode_pass(eigenmode, number, iteration, inductance_h, records)
        for number, iteration in eigenmode.passes()
    ]
    identity = {key: electrostatic.record[key] for key in ("case", "attempt")}
    rows = comparison_rows(identity, es_passes, eig_passes, inductance_h)
    out = arguments.out or attempt_root / ANALYSIS
    out.mkdir(parents=True, exist_ok=True)
    write_csv(out / "comparison.csv", COLUMNS, rows)
    write_csv(out / "values.csv", VALUE_COLUMNS, value_rows(es_passes, eig_passes))
    write_csv(out / "passes.csv", PASS_COLUMNS, pass_rows(electrostatic, eigenmode))
    summary = identity | case_summary(electrostatic, eigenmode, records) | {"compute": compute}
    (out / "comparison.json").write_text(json.dumps(summary, indent=2, default=str) + "\n")
    print(f"{len(rows)} comparison rows -> {out}")


def parse_arguments() -> argparse.Namespace:
    """The attempt folder, and where to write the tables."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--attempt-root", type=Path, required=True, help="<run root>/<case>/<attempt>"
    )
    parser.add_argument("--out", type=Path, help="output folder (default: <attempt>/analysis)")
    return parser.parse_args()


def require_one_case(electrostatic: CompletedRun, eigenmode: CompletedRun) -> None:
    """The Eigenmode run was prepared from this Electrostatic run, on its initial mesh."""
    named = eigenmode.record["electrostatic"]["handoff_id"]
    if named != electrostatic.record["handoff_id"]:
        raise StudyError(
            f"the Eigenmode run was prepared from Electrostatic handoff {named}, "
            f"not this case's {electrostatic.record['handoff_id']}"
        )
    if eigenmode.mesh_sha256() != electrostatic.mesh_sha256():
        raise StudyError(
            f"the runs' initial meshes differ: Electrostatic {electrostatic.mesh_sha256()}, "
            f"Eigenmode {eigenmode.mesh_sha256()}"
        )


def electrostatic_compute(electrostatic: CompletedRun) -> dict[str, Any]:
    """The local run's cost as Palace recorded it: total wall time, processes × threads."""
    cost = electrostatic.resolved.cost
    return {
        "wall_s": electrostatic.resolved.performance.durations["Total"],
        "processes": cost.mpi_size,
        "threads": cost.openmp_threads,
        "processes_x_threads": cost.mpi_size * cost.openmp_threads,
        "source": "palace.json: ElapsedTime Total, Problem MPISize and OpenMPThreads",
    }


def eigenmode_compute(attempt_root: Path, eigenmode: CompletedRun) -> dict[str, Any]:
    """The F1 job's accounting, from the sacct record of the job the returned receipt names."""
    job_id = eigenmode.resolved.returned_receipt.job_identity["job_id"]
    path = attempt_root / RETURNED / f"{EIGENMODE_RUN}_sacct_{job_id}.txt"
    if not path.is_file():
        raise StudyError(
            f"{path} is missing: run record_sacct.sh {job_id} on F1 once the job has ended, "
            f"and return its file to {path.parent}"
        )
    return parent_job_cost(path, job_id)


def parent_job_cost(path: Path, job_id: str) -> dict[str, Any]:
    """Core-hours of job ``job_id``: its parent row's CPUTimeRAW / 3600, counted once.

    ``record_sacct.sh`` writes ``sacct --parsable2``: a header, the parent job's row, then its
    steps (``.batch``, ``.extern`` and one numbered step per ``srun``: the node check when it is
    on, then Palace). CPUTimeRAW is elapsed seconds × allocated CPUs, and each step's time lies
    within the parent's, so only the parent row counts. Core-hours are usage, not SU billing: the
    site's rate turns them into SU, and it is not applied here.
    """
    with path.open(newline="") as handle:
        parents = [row for row in csv.DictReader(handle, delimiter="|") if row["JobID"] == job_id]
    if len(parents) != 1:
        raise StudyError(f"{path} has {len(parents)} rows for job {job_id}, not its parent row")
    (parent,) = parents
    cpu_time_s = int(parent["CPUTimeRAW"])
    return {
        "job_id": job_id,
        "job_name": parent["JobName"],
        "state": parent["State"],
        "elapsed_s": int(parent["ElapsedRaw"]),
        "nodes": int(parent["NNodes"]),
        "cpus": int(parent["NCPUS"]),
        "cpu_time_s": cpu_time_s,
        "core_hours": cpu_time_s / 3600,
        "core_hours_rule": "parent job CPUTimeRAW / 3600, counted once; not SU billing",
        "source": path.name,
    }


def correction_records() -> dict[str, Any]:
    """OrcaPen's Q2D edge-correction (F) records, by name."""
    folder = files("orcapen_sc_pdk") / "surface_epr_corrections"
    records = {}
    for name, file_name in F_RECORDS.items():
        with as_file(folder / file_name) as path:
            records[name] = read_surface_epr_correction(path)
    return records


def electrostatic_pass(
    run: CompletedRun,
    coupon: Coupon,
    number: int,
    iteration: int | None,
    inductance_h: float,
    records: dict[str, Any],
) -> PassValues:
    """One ES pass: C_Σ, the circuit mode at L, its mode SPR and the corrected totals."""
    es = run.resolved.electrostatic_result(palace_iteration=iteration)
    matrix = es.capacitance.matrix_f(order=coupon.terminals)
    mode = linear_mode(coupon.terminals, matrix, inductance_h, coupon.junction)
    bands = band_split(electrostatic_shares(es, es.energies(mode.voltages)), 1.0)
    scgsim = {}
    for name, record in records.items():
        corrected = run.resolved.electrostatic_result(
            palace_iteration=iteration, surface_correction=record
        )
        by_type = corrected.energies(mode.voltages).surface_correction.by_type
        scgsim |= {(name, kind): by_type[kind].after for kind in KINDS}
    return PassValues(
        pass_number=number,
        c_sigma_f=c_sigma_f(coupon.terminals, matrix, coupon.junction),
        frequency_hz=mode.frequency_hz,
        bands=bands,
        q2d=q2d_totals(bands, records),
        scgsim_q2d=scgsim,
    )


def eigenmode_pass(
    run: CompletedRun,
    number: int,
    iteration: int | None,
    inductance_h: float,
    records: dict[str, Any],
) -> PassValues:
    """One Eigenmode pass: the mode's frequency, the C_Σ it implies with L, its bands."""
    epr = run.resolved.epr_result(palace_iteration=iteration)
    (row,) = [row for row in epr.rows if row["mode"] == EIGENMODE_MODE]
    bands = band_split(eigenmode_shares(row["surface"]), 1.0)
    return PassValues(
        pass_number=number,
        c_sigma_f=1 / ((2 * math.pi * row["frequency_hz"]) ** 2 * inductance_h),
        frequency_hz=row["frequency_hz"],
        bands=bands,
        q2d=q2d_totals(bands, records),
        scgsim_q2d=None,
    )


def eigenmode_shares(surface: list[dict[str, Any]]) -> list[SurfaceShare]:
    """SCGSim's Eigenmode surface rows as ``band_split`` reads them.

    A whole-surface row is ``unmasked_baseline`` with margin 0.0; ``band_split`` marks a whole
    surface by margin None, as the Electrostatic regions do.
    """
    return [
        SurfaceShare(
            interface=item["interface_kind"],
            index=item["index"],
            baseline_index=item["baseline_index"],
            margin_um=None if item["evaluation_kind"] == "unmasked_baseline" else item["margin_um"],
            participation=item["participation"],
        )
        for item in surface
    ]


def q2d_totals(
    bands: dict[tuple[str, str], float], records: dict[str, Any]
) -> dict[tuple[str, str], float]:
    """band 2 + F·band 1 per record and interface, F the record's factor of that interface."""
    return {
        (name, kind): bands[(kind, "band2")] + record.factor(kind).factor * bands[(kind, "band1")]
        for name, record in records.items()
        for kind in KINDS
    }


def comparison_rows(
    identity: dict[str, str],
    es_passes: list[PassValues],
    eig_passes: list[PassValues],
    inductance_h: float,
) -> list[dict[str, Any]]:
    """Rows at every pass number both runs have, then at each run's last pass."""
    eig_by_number = {values.pass_number: values for values in eig_passes}
    pairs = [
        ("pass", es, eig_by_number[es.pass_number])
        for es in es_passes
        if es.pass_number in eig_by_number
    ]
    pairs.append(("last", es_passes[-1], eig_passes[-1]))
    rows = []
    for comparison, es, eig in pairs:
        head = identity | {
            "comparison": comparison,
            "es_pass": es.pass_number,
            "eig_pass": eig.pass_number,
        }
        rows += [head | row for row in pair_rows(es, eig, inductance_h)]
    return rows


def pair_rows(es: PassValues, eig: PassValues, inductance_h: float) -> list[dict[str, Any]]:
    """The compared quantities of one ES pass and one Eigenmode pass."""
    l_es = inductance_for_frequency(es.c_sigma_f, eig.frequency_hz)
    rows = [
        quantity("c_sigma_ff", "", "", es.c_sigma_f * 1e15, eig.c_sigma_f * 1e15),
        quantity("frequency_ghz", "", "", es.frequency_hz / 1e9, eig.frequency_hz / 1e9),
        quantity("inductance_nh", "", "", l_es * 1e9, inductance_h * 1e9),
    ]
    rows += [
        quantity("mode_spr", kind, band, value, eig.bands[(kind, band)])
        for (kind, band), value in es.bands.items()
    ]
    rows += [
        quantity(f"q2d_{name}", kind, "band2+F*band1", value, eig.q2d[(name, kind)])
        | {"es_scgsim": es.scgsim_q2d[(name, kind)]}
        for (name, kind), value in es.q2d.items()
    ]
    return rows


def quantity(name: str, kind: str, band: str, es: float, eig: float) -> dict[str, Any]:
    """One compared value, with its relative error (ES − Eigenmode)/Eigenmode."""
    return {
        "quantity": name,
        "interface": kind,
        "band": band,
        "es": es,
        "eig": eig,
        "error": (es - eig) / eig if eig else None,
        "es_scgsim": None,
    }


def value_rows(es_passes: list[PassValues], eig_passes: list[PassValues]) -> list[dict]:
    """Every pass of each run: C_Σ, frequency, mode SPR by band and the corrected totals."""
    rows = []
    for solver, passes in (("electrostatic", es_passes), ("eigenmode", eig_passes)):
        for values in passes:
            head = {"solver": solver, "pass": values.pass_number}
            items = [
                ("c_sigma_ff", "", "", values.c_sigma_f * 1e15),
                ("frequency_ghz", "", "", values.frequency_hz / 1e9),
                *(("mode_spr", kind, band, value) for (kind, band), value in values.bands.items()),
                *(
                    (f"q2d_{name}", kind, "band2+F*band1", value)
                    for (name, kind), value in values.q2d.items()
                ),
                *(
                    (f"scgsim_q2d_{name}", kind, "corrected_total", value)
                    for (name, kind), value in (values.scgsim_q2d or {}).items()
                ),
            ]
            rows += [
                head | {"quantity": name, "interface": kind, "band": band, "value": value}
                for name, kind, band, value in items
            ]
    return rows


def pass_rows(electrostatic: CompletedRun, eigenmode: CompletedRun) -> list[dict[str, Any]]:
    """Each pass of both runs: size, Palace's error indicator, cumulative time, peak memory."""
    return [
        {
            "solver": solver,
            "pass": snapshot.pass_number,
            "elements": snapshot.mesh_elements,
            "unknowns": snapshot.degrees_of_freedom,
            "error_indicator": snapshot.error_norm,
            "elapsed_total_s": snapshot.elapsed_total_s,
            "peak_node_memory_mb": snapshot.peak_node_memory_mb,
        }
        for solver, run in (("electrostatic", electrostatic), ("eigenmode", eigenmode))
        for snapshot in run.report.passes
    ]


def case_summary(
    electrostatic: CompletedRun, eigenmode: CompletedRun, records: dict
) -> dict[str, Any]:
    """Which runs were compared, on which mesh, with which L, how each stopped, and versions."""
    return {
        "coupon": electrostatic.record["settings"]["coupon"],
        "mesh_sha256": electrostatic.mesh_sha256(),
        "electrostatic": {
            "handoff_id": electrostatic.record["handoff_id"],
            "stop": electrostatic.stop(),
            "versions": electrostatic.record["versions"],
            "executable": electrostatic.record["executable"],
        },
        "eigenmode": {
            "handoff_id": eigenmode.record["handoff_id"],
            "stop": eigenmode.stop(),
            "versions": eigenmode.record["versions"],
            "palace_executable": eigenmode.record["palace_executable"],
            "approval": eigenmode.record["approval"],
        },
        "inductance": eigenmode.record["inductance"],
        "inductance_from_electrostatic_pass": eigenmode.record["electrostatic"]["pass"],
        "f_records": {name: record.sha256 for name, record in records.items()},
    }


def write_csv(path: Path, columns: tuple[str, ...], rows: list[dict[str, Any]]) -> None:
    """One table with a header."""
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    try:
        main()
    except StudyError as error:
        raise SystemExit(f"stopped: {error}") from None
