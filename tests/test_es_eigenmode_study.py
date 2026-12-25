"""The ES-vs-Eigenmode study's analysis, checked before any run (Issue #144).

- The junction inductance rule against a hand computation.
- The two-terminal mode SPR on a small matrix whose mode and participations are worked by hand,
  through SCNSim's circuit and SCGSim's own ``energies(v)``.
- The one-terminal case against the Grounded Square Pad Qubit benchmark's recorded tables: the
  generalised circuit gives the recorded frequencies and mode voltages bit for bit, and the
  chain gives the recorded mode SPR.
- Preparing the Eigenmode run of an attempt whose Electrostatic run is missing or unfinished
  stops with a message that says so, and writes nothing.
- Each attempt of a case has its own folder: an existing attempt is refused, never overwritten.
- The F1 job script names the case and the attempt, and gives srun the threads per rank.
- The comparison reads the Eigenmode run F1 returned, not the prepared folder, and counts the
  F1 job's core-hours once, from the parent row of its sacct record.
- The report pages' interactive charts are what ``plot_comparison.py`` draws from the files
  committed in ``data/<case>/``, and every chart page reaches the one shared Plotly bundle.

The matrices below are test inputs, not results. The L rule needs only NumPy; the rest needs
SCGSim and SCNSim (the `palace-notebooks` and `circuit-notebooks` groups), which the
simulation-checks job installs.
"""

import csv
import importlib
import json
import math
import posixpath
import re
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
STUDY_SCRIPTS = ROOT / "notebooks/ComponentSimulation/EsEigenmodeStudy/scripts"
STUDY_DATA = ROOT / "notebooks/ComponentSimulation/EsEigenmodeStudy/data"
BENCHMARK = ROOT / "notebooks/ComponentSimulation/GroundedSquarePadQubit/electrostatic_benchmark"
DOCS = ROOT / "docs"
FEMTO = 1e-15
PLANCK = 6.62607015e-34


def study_module(name: str):
    """A module of the study's or the benchmark's scripts, which import their siblings by name."""
    for folder in (STUDY_SCRIPTS, BENCHMARK / "scripts"):
        if str(folder) not in sys.path:
            sys.path.append(str(folder))
    return importlib.import_module(name)


def needs(*packages: str) -> None:
    for package in packages:
        pytest.importorskip(package, reason=f"needs {package} (a notebook dependency group)")


# --- The L rule --------------------------------------------------------------------------------


def test_inductance_rule_matches_a_hand_computation():
    """C_Σ = 56 fF (the Issue's estimate): E_C/h = e²/(2 C_Σ h) = 0.345896952 GHz;
    E_J/h = (4.5 + 0.345896952)² / (8 × 0.345896952) GHz = 8.486168034 GHz;
    L = (Φ0/2π)² / E_J = 19.26211126 nH (worked in 30-digit decimal arithmetic)."""
    rule = study_module("junction_inductance")
    result = rule.inductance_for_f01(56e-15)
    assert result.e_c_j / PLANCK / 1e9 == pytest.approx(0.3458969522, rel=1e-9)
    assert result.e_j_j / PLANCK / 1e9 == pytest.approx(8.486168034, rel=1e-9)
    assert result.inductance_h * 1e9 == pytest.approx(19.26211126, rel=1e-9)
    # √(8 E_J E_C) = ħ/√(L C_Σ): the linear mode sits E_C/h above f01.
    linear = result.f01_hz + result.e_c_j / PLANCK
    assert result.linear_frequency_hz == pytest.approx(linear, rel=1e-12)


