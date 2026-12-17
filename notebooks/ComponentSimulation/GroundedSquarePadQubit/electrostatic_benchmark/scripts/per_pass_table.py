"""One long, machine-readable per-pass table of a run, for the AMR comparison report.

One row per pass, excited terminal, interface type (MA, MS, SA) and band, with the pass's cost
repeated on each row, so a report writer can pivot it any way. Values come from SCGSim's trust
report of the run folder (unknowns, elements, Palace's error indicator, the Maxwell C, and every
Surface-EPR row per excitation) and from Palace's own per-pass time and memory reports
(``palace_log``). It reads a running, stopped or completed run alike; a value a run lacks is left
empty.

Bands of one terminal's excitation and one type, from the whole-surface rows that have margin rows
and their 0.5 and 1.0 µm margin rows: ``0-0.5um`` (whole - 0.5 µm), ``0.5-1.0um`` (0.5 µm - 1.0 µm),
``>=1.0um`` (the 1.0 µm rows), ``500nm_total`` (the 0.5 µm rows, band 1 + band 2), and
``whole_surface`` (every whole-surface row of the type, side walls and unbanded faces included).
The capacitance couplings are rows of their own: interface ``C``, band ``a|b`` and the Maxwell
off-diagonal C_ab in fF (negative) as the value; each terminal's C_aa is the ``c_diag_ff`` column.

    python per_pass_table.py --case-root <case root> --label <run label>

writes ``<label>_per_pass.csv`` into ``GROUNDED_SQUARE_PAD_QUBIT_DATA_DIR``.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from pathlib import Path
from typing import Any

import palace_log
from common import DATA_DIR, PREPARE_RECORD_FILE
from run_identity import require_label_names_run
from scgsim.palace import inspect_run_trustworthiness

RESULTS_FOLDER = DATA_DIR
INTERFACE_KINDS = ("MA", "MS", "SA")
FEMTO = 1e-15
COLUMNS = (
    "run", "amr", "theta", "mpi", "omp", "pass", "unknowns", "elements",
    "pass_wall_s", *(f"wall_s_{g}" for g in palace_log.GROUPS),
    "peak_gib", *(f"mem_gib_{g}" for g in palace_log.GROUPS),
    "error_indicator", "terminal", "interface", "band", "participation", "c_diag_ff",
)  # fmt: skip


def main() -> None:
    """Write ``results/<label>_per_pass.csv`` for one case root."""
    arguments = parse_arguments()
    rows = run_rows(arguments.case_root, arguments.label)
    RESULTS_FOLDER.mkdir(parents=True, exist_ok=True)
    path = RESULTS_FOLDER / f"{arguments.label}_per_pass.csv"
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    print(f"{len(rows)} rows -> {path}")


def parse_arguments() -> argparse.Namespace:
    """The case root and the label the table is named and tagged by."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--case-root", type=Path, required=True)
    parser.add_argument("--label", required=True)
    return parser.parse_args()


def run_rows(case_root: Path, label: str) -> list[dict[str, Any]]:
    """Every row of one run."""
    prepared = json.loads((case_root / PREPARE_RECORD_FILE).read_text())
    # The label names the output file the report reads as that run's: it must name this case.
    require_label_names_run(label, prepared["run_id"])
    run_dir = Path(prepared["run_dir"])
    log = run_dir / "logs" / "palace-manual.log"
    phases = {record["pass"]: record for record in palace_log.pass_phases(log)}
    run = run_columns(label, prepared["settings"], log)
    names = terminal_names(run_dir)
    rows = []
    for snapshot in inspect_run_trustworthiness(run_dir).passes:
        base = {**run, **pass_columns(snapshot, phases.get(snapshot.pass_number))}
        diagonal = c_diagonal(snapshot, names)
        bands = band_values(snapshot, names)
        for terminal in names:
            for kind in INTERFACE_KINDS:
                for band, value in bands.get(terminal, {}).get(kind, {}).items():
                    rows.append(
                        {
                            **base,
                            "terminal": terminal,
                            "interface": kind,
                            "band": band,
                            "participation": value,
                            "c_diag_ff": diagonal.get(terminal),
                        }
                    )
        rows.extend({**base, **row} for row in c_off_diagonal_rows(snapshot, names))
    return rows


