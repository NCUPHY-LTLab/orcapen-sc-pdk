"""The pre-#143 cell names are gone; the qubit names replace them one for one."""

import re
import subprocess
from pathlib import Path

import pytest

import orcapen_sc_pdk.cells as pdk_cells
from orcapen_sc_pdk.pdk import PDK

RENAMES = {
    "square_pad_capacitor": "grounded_square_pad_qubit_coupon",
    "circular_pad_capacitor": "grounded_circular_pad_qubit_coupon",
    "floating_square_pad_pair": "floating_square_pad_qubit",
    "floating_pad_coupon": "floating_square_pad_qubit_coupon",
    "direct_coupled_floating_pads_coupon": "bus_coupled_floating_qubits_coupon",
}


@pytest.mark.parametrize(("old", "new"), RENAMES.items())
def test_old_name_is_removed_and_new_name_is_registered(old: str, new: str) -> None:
    assert old not in PDK.cells
    assert not hasattr(pdk_cells, old)
    assert old not in pdk_cells.__all__
    assert new in PDK.cells
    assert new in pdk_cells.__all__


ROOT = Path(__file__).resolve().parents[1]
NEW_PATH_NAMES = (
    "GroundedSquarePadQubit",
    "GroundedCircularPadQubit",
    "FloatingSquarePadQubit",
    "BusCoupledFloatingQubits",
    "grounded_pad_qubit_coupon.py",
    "floating_qubit_coupon.py",
    "floating_square_pad_qubit.py",
)
PINNED_URL = re.compile(r"github\.com/[^\s)\"']+/(?:blob|tree)/[0-9a-f]{40}/[^\s)\"']*")
BENCHMARK_SCRIPTS = (
    ROOT / "notebooks/ComponentSimulation/GroundedSquarePadQubit/electrostatic_benchmark/scripts"
)


def _tracked_text_files() -> list[Path]:
    names = (
        subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True)
        .stdout.decode()
        .split("\0")
    )
    suffixes = {".md", ".qmd", ".py", ".yml", ".yaml", ".toml"}
    return [ROOT / n for n in names if n and Path(n).suffix in suffixes and (ROOT / n).is_file()]


def test_permalinks_keep_the_path_that_existed_at_their_commit() -> None:
    for path in _tracked_text_files():
        if path == Path(__file__):
            continue
        for url in PINNED_URL.findall(path.read_text(encoding="utf-8")):
            renamed = [name for name in NEW_PATH_NAMES if name in url]
            assert not renamed, f"{path.relative_to(ROOT)}: {url} uses {renamed}"


@pytest.mark.parametrize(
    ("script", "commit"),
    [("grounded_square_pad_qubit_es.py", "596779e"), ("mode_spr.py", "596779e")],
)
def test_references_bound_to_a_commit_name_the_notebook_path_of_that_commit(
    script: str, commit: str
) -> None:
    text = (BENCHMARK_SCRIPTS / script).read_text(encoding="utf-8")
    bound = re.findall(rf"{commit}\s+notebooks/SCGSimExamples/SurfaceBands/(\w+)/", text)
    assert bound == ["SimplePad"]
