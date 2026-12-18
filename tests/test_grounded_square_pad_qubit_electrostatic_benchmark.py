"""The recorded Grounded Square Pad Qubit ES-vs-Eigenmode benchmark rebuilds without a solver.

The report generator reads only `data/`. It pairs each run's Q2D-corrected totals with
its passes by position and, when a mode SPR table fails to read, still writes a page
that says it is waiting for data. So the data must cover the same passes in every
source, and a report build must reach the pair comparison, not that fallback.
"""

import csv
import importlib.util
import json
import math
import re
import subprocess
import sys
from pathlib import Path

import pytest

BENCHMARK = (
    Path(__file__).resolve().parents[1]
    / "notebooks/ComponentSimulation/GroundedSquarePadQubit/electrostatic_benchmark"
)
DATA = BENCHMARK / "data"
ROUTES = {"04": "B", "05": "A", "06": "B"}
RUNS = tuple(ROUTES)


def load_run_identity():
    """The benchmark scripts' standard-library run check, imported from its file."""
    path = BENCHMARK / "scripts/run_identity.py"
    spec = importlib.util.spec_from_file_location("benchmark_run_identity", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


run_identity = load_run_identity()
Mismatch = run_identity.RunMismatchError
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


def test_each_recorded_run_belongs_together():
    for run, route in ROUTES.items():
        summary = json.loads((DATA / f"run{run}_simplepad_summary.json").read_text())
        passes = [record["pass"] for record in summary["passes"]]
        assert passes == list(range(1, len(passes) + 1)), run
        run_identity.require_recorded_run_consistent(DATA, run, route)


def test_q2d_rows_refuse_a_mode_spr_table_from_another_run():
    """Codex's case: step 6 with run 06's case folder and run 04's mode SPR table."""
    name = "run04_mode_spr.csv"
    table = [row for row in read_rows(name) if row["kind"] == "raw"]
    # The case folder's passes and element counts, as its run folder reports them; run 06's
    # per-pass table holds the same values, so no run folder or solver is needed.
    run06_case = run_identity.elements_by_pass(read_rows("run06_per_pass.csv"), "run 06")
    run06_id = json.loads((DATA / "run06_simplepad_summary.json").read_text())["run"]
    with pytest.raises(Mismatch, match=f"'run04' does not name case '{run06_id}'"):
        run_identity.require_table_matches_case(table, name, run06_case, run06_id)
    # Relabelling the table does not hide it: the element counts still differ.
    relabelled = [row | {"run": "run06"} for row in table]
    with pytest.raises(Mismatch, match=r"pass 1: \d+ elements in case"):
        run_identity.require_table_matches_case(relabelled, name, run06_case, run06_id)
    run04_case = run_identity.elements_by_pass(read_rows("run04_per_pass.csv"), "run 04")
    run04_id = json.loads((DATA / "run04_simplepad_summary.json").read_text())["run"]
    run_identity.require_table_matches_case(table, name, run04_case, run04_id)


def test_a_route_or_label_that_does_not_match_the_case_is_refused():
    run_id = json.loads((DATA / "run05_simplepad_summary.json").read_text())["run"]
    with pytest.raises(Mismatch, match="--route B, but case .* Route A"):
        run_identity.require_route("B", "A", run_id)
    with pytest.raises(Mismatch, match="'run0' does not name"):
        run_identity.require_label_names_run("run0", run_id)


def test_recorded_tables_mixed_across_runs_are_refused(tmp_path):
    mixed = mix_run06_mode_spr_into_run04(tmp_path)
    with pytest.raises(Mismatch, match="run04_mode_spr.csv are different runs"):
        run_identity.require_recorded_run_consistent(mixed, "04", "B")


def mix_run06_mode_spr_into_run04(tmp_path: Path) -> Path:
    """A copy of data/ whose run04_mode_spr.csv is run 06's table relabelled run04."""
    mixed = tmp_path / "data"
    mixed.mkdir()
    for path in DATA.iterdir():
        (mixed / path.name).write_bytes(path.read_bytes())
    rows = [row | {"run": "run04"} for row in read_rows("run06_mode_spr.csv")]
    with (mixed / "run04_mode_spr.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return mixed


@pytest.fixture(scope="module")
def built_report(tmp_path_factory) -> tuple[str, str]:
    """The generator's printed line and the page it writes from the recorded data."""
    # Plotly comes with the palace-notebooks group, which the simulation-checks job installs.
    pytest.importorskip("plotly", reason="needs the palace-notebooks dependency group")
    folder = tmp_path_factory.mktemp("report")
    report = folder / "report.html"
    result = run_generator(DATA, report)
    assert result.returncode == 0, result.stderr
    return result.stdout, report.read_text(encoding="utf-8")


def run_generator(data_dir: Path, report: Path) -> subprocess.CompletedProcess:
    script = BENCHMARK / "scripts/gen_grounded_square_pad_qubit_benchmark.py"
    return subprocess.run(
        [sys.executable, str(script), "--data-dir", str(data_dir), "--out", str(report)],
        capture_output=True,
        text=True,
        cwd=report.parent,
        timeout=600,
    )


def test_report_refuses_tables_mixed_across_runs(tmp_path):
    pytest.importorskip("plotly", reason="needs the palace-notebooks dependency group")
    report = tmp_path / "report.html"
    result = run_generator(mix_run06_mode_spr_into_run04(tmp_path), report)
    assert result.returncode != 0
    assert "RunMismatchError" in result.stderr and "run04_mode_spr.csv" in result.stderr
    assert not report.exists()


def test_report_builds_from_the_recorded_data(built_report):
    printed, page = built_report
    # The generator recomputes each pass's band change and compares it with the summary JSON.
    assert "max |Δ% - json| = 0.00e+00" in printed
    assert "A／B／C 一覽" in page  # the pair comparison, built only when mode SPR reads
    assert "等 mode SPR 資料" not in page


def test_wall_time_rows_say_what_they_measure(built_report):
    _, page = built_report
    rows = dict(re.findall(r"<tr><td class='l'>([^<]*牆鐘[^<]*)</td>(.*?)</tr>", page))
    script_label, script_row = next(row for row in rows.items() if row[0].startswith("run script"))
    prepare_row = next(cells for label, cells in rows.items() if label.startswith("準備"))
    assert "不含切網格與準備" in script_label
    for run in RUNS:
        summary = json.loads((DATA / f"run{run}_simplepad_summary.json").read_text())
        script_s = summary["script_wall_s"]
        prepare_s = sum(summary["stage_wall_s"].values())
        # The run script's interval ends with the last pass but starts after preparation.
        assert script_s < summary["passes"][-1]["cumulative_with_prepare_s"], run
        assert f"{script_s:.0f} s" in script_row, run
        assert f"{prepare_s:.0f} s（切網格 {summary['stage_wall_s']['mesh_s']:.0f} s" in prepare_row