def test_c_sigma_of_two_floating_islands_and_of_one_grounded_pad():
    rule = study_module("junction_inductance")
    maxwell = np.array([[100.0, -30.0], [-30.0, 80.0]]) * FEMTO
    floating = rule.c_sigma_f(("pad_a", "pad_b"), maxwell, ("pad_a", "pad_b"))
    # C_ab + C_ag C_bg / (C_ag + C_bg) = 30 + 70 × 50 / 120 fF = 7100/120 fF.
    assert floating == pytest.approx(7100 / 120 * FEMTO, rel=1e-14)
    # An extracted matrix that is not exactly symmetric is read as (C + Cᵀ)/2.
    skewed = maxwell + np.array([[0.0, 1.0], [-1.0, 0.0]]) * FEMTO
    assert rule.c_sigma_f(("pad_a", "pad_b"), skewed, ("pad_a", "pad_b")) == pytest.approx(
        floating, rel=1e-14
    )
    grounded = rule.c_sigma_f(("pad",), [[96.0 * FEMTO]], ("pad", None))
    assert grounded == pytest.approx(96.0 * FEMTO, rel=1e-14)
    with pytest.raises(ValueError, match="positive"):
        rule.inductance_for_f01(-1.0)


# --- Mode SPR ----------------------------------------------------------------------------------


def electrostatic_result(terminals, maxwell_f, regions_cp_f):
    """A real SCGSim Electrostatic result over ``terminals`` with the given region matrices.

    ``regions_cp_f`` maps (interface, index, baseline index, margin or None) to Cp in farads.
    """
    from scgsim.palace import (
        CapacitanceMatrix,
        EnergyRegion,
        GroundReference,
        PalaceElectrostaticResult,
        RegionCapacitance,
        SurfaceSelection,
        Terminal,
        TerminalBasis,
    )

    basis = TerminalBasis(
        tuple(Terminal(index=i + 1, name=name, net_id=name) for i, name in enumerate(terminals))
    )
    regions, matrices = [], []
    for (kind, index, baseline, margin), cp in regions_cp_f.items():
        selection = SurfaceSelection(
            interface_type=kind,
            rows=(f"{kind}_{index}",),
            face_kinds=("top",),
            sidewall_edge=None,
            sides=(),
            entities=(),
            nets=(),
            attributes=(index,),
            baseline_index=baseline,
            margin_um=margin,
            margin_index=None if margin is None else int(margin * 2),
            bands=(),
        )
        region = EnergyRegion(
            kind="surface", index=index, name=f"{kind}_{index}", selection=selection
        )
        regions.append(region)
        matrices.append(RegionCapacitance(basis, tuple(map(tuple, cp)), region))
    return PalaceElectrostaticResult(
        terminals=basis,
        reference=GroundReference(("ground",), ("ground",), ("chip/GROUND",), False),
        capacitance=CapacitanceMatrix(basis, tuple(map(tuple, maxwell_f))),
        regions=tuple(regions),
        cp_status="available",
        region_capacitances=tuple(matrices),
        provenance={"handoff_id": "test-input"},
    )


def mode_spr(es, terminals, junction, inductance_h):
    """The study's chain: the circuit mode, then SCGSim's energies, then the band split."""
    chain = study_module("circuit_mode_spr")
    matrix = es.capacitance.matrix_f(order=terminals)
    mode = chain.linear_mode(terminals, matrix, inductance_h, junction)
    shares = chain.electrostatic_shares(es, es.energies(mode.voltages))
    return mode, chain.band_split(shares, 1.0)


