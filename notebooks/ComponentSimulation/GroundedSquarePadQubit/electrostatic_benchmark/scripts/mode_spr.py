"""Mode SPR of a Grounded Square Pad Qubit ES run, pass by pass: ES C → SCNSim mode → energies(v).

An Electrostatic run alone gives unit-excitation participations. To compare with the Eigenmode
mode's participation, this script runs the ES → circuit → mode SPR chain and reports C (fF), L (nH)
and the frequency they give.

For each pass of a run prepared by ``grounded_square_pad_qubit_es.py``:

1. C: the pass's Maxwell diagonal C_pad,pad (the pad is the one terminal, ground the reference).
   C_Σ, the capacitance the junction sees, is C_pad,pad plus the reference's lumped C, which is
   none: the reference closes the pad with a linear 10 nH inductor and no capacitor (OrcaPen 596779e
   ``palace_eigenmode_bands_prepare_run.ipynb``, cell 7: ``PORT_INDUCTANCE_H = 10e-9`` in a
   ``LumpedElement``; its Palace ``LumpedPort`` has ``"L": 1e-08`` and no ``C``).
2. Circuit: SCNSim, C_pad,pad as a ``capacitor`` from pad to ground (its ``capacitance_network``
   takes at least two terminals; a one-terminal Maxwell matrix is that capacitor) and the 10 nH
   inductor from pad to ground, ``LinearModesSpec``: the mode frequency and the pad's mode
   voltage. The same frequency by hand, 1 / (2π √(L C_Σ)), is written beside it.
3. Mode SPR: SCGSim's ``energies(v)`` with the mode voltage. Its participation is the region's
   energy over the FEM electric energy ½ vᵀ C v; the mode SPR is over the whole
   electric energy ½ vᵀ C_tot v with C_tot = C + the explicit lumped C, so each participation is
   scaled by C_pad,pad / C_Σ (exactly 1 here: no lumped C). Thin-interface Cp is never added to
   the denominator. With one grounded terminal the voltage cancels (the participation is a ratio
   of two quadratic forms in one number), so mode SPR equals the unit-excitation participation;
   the script checks that and records the largest difference.
4. Bands per type, as ``grounded_square_pad_qubit_report.py`` reads them: band 0 is 0 to 0.5 µm from a gap edge
   (the banded faces' whole-surface rows less their 0.5 µm rows), band 1 0.5 to 1.0 µm, band 2 at
   least 1.0 µm, band 1+2 the 0.5 µm rows, and the whole surface of the type (every whole-surface
   row, side walls and unbanded faces included). Beside each, the Eigenmode reference's value at
   the same pass number on the same route (its table has bands 1 and 2), and its frequency.
5. The fitted L: the inductance that puts the pass's mode on the reference frequency, beside the
   10 nH rows (``fitted_inductance``); and one matched L for every run and pass, fitted once at
   pair A (run 04 pass 6 against the Route B reference's pass 6), with each pass's frequency
   difference from the reference at that L and whether it is within 1 MHz.
   With one grounded terminal the mode SPR does not depend on L.

Writes ``<GROUNDED_SQUARE_PAD_QUBIT_DATA_DIR>/<label>_mode_spr.csv`` (long, one row per pass, type and band, kind
``raw``); ``mode_spr_corrected.py`` adds the corrected rows in an environment with the corrected
SCGSim. Evidence only.

    python mode_spr.py --case-root <run 04, 05 or 06 case folder> --label run04 \
        --route B --match-case-root <run 04 case folder>
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
from common import DATA_DIR, PREPARE_RECORD_FILE
from run_identity import require_label_names_run, require_route
from scgsim.palace import inspect_run_trustworthiness, resolve_palace_result
from scnsim import CircuitPlan, CircuitRun, LinearModesSpec, components
from scnsim import units as u

RESULTS = DATA_DIR
REFERENCE_FILE = RESULTS / "simplepad_eigenmode_reference_per_pass.csv"
TERMINAL = "pad"
JUNCTION_INDUCTANCE_H = 10e-9  # the reference's lumped port, see the module docstring
JUNCTION_CAPACITANCE_F = 0.0  # the reference has no lumped C
JUNCTION_SOURCE = (
    "OrcaPen 596779e notebooks/SCGSimExamples/SurfaceBands/SimplePad/"
    "palace_eigenmode_bands_prepare_run.ipynb cell 7 (PORT_INDUCTANCE_H = 10e-9, no C); "
    "reference config LumpedPort L = 1e-08, no C"
)
KINDS = ("MA", "MS", "SA")
FEMTO = 1e-15
COLUMNS = (
    "run", "pass", "elements", "c_pad_pad_ff", "c_j_ff", "c_sigma_ff", "l_nh", "f_formula_ghz",
    "f_scnsim_ghz", "f_eig_ghz", "f_diff_vs_eig_percent", "l_fit_nh", "l_fit_minus_l_ph",
    "f_at_l_fit_ghz", "l_matched_nh", "f_at_l_matched_ghz", "df_at_l_matched_mhz", "within_1mhz",
    "mode_voltage_pad_v", "max_abs_diff_vs_unit_excitation", "interface", "band", "kind",
    "participation", "eig_participation",
)  # fmt: skip
# The one matched L: fitted once at pair A, ES run 04 (Route B) pass 6 against the Route B
# Eigenmode reference's pass 6, and used for every run and pass. "Within 1 MHz" is a comparison
# measure, recorded, not judged.
MATCH_LABEL = "run04"
MATCH_ROUTE = "B"
MATCH_PASS = 6
ONE_MHZ_IN_MHZ = 1.0


def main() -> None:
    """Every pass's mode and raw mode SPR, written to the run's CSV."""
    arguments = parse_arguments()
    prepared = json.loads((arguments.case_root / PREPARE_RECORD_FILE).read_text())
    require_label_names_run(arguments.label, prepared["run_id"])
    require_route(arguments.route, prepared["settings"]["route"], prepared["run_id"])
    run_dir = Path(prepared["run_dir"])
    resolved = resolve_palace_result(run_dir, expected_handoff_id=prepared["handoff_id"])
    reference = reference_rows(arguments.route)
    matched_h = matched_inductance_h(arguments.match_case_root)
    rows = []
    for snapshot in inspect_run_trustworthiness(run_dir).passes:
        iteration = snapshot.pass_number if snapshot.source.startswith("iteration") else None
        es = resolved.electrostatic_result(palace_iteration=iteration)
        rows += pass_rows(
            arguments.label, snapshot, es, reference.get(snapshot.pass_number), matched_h
        )
    path = RESULTS / f"{arguments.label}_mode_spr.csv"
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    print(f"{len(rows)} rows -> {path}")


def parse_arguments() -> argparse.Namespace:
    """The case folder, the label of the output file and the reference route."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--case-root", type=Path, required=True)
    parser.add_argument("--label", required=True)
    parser.add_argument("--route", choices=("A", "B"), required=True)
    parser.add_argument(
        "--match-case-root", type=Path, required=True, help="run 04's case folder, for pair A"
    )
    return parser.parse_args()


