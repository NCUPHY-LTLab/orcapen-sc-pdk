"""Cell modules end in the same `__main__` block, and it runs on its own.

After its imports the block sets `RUN_SIMULATION_DRC = False`, activates the
PDK, builds the module's main cell into `component`, shows it, and runs
`check_simulation_drc` only when the switch is on. Each block runs in a fresh
Python process, as a direct run of the file does, so nothing activates the PDK
for it. With SCGSim installed, the component the block built also passes the
check, so turning the switch on passes too.
"""

import ast
import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

# The modules that end in the fixed block so far; Issue #100 extends this to every cell module.
CELL_MODULES = (
    "orcapen_sc_pdk.cells.simulation.scgsim.cpw_coupons",
    "orcapen_sc_pdk.cells.simulation.scgsim.simple_pad",
    "orcapen_sc_pdk.cells.simulation.scgsim.spline_strip",
    "orcapen_sc_pdk.cells.simulation.scgsim.test_components",
    "orcapen_sc_pdk.cells.simulation.small_airbridge_chip",
)
# The block, statement by statement; the build is the one line that differs by module.
FIXED_BLOCK = [
    "from orcapen_sc_pdk.checks import check_simulation_drc",
    "from orcapen_sc_pdk.pdk import activate",
    "from orcapen_sc_pdk.preview import show",
    "RUN_SIMULATION_DRC = False",
    "activate()",
    "component = <build>",
    "show(component)",
    "if RUN_SIMULATION_DRC:\n    check_simulation_drc(component)",
]
# Runs a module file as `__main__`, with show() recording the component instead of
# opening a viewer, then checks that component when asked. Importing the preview
# builds the PDK but does not activate it, so the block must activate it itself.
RUN_MAIN_BLOCK = """
import runpy
import sys

import orcapen_sc_pdk.preview

shown = []
orcapen_sc_pdk.preview.show = shown.append
namespace = runpy.run_path(sys.argv[1], run_name="__main__")
assert shown == [namespace["component"]]
if sys.argv[2] == "check":
    from orcapen_sc_pdk.checks import check_simulation_drc

    reports = check_simulation_drc(namespace["component"])
    assert [report.passed for report in reports] == [True, True]
"""


def module_path(module_name: str) -> Path:
    """The file the module is loaded from."""
    return Path(importlib.util.find_spec(module_name).origin)


def main_block(module_name: str) -> list[ast.stmt]:
    """The statements of the module's `if __name__ == "__main__":` block."""
    blocks = [
        node.body
        for node in ast.parse(module_path(module_name).read_text(encoding="utf-8")).body
        if isinstance(node, ast.If) and ast.unparse(node.test) == "__name__ == '__main__'"
    ]
    assert len(blocks) == 1, f"{module_name} has {len(blocks)} __main__ blocks"
    return blocks[0]


def run_main_block(module_name: str, mode: str, cwd: Path) -> subprocess.CompletedProcess:
    """Run the module's block in a fresh process; `mode` is "preview" or "check"."""
    return subprocess.run(
        [sys.executable, "-c", RUN_MAIN_BLOCK, str(module_path(module_name)), mode],
        capture_output=True,
        text=True,
        cwd=cwd,
        check=False,
    )


@pytest.mark.parametrize("module_name", CELL_MODULES)
def test_main_block_has_the_fixed_form(module_name: str) -> None:
    statements = main_block(module_name)
    builds = [
        statement
        for statement in statements
        if isinstance(statement, ast.Assign) and ast.unparse(statement.targets[0]) == "component"
    ]
    assert len(builds) == 1, "the block builds `component` once"
    written = [
        "component = <build>" if statement is builds[0] else ast.unparse(statement)
        for statement in statements
    ]
    assert written == FIXED_BLOCK


@pytest.mark.parametrize("module_name", CELL_MODULES)
def test_main_block_previews_in_a_fresh_process(module_name: str, tmp_path: Path) -> None:
    """Regression: a direct run built the cell before anything activated the PDK."""
    run = run_main_block(module_name, "preview", tmp_path)
    assert run.returncode == 0, run.stderr


@pytest.mark.parametrize("module_name", CELL_MODULES)
def test_main_block_build_passes_simulation_drc(module_name: str, tmp_path: Path) -> None:
    # SCGSim is in the `palace-notebooks` group; the simulation-drc job installs it.
    pytest.importorskip("scgsim", reason="needs the palace-notebooks dependency group")
    run = run_main_block(module_name, "check", tmp_path)
    assert run.returncode == 0, run.stderr