def test_two_terminal_mode_spr_matches_a_hand_computation():
    """C = [[100, −30], [−30, 80]] fF with L between the islands. The one mode is
    v ∝ C⁻¹ d = (50, −70)/7100 ∝ (5, −7), so vᵀ C v = 2500 + 3920 + 2100 = 8520 (fF, v in those
    units), and a region's share is vᵀ Cp v / 8520. Cp (1e-3 fF): whole [[2, −1], [−1, 3]] gives
    25·2 + 70·1 + 49·3 = 267; the 0.5 µm row [[1, 0], [0, 1]] gives 74; the 1.0 µm row
    [[0.5, 0], [0, 0.5]] gives 37. So band 0 = 193, band 1 = 37, band 2 = 37, band 1+2 = 74 and
    the whole surface 267, each over 8.52e6. The frequency is 1/(2π√(L C_Σ)), C_Σ = 7100/120 fF.
    """
    needs("scgsim", "scnsim")
    terminals, junction = ("pad_a", "pad_b"), ("pad_a", "pad_b")
    milli_ff = 1e-3 * FEMTO
    es = electrostatic_result(
        terminals,
        np.array([[100.0, -30.0], [-30.0, 80.0]]) * FEMTO,
        {
            ("SA", 1, 1, None): np.array([[2.0, -1.0], [-1.0, 3.0]]) * milli_ff,
            ("SA", 2, 1, 0.5): np.eye(2) * milli_ff,
            ("SA", 3, 1, 1.0): np.eye(2) * 0.5 * milli_ff,
        },
    )
    expected = {"band0": 193, "band1": 37, "band2": 37, "band1+band2": 74, "whole_surface": 267}
    for inductance_h in (10e-9, 20e-9):
        mode, bands = mode_spr(es, terminals, junction, inductance_h)
        voltages = mode.voltages
        assert voltages["pad_a"] / voltages["pad_b"] == pytest.approx(-5 / 7, rel=1e-12)
        c_sigma = 7100 / 120 * FEMTO
        frequency = 1 / (2 * math.pi * math.sqrt(inductance_h * c_sigma))
        assert mode.frequency_hz == pytest.approx(frequency, rel=1e-12)
        # The share does not depend on L: one junction, one mode shape.
        for band, numerator in expected.items():
            assert bands[("SA", band)] == pytest.approx(numerator / 8.52e6, rel=1e-12), band
        assert bands[("MA", "whole_surface")] == 0


def recorded_rows(run: str) -> list[dict[str, str]]:
    with (BENCHMARK / "data" / f"run{run}_mode_spr.csv").open(newline="") as handle:
        return [row for row in csv.DictReader(handle) if row["kind"] == "raw"]


@pytest.mark.parametrize("run", ["04", "05", "06"])
def test_one_terminal_circuit_reproduces_the_recorded_benchmark_bit_for_bit(run):
    needs("scnsim")
    chain = study_module("circuit_mode_spr")
    # The circuit columns repeat on every band row of a pass; one row per pass is enough.
    for row in recorded_rows(run):
        if (row["interface"], row["band"]) != ("MA", "band0"):
            continue
        c_pad_pad = float(row["c_pad_pad_ff"]) * FEMTO  # as the benchmark wrote it, / FEMTO
        mode = chain.linear_mode(("pad",), [[c_pad_pad]], 10e-9, ("pad", None))
        assert mode.frequency_hz / 1e9 == float(row["f_scnsim_ghz"]), row["pass"]
        assert mode.voltages["pad"] == float(row["mode_voltage_pad_v"]), row["pass"]


def test_one_terminal_chain_reproduces_the_recorded_mode_spr():
    """Run 04, every pass: an SCGSim result whose region matrices carry the recorded unit
    participations (Cp = p × C_pad,pad: banded whole surfaces, their 0.5 and 1.0 µm rows, and
    the rest of each type's whole surface) gives back the recorded band values."""
    needs("scgsim", "scnsim")
    by_pass: dict[int, dict] = {}
    for row in recorded_rows("04"):
        by_pass.setdefault(int(row["pass"]), {"c": float(row["c_pad_pad_ff"]) * FEMTO})
        by_pass[int(row["pass"])][(row["interface"], row["band"])] = float(row["participation"])
    for number, recorded in by_pass.items():
        c = recorded["c"]
        regions = {}
        for offset, kind in enumerate(("MA", "MS", "SA")):
            band12, band2 = recorded[(kind, "band1+band2")], recorded[(kind, "band2")]
            banded = recorded[(kind, "band0")] + band12
            base = 10 * offset + 1
            regions[(kind, base, base, None)] = [[banded * c]]
            regions[(kind, base + 1, base, 0.5)] = [[band12 * c]]
            regions[(kind, base + 2, base, 1.0)] = [[band2 * c]]
            rest = recorded[(kind, "whole_surface")] - banded
            regions[(kind, base + 3, base + 3, None)] = [[rest * c]]
        es = electrostatic_result(("pad",), [[c]], regions)
        _, bands = mode_spr(es, ("pad",), ("pad", None), 10e-9)
        for key, value in bands.items():
            assert value == pytest.approx(recorded[key], rel=1e-12, abs=1e-24), (number, key)


