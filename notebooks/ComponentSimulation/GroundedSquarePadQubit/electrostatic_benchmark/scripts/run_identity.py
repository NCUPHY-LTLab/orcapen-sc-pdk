"""Refuse to combine inputs that come from different benchmark runs.

A run is named three ways: its case folder (``run_id`` in ``prepare_record.json``, for example
``simplepad-es-run04-route-b``), the label its tables carry (``run04``) and its route. Each of
its passes also has an element count, which two runs share only by accident. Every script that
combines a case folder with a table, a label or a route, and the report that combines the tables
of one run, checks these before it reads on, and names the fields that disagree.

Standard library only, so the scripts of the Q2D correction environment can import it.
"""

from __future__ import annotations

import csv
import json
from collections.abc import Iterable, Mapping
from pathlib import Path


class RunMismatchError(ValueError):
    """Two inputs come from different runs."""


def require_label_names_run(label: str, run_id: str) -> None:
    """The label (``run04``) must be one of the dash-separated words of the case's run id."""
    if label not in run_id.split("-"):
        raise RunMismatchError(f"label {label!r} does not name case {run_id!r}")


def require_route(route: str, case_route: str, run_id: str) -> None:
    """The route asked for must be the route the case was prepared on."""
    if route != case_route:
        raise RunMismatchError(
            f"--route {route}, but case {run_id!r} was prepared on Route {case_route}"
        )


def elements_by_pass(rows: Iterable[Mapping[str, str]], source: str) -> dict[int, int]:
    """Each pass's element count in a table; one pass with two counts means two runs were mixed."""
    found: dict[int, int] = {}
    for row in rows:
        number, elements = int(float(row["pass"])), int(float(row["elements"]))
        if found.setdefault(number, elements) != elements:
            raise RunMismatchError(
                f"{source}: pass {number} has {found[number]} and {elements} elements"
            )
    return found


def require_same_passes(
    first: Mapping[int, int], first_source: str, second: Mapping[int, int], second_source: str
) -> None:
    """Both sources list the same passes with the same element counts."""
    problems = [
        f"pass {number}: {first.get(number, 'absent')} elements in {first_source}, "
        f"{second.get(number, 'absent')} in {second_source}"
        for number in sorted(set(first) | set(second))
        if first.get(number) != second.get(number)
    ]
    if problems:
        raise RunMismatchError(
            f"{first_source} and {second_source} are different runs: " + "; ".join(problems)
        )


def require_table_matches_case(
    rows: list[Mapping[str, str]], table_source: str, case_elements: Mapping[int, int], run_id: str
) -> None:
    """A table written for one run (its ``run`` label and per-pass elements) against a case."""
    for label in sorted({row["run"] for row in rows}):
        require_label_names_run(label, run_id)
    table_elements = elements_by_pass(rows, table_source)
    require_same_passes(case_elements, f"case {run_id!r}", table_elements, table_source)


def require_recorded_run_consistent(data_dir: Path, number: str, route: str) -> None:
    """Run ``number``'s summary, per-pass, mode SPR and corrected tables all come from that run.

    The labels name it, the summary's route is ``route``, all three tables give every pass the same
    element count, the corrected totals have one value per pass, and the mode SPR table's
    Eigenmode frequency is the Route ``route`` reference's at each pass.
    """
    label = f"run{number}"
    summary_file = data_dir / f"{label}_simplepad_summary.json"
    summary = json.loads(summary_file.read_text())
    require_label_names_run(label, summary["run"])
    if summary["route"] != route:
        raise RunMismatchError(
            f"{summary_file.name}: route {summary['route']}, expected Route {route}"
        )
    summary_elements = {record["pass"]: record["elements"] for record in summary["passes"]}
    for kind in ("per_pass", "mode_spr"):
        table = data_dir / f"{label}_{kind}.csv"
        rows = _rows(table)
        labels = {row["run"] for row in rows}
        if labels != {label}:
            raise RunMismatchError(f"{table.name}: run labels {sorted(labels)}, expected {label!r}")
        table_elements = elements_by_pass(rows, table.name)
        require_same_passes(summary_elements, summary_file.name, table_elements, table.name)
    corrected = json.loads((data_dir / "corrected_q2d_totals.json").read_text())["w20_per_pass"]
    for kind, values in corrected[f"es{number}"].items():
        if len(values) != len(summary_elements):
            raise RunMismatchError(
                f"corrected_q2d_totals.json: es{number} {kind} has {len(values)} passes, "
                f"{summary_file.name} has {len(summary_elements)}"
            )
    reference = {
        int(row["pass"]): float(row["freq_ghz"])
        for row in _rows(data_dir / "simplepad_eigenmode_reference_per_pass.csv")
        if row["route"] == route
    }
    for row in _rows(data_dir / f"{label}_mode_spr.csv"):
        if row["f_eig_ghz"] and float(row["f_eig_ghz"]) != reference.get(int(row["pass"])):
            raise RunMismatchError(
                f"{label}_mode_spr.csv pass {row['pass']}: Eigenmode {row['f_eig_ghz']} GHz is not "
                f"the Route {route} reference's {reference.get(int(row['pass']))} GHz"
            )


def _rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as handle:
        return list(csv.DictReader(handle))