def matched_inductance_h(match_case_root: Path) -> float:
    """The L that puts pair A's mode on the reference: 1 / ((2π f_eig)² C_Σ) at run 04 pass 6."""
    prepared = json.loads((match_case_root / PREPARE_RECORD_FILE).read_text())
    # The fit is defined at pair A: refuse any other case as the match.
    require_label_names_run(MATCH_LABEL, prepared["run_id"])
    require_route(MATCH_ROUTE, prepared["settings"]["route"], prepared["run_id"])
    run_dir = Path(prepared["run_dir"])
    resolved = resolve_palace_result(run_dir, expected_handoff_id=prepared["handoff_id"])
    snapshot = next(
        s for s in inspect_run_trustworthiness(run_dir).passes if s.pass_number == MATCH_PASS
    )
    iteration = MATCH_PASS if snapshot.source.startswith("iteration") else None
    es = resolved.electrostatic_result(palace_iteration=iteration)
    c_sigma_f = float(es.capacitance.matrix_f(order=(TERMINAL,))[0, 0]) + JUNCTION_CAPACITANCE_F
    f_eig_hz = float(reference_rows(MATCH_ROUTE)[MATCH_PASS]["freq_ghz"]) * 1e9
    return 1 / ((2 * math.pi * f_eig_hz) ** 2 * c_sigma_f)