# --- Attempts, preparation and the F1 job --------------------------------------------------------

CASE = "floating-square-pad-qubit"


def test_two_attempts_of_one_case_keep_their_own_folders(tmp_path, monkeypatch):
    """<run root>/<case>/<attempt>: a second attempt sits beside the first, and preparing an
    attempt that exists stops before anything is built, leaving the earlier files as they were.
    The attempt ID is required (no clock default) and must be a folder and job-name word."""
    needs("scgsim", "gdsfactory")
    prepare = study_module("prepare_electrostatic")
    monkeypatch.setenv("ES_EIGENMODE_STUDY_RUN_ROOT", str(tmp_path))
    first = prepare.new_attempt_folder(CASE, "a1")
    (first / "electrostatic_record.json").write_text("the first attempt's record")
    second = prepare.new_attempt_folder(CASE, "a2")
    assert sorted((tmp_path / CASE).iterdir()) == [first, second]
    arguments = ["prepare_electrostatic.py", "--coupon", "floating_square_pad_qubit_coupon"]
    monkeypatch.setattr(sys, "argv", [*arguments, "--attempt", "a1"])
    with pytest.raises(FileExistsError, match="choose a new --attempt"):
        prepare.main()
    assert [path.name for path in first.iterdir()] == ["electrostatic_record.json"]
    assert (first / "electrostatic_record.json").read_text() == "the first attempt's record"
    for attempt in ([], ["--attempt", ".."], ["--attempt", "a/b"], ["--attempt", "a b"]):
        monkeypatch.setattr(sys, "argv", [*arguments, *attempt])
        with pytest.raises(SystemExit):
            prepare.main()
    assert sorted((tmp_path / CASE).iterdir()) == [first, second]


def test_eigenmode_preparation_refuses_an_attempt_without_a_finished_electrostatic_run(
    tmp_path, monkeypatch
):
    needs("scgsim", "gdsfactory")
    prepare = study_module("prepare_eigenmode")
    study_runs = study_module("study_runs")
    attempt = tmp_path / CASE / "a1"
    attempt.mkdir(parents=True)
    arguments = [
        "prepare_eigenmode.py", "--attempt-root", str(attempt), "--palace-executable", "palace.bin",
        "--nodes", "1", "--ntasks", "2", "--cpus-per-task", "1",
        "--partition", "chosen-by-the-human", "--account", "chosen-by-the-human",
        "--approval", "https://github.com/OWNER/REPO/issues/1#issuecomment-1",
    ]  # fmt: skip
    monkeypatch.setattr(sys, "argv", arguments)
    with pytest.raises(study_runs.StudyError, match="electrostatic_record.json is missing"):
        prepare.main()
    # Prepared but never run: the folder holds no returned receipt.
    (attempt / "electrostatic").mkdir()
    record = {"run_folder": "electrostatic", "handoff_id": "0" * 64, "settings": {}}
    (attempt / "electrostatic_record.json").write_text(json.dumps(record))
    with pytest.raises(study_runs.StudyError, match="is not a complete run of handoff 0{64}"):
        prepare.main()
    assert not (attempt / "eigenmode").exists()


