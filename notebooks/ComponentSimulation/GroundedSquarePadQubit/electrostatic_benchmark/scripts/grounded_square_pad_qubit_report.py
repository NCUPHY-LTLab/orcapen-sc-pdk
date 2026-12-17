"""Grounded Square Pad Qubit ES runs 04/05/06 against the Eigenmode reference: time to C, to bands, 5 minutes.

Reads one Grounded Square Pad Qubit ES run (``grounded_square_pad_qubit_es.py``) through SCGSim's trust report and Palace's
per-pass reports (``palace_log``), and the Eigenmode reference's per-pass values: the experiment's
own table (band participations, ND unknowns, frequency, error indicator) and its Palace logs
(elements, cumulative time, peak memory), written once by ``--write-reference`` to
``simplepad_eigenmode_reference_per_pass.csv`` (already in ``data/``).

The pad is the one terminal and the Eigenmode qubit mode is the pad against ground, so the
unit excitation is the mode's voltage vector. Band 0 is 0 to 0.5 µm from a gap edge (the banded
faces' whole-surface value minus their 0.5 µm rows), band 1 is 0.5 to 1.0 µm (the 0.5 µm rows
minus the 1.0 µm rows), band 2 is at least 1.0 µm (the 1.0 µm rows), each summed over the pad and
the ground faces, as the reference's table does for bands 1 and 2. Changes are
100 |q_k - q_(k-1)| / |q_k|. Nothing is judged: "first pass at or below 1 %", "within 5 minutes"
and "within 10 minutes" are measurements, not acceptance thresholds. Run 06 is compared with the
Route B reference.

    python grounded_square_pad_qubit_report.py --case-root <run 04, 05 or 06 case folder> --route B --label run04
    python grounded_square_pad_qubit_report.py --write-reference --reference-table <csv> --reference-runs <folder>

The summary is written to ``<GROUNDED_SQUARE_PAD_QUBIT_DATA_DIR>/<label>_simplepad_summary.json``.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

import palace_log
from common import DATA_DIR, PREPARE_RECORD_FILE
from run_identity import RunMismatchError, require_label_names_run, require_route
from scgsim.palace import inspect_run_trustworthiness

RESULTS = DATA_DIR
REFERENCE_FILE = RESULTS / "simplepad_eigenmode_reference_per_pass.csv"
# Only --write-reference reads these two (the reference experiment's own table and its Palace run
# folders, ``<SimplePadSurfaceBands>/<folder>/logs/palace-manual.log``); data/ already holds its
# output.
REFERENCE_FOLDERS = {
    "B": "simple_pad_palace_bands_routeB_conformal_26697055dbb247eeab189c6c7606886d",
    "A": "simple_pad_palace_bands_routeA_conformal_870fda60dd09421e9229bba98c0cc993",
}
KINDS = ("MA", "MS", "SA")
BANDS = ("b0", "b1", "b2", "500nm")
FEMTO = 1e-15
FIVE_MINUTES_S = 300.0
TEN_MINUTES_S = 600.0


def main() -> None:
    """Write the reference table, or summarise one ES run against it."""
    arguments = parse_arguments()
    if arguments.write_reference:
        if arguments.reference_table is None or arguments.reference_runs is None:
            raise SystemExit("--write-reference needs --reference-table and --reference-runs")
        write_reference(arguments.reference_table, arguments.reference_runs)
        return
    if arguments.case_root is None or arguments.route is None or arguments.label is None:
        raise SystemExit("--case-root, --route and --label are required without --write-reference")
    prepared = json.loads((arguments.case_root / PREPARE_RECORD_FILE).read_text())
    require_label_names_run(arguments.label, prepared["run_id"])
    require_route(arguments.route, prepared["settings"]["route"], prepared["run_id"])
    summary = summarise(arguments.case_root, arguments.route)
    path = RESULTS / f"{arguments.label}_simplepad_summary.json"
    path.write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


def parse_arguments() -> argparse.Namespace:
    """Either --write-reference, or a case root, its route and the output label."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--write-reference", action="store_true")
    parser.add_argument("--reference-table", type=Path, help="simplepad_band_convergence_amr.csv")
    parser.add_argument("--reference-runs", type=Path, help="the SimplePadSurfaceBands artifacts")
    parser.add_argument("--case-root", type=Path)
    parser.add_argument("--route", choices=("A", "B"))
    parser.add_argument("--label", help="run04, run05 or run06: names the output file")
    return parser.parse_args()


# ---- The Eigenmode reference --------------------------------------------------------------------