def pass_rows(
    label: str, snapshot: Any, es: Any, reference: dict[str, str] | None, matched_h: float
) -> list[dict[str, Any]]:
    """One pass: C_Σ, the mode, and the mode SPR of every type and band."""
    c_pad_pad_f = float(es.capacitance.matrix_f(order=(TERMINAL,))[0, 0])
    c_sigma_f = c_pad_pad_f + JUNCTION_CAPACITANCE_F
    f_formula_hz = 1 / (2 * math.pi * math.sqrt(JUNCTION_INDUCTANCE_H * c_sigma_f))
    f_mode_hz, v_pad = scnsim_mode(c_pad_pad_f, JUNCTION_INDUCTANCE_H)
    voltages = {TERMINAL: v_pad}
    f_eig_ghz = float(reference["freq_ghz"]) if reference else None
    fit = fitted_inductance(c_pad_pad_f, c_sigma_f, f_eig_ghz)
    f_matched_hz, _ = scnsim_mode(c_pad_pad_f, matched_h)
    df_mhz = None if f_eig_ghz is None else (f_matched_hz / 1e9 - f_eig_ghz) * 1000
    matched = {
        "l_matched_nh": matched_h * 1e9,
        "f_at_l_matched_ghz": f_matched_hz / 1e9,
        "df_at_l_matched_mhz": df_mhz,
        "within_1mhz": None if df_mhz is None else abs(df_mhz) <= ONE_MHZ_IN_MHZ,
    }
    # Mode SPR = region energy / (½ vᵀ C_tot v); SCGSim's participation is over ½ vᵀ C v.
    scale = c_pad_pad_f / c_sigma_f
    mode = bands(es, es.energies(voltages), scale)
    unit = bands(es, es.energies({TERMINAL: 1.0}), 1.0)
    largest = max(abs(mode[key] - unit[key]) for key in mode)
    common = {
        "run": label,
        "pass": snapshot.pass_number,
        "elements": snapshot.mesh_elements,
        "c_pad_pad_ff": c_pad_pad_f / FEMTO,
        "c_j_ff": JUNCTION_CAPACITANCE_F / FEMTO,
        "c_sigma_ff": c_sigma_f / FEMTO,
        "l_nh": JUNCTION_INDUCTANCE_H * 1e9,
        "f_formula_ghz": f_formula_hz / 1e9,
        "f_scnsim_ghz": f_mode_hz / 1e9,
        "f_eig_ghz": f_eig_ghz,
        "f_diff_vs_eig_percent": None
        if f_eig_ghz is None
        else 100 * (f_mode_hz / 1e9 - f_eig_ghz) / f_eig_ghz,
        **fit,
        **matched,
        "mode_voltage_pad_v": v_pad,
        "max_abs_diff_vs_unit_excitation": largest,
    }
    return [
        common
        | {
            "interface": kind,
            "band": band,
            "kind": "raw",
            "participation": mode[(kind, band)],
            "eig_participation": reference_value(reference, kind, band),
        }
        for (kind, band) in mode
    ]