@pytest.mark.parametrize("nodes", [1, 4])
def test_eigenmode_job_script_names_the_attempt_checks_the_nodes_and_gives_srun_the_threads(nodes):
    """The job script as SCGSim renders it into run_palace.sbatch from the study's request (the
    handoff writes this text; building one would need Gmsh). The job name carries the case and
    the attempt. srun on Slurm 22.05 does not inherit --cpus-per-task from the job; without the
    flag every rank's OpenMP threads share one core under --cpu-bind=cores. The node check runs
    before Palace on one node and on several; the study leaves it to SCGSim's default."""
    needs("scgsim", "gdsfactory")
    from scgsim.palace.run.script import render_script
    from scgsim.palace.run.settings import execution_settings

    prepare = study_module("prepare_eigenmode")
    arguments = prepare.argparse.Namespace(
        nodes=nodes, ntasks=28, cpus_per_task=16, partition="p", account="a",
        time=None, mem="500G", mem_per_cpu=None, palace_executable="palace.bin", setup=[],
    )  # fmt: skip
    job_name = prepare.job_name(CASE, "2026-12-17.a2")
    script = render_script(
        execution_settings(**prepare.job_request(arguments, job_name)),
        config_schema="test-input",
        convergence_declared=False,
        mesh="palace.msh",
        from_input_package=False,
    )
    assert job_name == f"orcapen-{CASE}-2026-12-17.a2-eigenmode"
    assert re.fullmatch(r"[A-Za-z0-9._-]+", job_name)
    lines = script.splitlines()
    assert f"#SBATCH --job-name={job_name}" in lines
    node_check, palace = [line for line in lines if "srun " in line]
    srun = "srun --mpi=pmix --cpu-bind=cores --cpus-per-task=16 "
    assert f"{srun}python3 metadata/node_check.py probe " in node_check
    assert f'{srun}"$PALACE_EXECUTABLE" ' in palace
    with pytest.raises(study_module("study_runs").StudyError, match="'a b' is not a name"):
        prepare.job_name(CASE, "a b")


# --- The comparison reads what F1 returned -------------------------------------------------------


def test_comparison_reads_the_returned_eigenmode_run_not_the_prepared_one(tmp_path, monkeypatch):
    """The prepared eigenmode/ and its archive are inputs; F1's run comes back to
    returned/eigenmode. With nothing returned yet the comparison stops on that folder (SCGSim's
    own refusal) and touches neither the prepared folder nor its archive."""
    needs("scgsim", "scnsim", "gdsfactory")
    compare = study_module("compare_runs")
    study_runs = study_module("study_runs")
    attempt = tmp_path / CASE / "a1"
    (attempt / "eigenmode" / "metadata").mkdir(parents=True)
    (attempt / "eigenmode" / "metadata" / "handoff.json").write_text("as prepared")
    (attempt / "eigenmode.tar.gz").write_bytes(b"as prepared")
    record = {"run_folder": "eigenmode", "handoff_id": "1" * 64}
    (attempt / "eigenmode_record.json").write_text(json.dumps(record))
    monkeypatch.setattr(sys, "argv", ["compare_runs.py", "--attempt-root", str(attempt)])
    returned = re.escape(str(attempt / "returned" / "eigenmode"))
    with pytest.raises(study_runs.StudyError, match=f"{returned} is not a complete run of handoff"):
        compare.main()
    assert (attempt / "eigenmode" / "metadata" / "handoff.json").read_text() == "as prepared"
    assert (attempt / "eigenmode.tar.gz").read_bytes() == b"as prepared"
    assert sorted(path.name for path in attempt.iterdir()) == [
        "eigenmode", "eigenmode.tar.gz", "eigenmode_record.json",
    ]  # fmt: skip