def terminal_names(run_dir: Path) -> tuple[str, ...]:
    """The run's terminals in Palace Index order, from the index map SCGSim wrote for it."""
    index_map = json.loads((run_dir / "metadata" / "palace_index_map.json").read_text())
    terminals = [e for e in index_map["entries"] if e["section"] == "Boundaries.Terminal"]
    return tuple(e["entry_name"] for e in sorted(terminals, key=lambda e: e["index"]))


def c_off_diagonal_rows(snapshot: Any, names: tuple[str, ...]) -> list[dict[str, Any]]:
    """Each pair's Maxwell C_ab in fF (negative), as interface "C" and band "a|b", a before b."""
    matrix = snapshot.capacitance_matrix_f
    if matrix is None:
        return []
    return [
        {
            "terminal": a,
            "interface": "C",
            "band": f"{a}|{b}",
            "participation": matrix[i][j] / FEMTO,
        }
        for i, a in enumerate(names)
        for j, b in enumerate(names)
        if j > i
    ]


def run_columns(label: str, settings: dict[str, Any], log: Path) -> dict[str, Any]:
    """The run's identity columns: AMR type, θ as Palace printed it, MPI ranks and threads."""
    marked = re.search(r"θ = ([0-9.]+)\)", log.read_text(errors="replace"))
    return {
        "run": label,
        "amr": "NC" if settings.get("amr_nonconformal") else "C",
        "theta": float(marked.group(1)) if marked else settings.get("amr_update_fraction"),
        "mpi": settings["resources"]["processes"],
        "omp": settings["resources"]["threads"],
    }


def pass_columns(snapshot: Any, phases: dict[str, Any] | None) -> dict[str, Any]:
    """One pass's size, Palace's error indicator, and its time and memory by phase."""
    columns: dict[str, Any] = {
        "pass": snapshot.pass_number,
        "unknowns": snapshot.degrees_of_freedom,
        "elements": snapshot.mesh_elements,
        "error_indicator": snapshot.error_norm,
    }
    if phases is not None:
        columns["pass_wall_s"] = phases["pass_seconds"]
        columns["peak_gib"] = phases["peak_gib"]
        for group in palace_log.GROUPS:
            columns[f"wall_s_{group}"] = phases["seconds"][group]
            columns[f"mem_gib_{group}"] = phases["gib"][group]
    return columns


def c_diagonal(snapshot: Any, names: tuple[str, ...]) -> dict[str, float]:
    """C_tt in fF per terminal; the snapshot's rows follow the terminal Index."""
    matrix = snapshot.capacitance_matrix_f
    if matrix is None:
        return {}
    return {name: matrix[i][i] / FEMTO for i, name in enumerate(names)}


def band_values(snapshot: Any, names: tuple[str, ...]) -> dict[str, dict[str, dict[str, float]]]:
    """Per terminal and type, the participation of each band (see the module docstring)."""
    whole = {series.series_index: series.records for series in snapshot.surface_epr or ()}
    values: dict[str, dict[str, dict[str, float]]] = {}
    for series in snapshot.surface_margin_epr or ():
        terminal = names[series.series_index - 1]
        by_index = {record.index: record for record in whole.get(series.series_index, ())}
        for kind in INTERFACE_KINDS:
            margin = [r for r in series.records if r.interface_type == kind]
            m05 = sum(r.participation for r in margin if r.margin_um == 0.5)
            m10 = sum(r.participation for r in margin if r.margin_um == 1.0)
            banded = {r.baseline_index for r in margin}
            banded_whole = sum(by_index[i].participation for i in banded if i in by_index)
            all_whole = sum(r.participation for r in by_index.values() if r.interface_type == kind)
            values.setdefault(terminal, {})[kind] = {
                "0-0.5um": banded_whole - m05,
                "0.5-1.0um": m05 - m10,
                ">=1.0um": m10,
                "500nm_total": m05,
                "whole_surface": all_whole,
            }
    return values


if __name__ == "__main__":
    main()