def fitted_inductance(
    c_pad_pad_f: float, c_sigma_f: float, f_eig_ghz: float | None
) -> dict[str, float | None]:
    """The L that puts this pass's mode on the reference frequency, and SCNSim's frequency there.

    The 10 nH junction L can be adjusted to bring the mode close to the Eigenmode frequency. L_fit =
    1 / ((2π f_eig)² C_Σ), so the frequency at L_fit is f_eig by construction; SCNSim's mode at
    L_fit is written to show it. The 10 nH rows are unchanged. With one grounded terminal the
    mode SPR does not depend on L: SCNSim's mode voltage is fixed by vᵀ C v = 1 J alone, and the
    participation is Cp / C whatever the voltage.
    """
    if f_eig_ghz is None:
        return {"l_fit_nh": None, "l_fit_minus_l_ph": None, "f_at_l_fit_ghz": None}
    l_fit_h = 1 / ((2 * math.pi * f_eig_ghz * 1e9) ** 2 * c_sigma_f)
    f_fit_hz, _ = scnsim_mode(c_pad_pad_f, l_fit_h)
    return {
        "l_fit_nh": l_fit_h * 1e9,
        "l_fit_minus_l_ph": (l_fit_h - JUNCTION_INDUCTANCE_H) * 1e12,
        "f_at_l_fit_ghz": f_fit_hz / 1e9,
    }


def scnsim_mode(c_pad_pad_f: float, inductance_h: float) -> tuple[float, float]:
    """SCNSim's one mode of the pad's C and the junction's L: its frequency and the pad voltage."""
    plan = CircuitPlan(id="simplepad_junction")
    bus = plan.bus(id=TERMINAL)
    # SCNSim's capacitance_network needs at least two terminals; a one-terminal Maxwell matrix
    # referenced to ground is exactly one capacitor C_pad,pad from the pad to ground.
    maxwell = plan.add(components.capacitor(id="es_maxwell_c", capacitance=c_pad_pad_f * u.F))
    plan.branch(id="es_maxwell_c_branch", at=bus, elements=(maxwell,), end=plan.ground)
    junction = plan.add(components.inductor(id="junction", inductance=inductance_h * u.H))
    plan.branch(id="junction_branch", at=bus, elements=(junction,), end=plan.ground)
    run = CircuitRun(plan=plan, storage="memory")
    try:
        result = run.evaluate(run.original, LinearModesSpec())
    finally:
        run.close()
    frequencies = np.asarray(result.frequencies.to("Hz").magnitude, dtype=float)
    shapes = np.asarray(result.shapes.to("V").magnitude, dtype=float)
    if frequencies.size != 1:
        raise ValueError(f"expected one mode, SCNSim gave {frequencies.size}")
    return float(frequencies[0]), float(shapes[list(result.nodes).index(TERMINAL), 0])


def bands(es: Any, energies: Any, scale: float) -> dict[tuple[str, str], float]:
    """Per type: band 0, 1, 2, band 1+2 and the whole surface, each times ``scale``."""
    by_index = {region.index: region for region in es.regions}
    values = {}
    for kind in KINDS:
        rows = [
            region
            for region in es.regions
            if region.kind == "surface" and region.selection.interface_type == kind
        ]
        whole = [region for region in rows if region.selection.margin_um is None]
        inner = [region for region in rows if region.selection.margin_um == 0.5]
        outer = [region for region in rows if region.selection.margin_um == 1.0]

        def total(regions: list) -> float:
            return sum(energies.participation[region] for region in regions)

        banded = [by_index[region.selection.baseline_index] for region in inner]
        m05, m10 = total(inner), total(outer)
        values[(kind, "band0")] = scale * (total(banded) - m05)
        values[(kind, "band1")] = scale * (m05 - m10)
        values[(kind, "band2")] = scale * m10
        values[(kind, "band1+band2")] = scale * m05
        values[(kind, "whole_surface")] = scale * total(whole)
    return values


def reference_rows(route: str) -> dict[int, dict[str, str]]:
    """The Eigenmode reference's per-pass rows of one route, by pass number."""
    with REFERENCE_FILE.open() as handle:
        return {int(row["pass"]): row for row in csv.DictReader(handle) if row["route"] == route}


def reference_value(reference: dict[str, str] | None, kind: str, band: str) -> float | None:
    """The reference's band 1, band 2 or band 1+2 participation of one type, if it has one."""
    if reference is None:
        return None
    b1, b2 = float(reference[f"b1_{kind}"]), float(reference[f"b2_{kind}"])
    return {"band1": b1, "band2": b2, "band1+band2": b1 + b2}.get(band)


if __name__ == "__main__":
    main()