def write_reference(reference_table: Path, reference_runs: Path) -> None:
    """The reference's per-pass table plus elements, cumulative time and peak from its logs."""
    rows = []
    with reference_table.open() as handle:
        table = [row for row in csv.DictReader(handle) if row["route"].endswith("C-AMR")]
    for route, folder in REFERENCE_FOLDERS.items():
        log = reference_runs / folder / "logs" / "palace-manual.log"
        phases = palace_log.pass_phases(log)
        elements = pass_elements(log.read_text(errors="replace"))
        route_rows = [r for r in table if r["route"] == f"Route {route} C-AMR"]
        # A table pass the log never reached means the table and the run folder are two runs.
        last = max(int(r["pass"]) for r in route_rows)
        if last > len(phases) or last > len(elements):
            raise RunMismatchError(
                f"Route {route}: {reference_table.name} has {last} passes, but {folder}'s log "
                f"has {len(phases)} time reports and {len(elements)} element counts"
            )
        for row in route_rows:
            number = int(row["pass"])
            phase = phases[number - 1]
            rows.append(
                {
                    "route": route,
                    "pass": number,
                    "elements": elements[number - 1],
                    "nd_unknowns": row["dof"],
                    "palace_cumulative_s": phase["cumulative_seconds"],
                    "peak_gib": phase["peak_gib"],
                    "freq_ghz": row["freq_ghz"],
                    "error_indicator": row["err_norm"],
                    **{key: row[key] for key in row if key[:3] in ("b1_", "b2_")},
                }
            )
    RESULTS.mkdir(parents=True, exist_ok=True)
    with REFERENCE_FILE.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"{len(rows)} rows -> {REFERENCE_FILE}")


def pass_elements(log: str) -> list[int]:
    """Elements of each pass: the first refinement's initial count, then each refinement's final."""
    found = re.findall(r"refinement added \d+ elements \(initial = (\d+), final = (\d+)\)", log)
    if not found:
        return []
    return [int(found[0][0]), *(int(final) for _, final in found)]


# ---- One ES run ---------------------------------------------------------------------------------


def summarise(case_root: Path, route: str) -> dict[str, Any]:
    """Per pass, the run's numbers; the C and band milestones; the 5-minute pass; the reference."""
    prepared = json.loads((case_root / PREPARE_RECORD_FILE).read_text())
    run_dir = Path(prepared["run_dir"])
    phases = palace_log.pass_phases(run_dir / "logs" / "palace-manual.log")
    passes = [
        pass_values(snapshot, phases[snapshot.pass_number - 1])
        for snapshot in inspect_run_trustworthiness(run_dir).passes
        if snapshot.pass_number <= len(phases)
    ]
    prepare_s = prepared["prepare_wall_s"]
    for record in passes:
        record["cumulative_with_prepare_s"] = prepare_s + record["palace_cumulative_s"]
    add_changes(passes)
    return {
        "run": case_root.name,
        "route": route,
        "stage_wall_s": prepared["stage_wall_s"],
        "script_wall_s": script_wall(case_root / "launch" / "launcher.log"),
        "first_pass_split_s": first_pass_split(prepared["stage_wall_s"], phases[0]),
        "passes": passes,
        "milestones": milestones(passes),
        "five_minutes": five_minutes(passes),
        "band_credibility": band_credibility(passes, reference_rows(route)),
        "reference": reference_rows(route),
    }


def pass_values(snapshot: Any, phase: dict[str, Any]) -> dict[str, Any]:
    """One pass: size, time, memory, error indicator, C and the bands of each type."""
    bands = {}
    whole = {series.series_index: series.records for series in snapshot.surface_epr or ()}
    for series in snapshot.surface_margin_epr or ():
        for kind in KINDS:
            rows = [r for r in series.records if r.interface_type == kind]
            m05 = sum(r.participation for r in rows if r.margin_um == 0.5)
            m10 = sum(r.participation for r in rows if r.margin_um == 1.0)
            # Band 0: the banded faces' whole-surface value less their 0.5 µm rows.
            banded = {r.baseline_index for r in rows if r.margin_um == 0.5}
            faces = sum(
                r.participation for r in whole.get(series.series_index, ()) if r.index in banded
            )
            bands[kind] = {"b0": faces - m05, "b1": m05 - m10, "b2": m10, "500nm": m05}
    return {
        "pass": snapshot.pass_number,
        "unknowns": snapshot.degrees_of_freedom,
        "elements": snapshot.mesh_elements,
        "palace_pass_s": phase["pass_seconds"],
        "palace_cumulative_s": phase["cumulative_seconds"],
        "peak_gib": phase["peak_gib"],
        "phase_seconds": phase["seconds"],
        "error_indicator": snapshot.error_norm,
        "c_ff": snapshot.capacitance_matrix_f[0][0] / FEMTO,
        "bands": bands,
    }


def add_changes(passes: list[dict[str, Any]]) -> None:
    """Each pass's percent change of C and of every band from the pass before."""
    for before, after in zip(passes, passes[1:], strict=False):
        after["change_percent"] = {"C": percent(before["c_ff"], after["c_ff"])} | {
            f"{kind}_{band}": percent(before["bands"][kind][band], after["bands"][kind][band])
            for kind in KINDS
            for band in BANDS
        }


def percent(before: float, after: float) -> float:
    """100 |after - before| / |after|."""
    return 100 * abs(after - before) / abs(after)