def test_core_hours_are_the_parent_jobs_cpu_time_counted_once(tmp_path):
    """record_sacct.sh's file for job 2147269, returned beside the run: the parent row's
    CPUTimeRAW is 3656 s × 448 CPUs = 1637888 CPU-s, and 1637888 / 3600 = 454.9689 core-hours.
    The .batch, .extern and .0 steps lie within the parent's time and are not added (with them
    the sum would be 5297248 CPU-s)."""
    needs("scgsim", "scnsim", "gdsfactory")
    compare = study_module("compare_runs")
    study_runs = study_module("study_runs")
    attempt = tmp_path / CASE / "a1"
    (attempt / "returned").mkdir(parents=True)
    (attempt / "returned" / "eigenmode_sacct_2147269.txt").write_text(
        "JobID|JobName|State|ExitCode|ElapsedRaw|CPUTimeRAW|MaxRSS|NNodes|NCPUS\n"
        f"2147269|orcapen-{CASE}-a1-eigenmode|COMPLETED|0:0|3656|1637888||4|448\n"
        "2147269.batch|batch|COMPLETED|0:0|3656|409472|812M|1|112\n"
        "2147269.extern|extern|COMPLETED|0:0|3656|1637888|1M|4|448\n"
        "2147269.0|palace.bin|COMPLETED|0:0|3600|1612800|96211M|4|448\n"
    )

    def returned_run(job_id):
        """The one field read here of a resolved run: the job its returned receipt names."""
        receipt = SimpleNamespace(job_identity={"job_id": job_id, "job_name": "orcapen-..."})
        return SimpleNamespace(resolved=SimpleNamespace(returned_receipt=receipt))

    cost = compare.eigenmode_compute(attempt, returned_run("2147269"))
    assert cost["cpu_time_s"] == 1637888 == 3656 * 448
    assert cost["core_hours"] == pytest.approx(454.968889, abs=1e-6)
    assert (cost["elapsed_s"], cost["nodes"], cost["cpus"]) == (3656, 4, 448)
    with pytest.raises(study_runs.StudyError, match="eigenmode_sacct_2147270.txt is missing"):
        compare.eigenmode_compute(attempt, returned_run("2147270"))


# --- The report's charts -----------------------------------------------------------------------


def test_report_charts_draw_from_the_committed_tables(tmp_path, monkeypatch):
    """plot_comparison.py, run on the committed data/ alone, draws exactly the chart pages and
    Plotly bundle the docs carry; each edition's report page shows exactly its own charts; and
    every chart page reaches the one bundle the English edition ships, wherever it is served."""
    needs("plotly", "yaml")
    import yaml

    plot = study_module("plot_comparison")
    monkeypatch.setattr(
        sys, "argv", ["plot_comparison.py", "--data", str(STUDY_DATA), "--docs", str(tmp_path)]
    )
    plot.main()
    drawn = sorted(path.relative_to(tmp_path) for path in tmp_path.rglob("*") if path.is_file())
    for relative in drawn:
        assert (DOCS / relative).read_bytes() == (tmp_path / relative).read_bytes(), relative

    bundle = "en/simulation/charts/plotly.min.js"  # where the built site serves it
    for edition, served in (("", "en/"), ("zh-TW", "")):
        folder = Path(edition) / "simulation/charts/es-eigenmode"
        page = (
            DOCS / edition / "simulation/electrostatic-eigenmode-surface-participation.qmd"
        ).read_text()
        shown = set(re.findall(r'askr-chart-view src="charts/es-eigenmode/([\w-]+\.html)"', page))
        assert shown == {path.name for path in drawn if path.parent == folder}
        assert shown == {path.name for path in (DOCS / folder).glob("*.html")}
        for name in shown:
            source = re.search(r'<script src="([^"]+)">', (DOCS / folder / name).read_text())[1]
            chart = posixpath.join(served + "simulation/charts/es-eigenmode", name)
            assert posixpath.normpath(posixpath.join(posixpath.dirname(chart), source)) == bundle
    config = yaml.safe_load((DOCS / "_quarto.yml").read_text())
    assert "simulation/charts/plotly.min.js" in config["project"]["resources"]
