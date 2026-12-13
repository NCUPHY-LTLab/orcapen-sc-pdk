"""The 2Q Eigenmode notebook takes its qubit capacitances only from a record of its own geometry.

The Electrostatic notebook writes C_Σ1 and C_Σ2 to `qubit_capacitance.json` with the geometry
of its run: the component's name, its settings and the SHA-256 of the GDS SCGSim exported. The
Eigenmode notebook's `dc-em-inductances` cell solves L2 from that record, and refuses a record of
another geometry, such as one left from another bus length in a sweep (PR #140). The test runs
the generated notebook's cells up to that one, with no mesh and no solver. The capacitances in
the records are test inputs, not simulation results.
"""

import json
import math
from pathlib import Path

import gdsfactory as gf
import pytest

# The notebook imports SCGSim, which is in the `palace-notebooks` group; the simulation-drc job
# installs it and runs this file.
pytest.importorskip("scgsim", reason="needs the palace-notebooks dependency group")

NOTEBOOK = (
    Path(__file__).parents[1]
    / "notebooks/SCGSimExamples/ComponentSimulation/FloatingPadDirectCoupling"
    / "palace_eigenmode.ipynb"
)
CELLS_UP_TO_THE_INDUCTANCES = (
    "dc-em-imports",
    "dc-em-component",
    "dc-em-surface-epr",
    "dc-em-inductances",
)
C_SIGMA_F = 50e-15  # a test input near the Issue's estimate


def code_cells() -> dict[str, str]:
    notebook = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    return {
        cell["id"]: "".join(cell["source"])
        for cell in notebook["cells"]
        if cell["cell_type"] == "code"
    }


def geometry(component: gf.Component, gds_sha256: str) -> dict:
    """A record's geometry, as the Electrostatic notebook writes it."""
    return {
        "component": component.name,
        "settings": json.loads(json.dumps(dict(component.settings))),
        "gds_sha256": gds_sha256,
    }


@pytest.fixture(autouse=True)
def keep_the_session_cells(monkeypatch) -> None:
    """The component cell clears GDSFactory's cache, which would destroy cells other test
    modules built at collection; here it builds into the cache instead."""
    monkeypatch.setattr(gf, "clear_cache", lambda *args, **kwargs: None)


def run_until_inductances(record: Path, write_record) -> dict:
    """Run the notebook's cells up to the inductances, with `write_record(namespace)` first."""
    cells = code_cells()
    namespace = {"__name__": "__main__"}
    for cell_id in CELLS_UP_TO_THE_INDUCTANCES:
        if cell_id == "dc-em-inductances":
            namespace["QUBIT_CAPACITANCE_RECORD"] = record
            write_record(namespace)
        exec(compile(cells[cell_id], f"{NOTEBOOK.name}:{cell_id}", "exec"), namespace)
    return namespace


def record_writer(record: Path, geometry_of):
    def write(namespace: dict) -> None:
        record.write_text(
            json.dumps(
                {
                    "geometry": geometry_of(namespace),
                    "c_sigma1_f": C_SIGMA_F,
                    "c_sigma2_f": C_SIGMA_F,
                    "c_coupling_f": 1e-16,
                }
            ),
            encoding="utf-8",
        )

    return write


def test_a_record_of_the_built_geometry_gives_l2(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    record = tmp_path / "qubit_capacitance.json"

    def same_geometry(namespace):
        return geometry(namespace["component"], namespace["plan"].prepare().gds_sha256)

    namespace = run_until_inductances(record, record_writer(record, same_geometry))

    # Q2 sits k·|α_1| below Q1, so with equal C_Σ its inductance is the larger.
    l1, l2, k = namespace["L1_H"], namespace["L2_H"], namespace["DETUNING_IN_ANHARMONICITIES"]
    charging_hz = namespace["charging_hz"](C_SIGMA_F)
    f01 = namespace["f01_hz"]
    assert l2 > l1
    assert f01(l1, C_SIGMA_F) - f01(l2, C_SIGMA_F) == pytest.approx(k * charging_hz)
    assert math.isclose(l2, 10.865e-9, rel_tol=1e-3)  # the Issue's estimate at 50 fF and k = 0.75


def test_a_record_of_another_bus_length_is_refused_by_name(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    record = tmp_path / "qubit_capacitance.json"

    def other_bus_length(namespace):
        other = gf.get_component(
            "direct_coupled_floating_pads_coupon",
            bus_length_um=namespace["BUS_LENGTH_UM"] + 2.0,
        )
        return geometry(other, "not checked: the settings differ first")

    with pytest.raises(ValueError, match="settings that differ: .*'bus_length_um'"):
        run_until_inductances(record, record_writer(record, other_bus_length))


def test_a_record_with_the_same_settings_and_another_gds_is_refused(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    record = tmp_path / "qubit_capacitance.json"

    def other_gds(namespace):
        return geometry(namespace["component"], "0" * 64)

    with pytest.raises(ValueError, match="has the settings built here but another GDS"):
        run_until_inductances(record, record_writer(record, other_gds))


def test_without_a_record_the_notebook_asks_for_the_electrostatic_run(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.chdir(tmp_path)
    with pytest.raises(FileNotFoundError, match="run the Electrostatic notebook first"):
        run_until_inductances(tmp_path / "missing.json", lambda namespace: None)