def milestones(passes: list[dict[str, Any]]) -> dict[str, Any]:
    """The first pass (and its cumulative time) at which each quantity changes by ≤1 % or ≤0.1 %."""
    found: dict[str, Any] = {}
    for label, keys, limit in (
        ("C <= 1 %", ("C",), 1.0),
        ("C <= 0.1 %", ("C",), 0.1),
        ("MA, MS, SA 500 nm <= 1 %", tuple(f"{k}_500nm" for k in KINDS), 1.0),
    ):
        hit = next(
            (p for p in passes[1:] if all(p["change_percent"][key] <= limit for key in keys)), None
        )
        found[label] = (
            None
            if hit is None
            else {
                "pass": hit["pass"],
                "palace_cumulative_s": hit["palace_cumulative_s"],
                "cumulative_with_prepare_s": hit["cumulative_with_prepare_s"],
            }
        )
    return found


def five_minutes(passes: list[dict[str, Any]]) -> dict[str, Any]:
    """The last pass finished within 5 minutes, and its difference from the final pass, in %."""
    final = passes[-1]
    result = {}
    for clock in ("palace_cumulative_s", "cumulative_with_prepare_s"):
        within = [p for p in passes if p[clock] <= FIVE_MINUTES_S]
        if not within:
            result[clock] = None
            continue
        last = within[-1]
        result[clock] = {
            "pass": last["pass"],
            "seconds": last[clock],
            "difference_from_final_percent": {"C": percent(last["c_ff"], final["c_ff"])}
            | {
                f"{kind}_{band}": percent(last["bands"][kind][band], final["bands"][kind][band])
                for kind in KINDS
                for band in BANDS
            },
        }
    return result


def band_credibility(
    passes: list[dict[str, Any]], reference: list[dict[str, str]]
) -> dict[str, Any] | None:
    """The first pass whose band changes are as small as the reference's last step, and its time.

    The Eigenmode reference took about 1.3 h on Route B; an ES run within 10 minutes would be a
    large step. The levels are the reference's own band 2 and band 1 + band 2
    changes, per type, between its last two passes; an ES pass reaches them when all six of its
    changes are at or below them. The 10 minutes is a framing, measured, not judged.
    """
    if len(reference) < 2:
        return None
    before, final = reference[-2], reference[-1]
    levels = {}
    for kind in KINDS:
        old_b1, old_b2 = float(before[f"b1_{kind}"]), float(before[f"b2_{kind}"])
        new_b1, new_b2 = float(final[f"b1_{kind}"]), float(final[f"b2_{kind}"])
        levels[f"{kind}_b2"] = percent(old_b2, new_b2)
        levels[f"{kind}_500nm"] = percent(old_b1 + old_b2, new_b1 + new_b2)
    hit = next(
        (p for p in passes[1:] if all(p["change_percent"][key] <= levels[key] for key in levels)),
        None,
    )
    reference_s = float(final["palace_cumulative_s"])
    return {
        "reference_final_pass": int(final["pass"]),
        "reference_palace_cumulative_s": reference_s,
        "levels_percent": levels,
        "first_pass": None
        if hit is None
        else {
            "pass": hit["pass"],
            "palace_cumulative_s": hit["palace_cumulative_s"],
            "cumulative_with_prepare_s": hit["cumulative_with_prepare_s"],
            "within_10_minutes_palace": hit["palace_cumulative_s"] <= TEN_MINUTES_S,
            "within_10_minutes_with_prepare": hit["cumulative_with_prepare_s"] <= TEN_MINUTES_S,
            "fraction_of_reference_time": hit["palace_cumulative_s"] / reference_s,
        },
    }


def first_pass_split(stages: dict[str, float], phase: dict[str, Any]) -> dict[str, float]:
    """Where pass 1's time goes: meshing, setup (ours and Palace's), solve, estimator, tables."""
    seconds = phase["seconds"]
    return {
        "meshing": stages["mesh_s"],
        "setup_prepare": stages["component_s"]
        + stages["plan_prepare_s"]
        + stages["config_s"]
        + stages["handoff_s"],
        "setup_palace": seconds["setup_other"],
        "solve": seconds["linear_solve"],
        "estimator": seconds["error_estimator"],
        "post_processing": seconds["post_processing"] + seconds["paraview_fields"],
    }


def script_wall(launcher_log: Path) -> float | None:
    """Seconds from ``launch.sh`` starting the run script to its exit, from the launcher log."""
    if not launcher_log.exists():
        return None
    stamps = {}
    for line in launcher_log.read_text().splitlines():
        if "starting" in line and "run_palace.sh" in line:
            stamps["start"] = datetime.fromisoformat(line.split()[0])
        if "run_palace.sh exited" in line:
            stamps["end"] = datetime.fromisoformat(line.split()[0])
    if len(stamps) < 2:
        return None
    return (stamps["end"] - stamps["start"]).total_seconds()


def reference_rows(route: str) -> list[dict[str, str]]:
    """The reference's per-pass rows of this route, from ``REFERENCE_FILE``."""
    if not REFERENCE_FILE.exists():
        return []
    with REFERENCE_FILE.open() as handle:
        return [row for row in csv.DictReader(handle) if row["route"] == route]


if __name__ == "__main__":
    main()
