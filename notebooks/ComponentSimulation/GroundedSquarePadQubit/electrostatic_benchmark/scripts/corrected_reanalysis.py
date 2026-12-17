"""Raw and Q2D-corrected participation of every pass of a completed run, re-resolved at read time.

A read-time correction, for an SCGSim newer than the one that solved the run (the scgsim#330
edge correction with OrcaPen's F records, orcapen-sc-pdk PR #106). It runs
in an environment that holds only that SCGSim, so it imports nothing from this bundle and no run
is solved again.

For each pass SCGSim read, ``electrostatic_result(palace_iteration=N, surface_correction=record)``
for each record, and for each terminal at 1 V alone (others and ground at 0 V; for Grounded Square Pad Qubit the
pad alone is the Eigenmode qubit mode), each interface type's participation before and after the
correction (``energies(v).surface_correction.by_type``), with the record's conductor check. The
raw value SCGSim calls "before" adds up every unit of the type, side walls included. Evidence only.

    <env with the corrected SCGSim>/bin/python corrected_reanalysis.py --case-root <root> \
        --record <F.json>... --output <file.json>
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from scgsim.palace import inspect_run_trustworthiness, resolve_palace_result
from scgsim.semantics import read_surface_epr_correction

KINDS = ("MA", "MS", "SA")
PREPARE_RECORD_FILE = "prepare_record.json"  # written by grounded_square_pad_qubit_es.py


def main() -> None:
    """Re-resolve the run, correct every pass with every record, write the comparison."""
    arguments = parse_arguments()
    prepared = json.loads((arguments.case_root / PREPARE_RECORD_FILE).read_text())
    run_dir = Path(prepared["run_dir"])
    resolved = resolve_palace_result(run_dir, expected_handoff_id=prepared["handoff_id"])
    records = {path.stem: read_surface_epr_correction(path) for path in arguments.record}
    passes = [
        pass_values(resolved, snapshot, records)
        for snapshot in inspect_run_trustworthiness(run_dir).passes
    ]
    result = {
        "run": arguments.case_root.name,
        "handoff_id": prepared["handoff_id"],
        "passes": passes,
    }
    arguments.output.write_text(json.dumps(result, indent=2) + "\n")
    print_table(result)


def parse_arguments() -> argparse.Namespace:
    """The case root, the F records and the output file."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--case-root", type=Path, required=True)
    parser.add_argument("--record", type=Path, nargs="+", required=True)
    parser.add_argument("--output", type=Path, required=True)
    return parser.parse_args()


def pass_values(resolved: Any, snapshot: Any, records: dict[str, Any]) -> dict[str, Any]:
    """One pass: per record and terminal, each type's raw and corrected participation."""
    number = snapshot.pass_number
    iteration = number if snapshot.source.startswith("iteration") else None
    values: dict[str, Any] = {"pass": number, "source": snapshot.source, "records": {}}
    for name, record in records.items():
        es = resolved.electrostatic_result(palace_iteration=iteration, surface_correction=record)
        per_terminal = {}
        for terminal in es.terminals.names:
            voltages = {t: 1.0 if t == terminal else 0.0 for t in es.terminals.names}
            by_type = es.energies(voltages).surface_correction.by_type
            per_terminal[terminal] = {
                kind: {
                    "raw": by_type[kind].before,
                    "corrected": by_type[kind].after,
                    "factor": by_type[kind].factor,
                    "kept_raw_units": len(by_type[kind].kept_raw_units),
                }
                for kind in KINDS
                if kind in by_type
            }
        values["records"][name] = {
            "conductor_check": str(es.surface_correction.conductor_check),
            "per_terminal": per_terminal,
        }
    return values


def print_table(result: dict[str, Any]) -> None:
    """Per pass, record and terminal: raw and corrected MA, MS, SA, and the change from before."""
    previous: dict[tuple, float] = {}
    for record_pass in result["passes"]:
        for name, record in record_pass["records"].items():
            for terminal, kinds in record["per_terminal"].items():
                cells = []
                for kind, value in kinds.items():
                    for which in ("raw", "corrected"):
                        key = (name, terminal, kind, which)
                        now = value[which]
                        change = previous.get(key)
                        delta = (
                            "" if change is None else f" ({100 * (now - change) / abs(now):+.2f}%)"
                        )
                        cells.append(f"{kind} {which} {now:.4e}{delta}")
                        previous[key] = now
                print(f"pass {record_pass['pass']} {name} {terminal}: " + "; ".join(cells))
            print(f"  conductor_check {name}: {record['conductor_check'][:160]}")


if __name__ == "__main__":
    main()
