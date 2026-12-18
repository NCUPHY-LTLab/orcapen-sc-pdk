"""Corrected mode SPR rows for ``mode_spr.py``'s table, per OrcaPen F record.

Runs in an environment with an SCGSim that has the scgsim#330 edge correction (as
``corrected_reanalysis.py``); from this bundle it imports only the standard-library
``run_identity``, and it solves nothing. It refuses a table whose ``run`` label does not name the
case or whose passes and element counts differ from the case's. For every
pass in ``<label>_mode_spr.csv`` it re-resolves the run, takes the pass's mode voltage and
C_pad,pad / C_Σ from the table, and adds, per record and type:

- ``band2``: the interior (at least 1.0 µm from a gap edge) of the corrected units, unchanged;
- ``F_x_band1``: what replaces band 0, band 1 and the MA side walls, F times band 1;
- ``total``: SCGSim's corrected total of the type (``after`` summed over its units, a unit kept
  raw counting as it is).

The correction gives no corrected band 0 or band 1 of its own. Each value is scaled by
C_pad,pad / C_Σ like the raw rows (1 for Grounded Square Pad Qubit: no lumped C). Existing corrected rows are
replaced, so a rerun gives the same file.

    <env with the corrected SCGSim>/bin/python mode_spr_corrected.py --case-root <root> \
        --table <csv> --record w20=<F.json> --record w10=<F.json>
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

from run_identity import require_table_matches_case
from scgsim.palace import inspect_run_trustworthiness, resolve_palace_result
from scgsim.semantics import read_surface_epr_correction

KINDS = ("MA", "MS", "SA")
PREPARE_RECORD_FILE = "prepare_record.json"  # written by grounded_square_pad_qubit_es.py
TERMINAL = "pad"


def main() -> None:
    """Add the corrected rows of every record to the table."""
    arguments = parse_arguments()
    with arguments.table.open() as handle:
        reader = csv.DictReader(handle)
        columns = reader.fieldnames
        rows = [row for row in reader if row["kind"] == "raw"]
    prepared = json.loads((arguments.case_root / PREPARE_RECORD_FILE).read_text())
    run_dir = Path(prepared["run_dir"])
    snapshots = inspect_run_trustworthiness(run_dir).passes
    # The table is overwritten below: refuse one written for another run before touching it.
    require_table_matches_case(
        rows,
        arguments.table.name,
        {snapshot.pass_number: snapshot.mesh_elements for snapshot in snapshots},
        prepared["run_id"],
    )
    resolved = resolve_palace_result(run_dir, expected_handoff_id=prepared["handoff_id"])
    records = {
        name: read_surface_epr_correction(path)
        for name, path in (item.split("=", 1) for item in arguments.record)
    }
    added = []
    for snapshot in snapshots:
        first = next(row for row in rows if int(row["pass"]) == snapshot.pass_number)
        iteration = snapshot.pass_number if snapshot.source.startswith("iteration") else None
        voltages = {TERMINAL: float(first["mode_voltage_pad_v"])}
        scale = float(first["c_pad_pad_ff"]) / float(first["c_sigma_ff"])
        for name, record in records.items():
            es = resolved.electrostatic_result(
                palace_iteration=iteration, surface_correction=record
            )
            totals = corrected_totals(es.energies(voltages).surface_correction)
            for (kind, band), value in totals.items():
                added.append(
                    {column: first[column] for column in columns}
                    | {
                        "interface": kind,
                        "band": band,
                        "kind": f"corrected_{name}",
                        "participation": scale * value,
                        "eig_participation": "",
                    }
                )
    with arguments.table.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows + added)
    print(f"{len(added)} corrected rows -> {arguments.table}")


def parse_arguments() -> argparse.Namespace:
    """The case root, the table and the records as NAME=PATH."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--case-root", type=Path, required=True)
    parser.add_argument("--table", type=Path, required=True)
    parser.add_argument("--record", action="append", required=True)
    return parser.parse_args()


def corrected_totals(correction: Any) -> dict[tuple[str, str], float]:
    """Per type: the corrected units' band 2, their F × band 1, and the corrected total."""
    totals = {(kind, band): 0.0 for kind in KINDS for band in ("band2", "F_x_band1", "total")}
    for region, unit in correction.units.items():
        kind = region.selection.interface_type
        totals[(kind, "total")] += unit.after
        if unit.band1 is not None:
            totals[(kind, "band2")] += unit.interior
            totals[(kind, "F_x_band1")] += unit.after - unit.interior
    return totals


if __name__ == "__main__":
    main()
