"""The recorded SimplePad Electrostatic-vs-Eigenmode benchmark rebuilds without a solver.

The report generator reads only `data/`. It pairs each run's Q2D-corrected totals with
its passes by position and, when a mode SPR table fails to read, still writes a page
that says it is waiting for data. So the data must cover the same passes in every
source, and a report build must reach the pair comparison, not that fallback.
"""

import csv
import json
import math
import subprocess
import sys
from pathlib import Path

import pytest

BENCHMARK = (
    Path(__file__).resolve().parents[1]
    / "notebooks/ComponentSimulation/SimplePad/electrostatic_benchmark"
)
DATA = BENCHMARK / "data"
RUNS = ("04", "05", "06")
# Columns that hold words; every other non-empty value is a number.
TEXT_COLUMNS = {"run", "amr", "route", "terminal", "interface", "band", "kind", "within_1mhz"}


def read_rows(name: str) -> list[dict[str, str]]:
    with (DATA / name).open(newline="") as handle:
        return list(csv.DictReader(handle))


def test_every_recorded_table_parses_to_finite_numbers():
    for path in sorted(DATA.glob("*.csv")):
        rows = read_rows(path.name)
        assert rows, path.name
        for row in rows:
            assert None not in row, f"{path.name}: a row has more fields than the header"
            for column, value in row.items():
                if column in TEXT_COLUMNS or value == "":
                    continue
                assert math.isfinite(float(value)), f"{path.name} {column}={value}"
    for path in sorted(DATA.glob("*.json")):
        json.loads(path.read_text())


def test_each_run_covers_the_same_passes_in_every_source():
    corrected = json.loads((DATA / "corrected_q2d_totals.json").read_text())
    for run in RUNS:
        summary = json.loads((DATA / f"run{run}_simplepad_summary.json").read_text())
        passes = [record["pass"] for record in summary["passes"]]
        assert passes == list(range(1, len(passes) + 1)), run
        per_pass = {int(row["pass"]) for row in read_rows(f"run{run}_per_pass.csv")}
        mode_spr = {int(row["pass"]) for row in read_rows(f"run{run}_mode_spr.csv")}
        assert per_pass == mode_spr == set(passes), run
        for kind, values in corrected["w20_per_pass"][f"es{run}"].items():
            assert len(values) == len(passes), (run, kind)


def test_report_builds_from_the_recorded_data(tmp_path):
    # Plotly comes with the palace-notebooks group, which the simulation-checks job installs.
    pytest.importorskip("plotly", reason="needs the palace-notebooks dependency group")
    report = tmp_path / "report.html"
    result = subprocess.run(
        [
            sys.executable,
            str(BENCHMARK / "scripts/gen_simplepad_benchmark.py"),
            "--data-dir",
            str(DATA),
            "--out",
            str(report),
        ],
        capture_output=True,
        text=True,
        cwd=tmp_path,
        timeout=600,
    )
    assert result.returncode == 0, result.stderr
    # The generator recomputes each pass's band change and compares it with the summary JSON.
    assert "max |Δ% - json| = 0.00e+00" in result.stdout
    page = report.read_text(encoding="utf-8")
    assert "A／B／C 一覽" in page  # the pair comparison, built only when mode SPR reads
    assert "等 mode SPR 資料" not in page
