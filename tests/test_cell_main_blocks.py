"""Every cell module ends in the fixed `__main__` block, and it runs on its own.

A cell module is a module under `orcapen_sc_pdk/cells/` that defines a
`@gf.cell`; the test finds them itself, so a new module is held to the block
from its first commit. After its imports the block activates the PDK, builds
the module's main cell into `component` and shows it. When that cell declares
`component_semantics`, the block also sets `RUN_SIMULATION_DRC = False` and
runs `check_simulation_drc` only when the switch is on; a layout-only cell has
nothing to check, so its block leaves the check out (H5). Each block runs in a
fresh Python process, as a direct run of the file does, so nothing activates
the PDK for it. With SCGSim installed, the component a block with the switch
built also passes the check, so turning the switch on passes too.
"""

import ast
import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

PACKAGE = Path(importlib.util.find_spec("orcapen_sc_pdk").origin).parent
# Modules whose block is not the fixed one yet, by the Issue #100 PR that converts
# them. A PR deletes the lines of the modules it converts and leaves the headings:
# git reports a conflict when two branches delete adjacent lines, and the headings
# keep the groups of parallel PRs apart.
NOT_YET_CONVERTED = (
    # Exemplar 1: disk_flip_chip_qubit (#65)
    "orcapen_sc_pdk.cells.layout.disk_qubit",
    # Exemplar 2: interdigital_capacitor
    "orcapen_sc_pdk.cells.layout.capacitor",
    # A. Leaf cells
    "orcapen_sc_pdk.cells.layout.airbridge",
    "orcapen_sc_pdk.cells.layout.dicing",
    "orcapen_sc_pdk.cells.layout.indium",
    "orcapen_sc_pdk.cells.layout.junction",
    "orcapen_sc_pdk.cells.layout.martinis",
    "orcapen_sc_pdk.cells.layout.taper",
    # B. Primitives
    "orcapen_sc_pdk.cells.layout.primitives",
    # C. CPW
    "orcapen_sc_pdk.cells.layout.cpw",
    # D. Resonators
    "orcapen_sc_pdk.cells.layout.resonator",
    "orcapen_sc_pdk.cells.layout.resonator_hanger",
    "orcapen_sc_pdk.cells.layout.resonator_meander",
    # E. Qubit
    "orcapen_sc_pdk.cells.layout.qubit",
    # F. Purcell
    "orcapen_sc_pdk.cells.layout.purcell",
    # Simulation cells outside the #69 groups
    "orcapen_sc_pdk.cells.simulation.resonator_with_indium_bumps",
    "orcapen_sc_pdk.cells.simulation.scgsim.tsv",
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
# The block of a cell without component_semantics: the fixed block without the check.
SHOW_ONLY_BLOCK = [
    "from orcapen_sc_pdk.pdk import activate",
    "from orcapen_sc_pdk.preview import show",
    "activate()",
    "component = <build>",
    "show(component)",
]
# Runs a module file as `__main__`, with show() recording the component instead of
# opening a viewer, then checks that component when asked. Importing the preview
# builds the PDK but does not activate it, so the block must activate it itself.
# The switch is in the block exactly when the cell declares semantics to check.
RUN_MAIN_BLOCK = """
import runpy
import sys

import orcapen_sc_pdk.preview

shown = []
orcapen_sc_pdk.preview.show = shown.append
namespace = runpy.run_path(sys.argv[1], run_name="__main__")
component = namespace["component"]
assert shown == [component]
declares_semantics = "component_semantics" in component.info
assert ("RUN_SIMULATION_DRC" in namespace) == declares_semantics, (
    f"{component.name}: component_semantics declared: {declares_semantics}; "
    "the block has the Simulation DRC switch exactly when the cell declares them"
)
if sys.argv[2] == "check":
    from orcapen_sc_pdk.checks import check_simulation_drc

    reports = check_simulation_drc(component)
    assert [report.passed for report in reports] == [True, True]
"""


def dotted_name(path: Path) -> str:
    """The dotted name of a module file inside the package."""
    parts = path.relative_to(PACKAGE.parent).with_suffix("").parts
    return ".".join(parts[:-1] if parts[-1] == "__init__" else parts)


def defines_a_cell(path: Path) -> bool:
    """Whether the file defines a function decorated with `@gf.cell` or `@gf.cell(...)`."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return any(
        ast.unparse(decorator.func if isinstance(decorator, ast.Call) else decorator) == "gf.cell"
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef)
        for decorator in node.decorator_list
    )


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


def has_the_switch(module_name: str) -> bool:
    """Whether the module sets the Simulation DRC switch; the form test checks where."""
    tree = ast.parse(module_path(module_name).read_text(encoding="utf-8"))
    return any(ast.unparse(node) == "RUN_SIMULATION_DRC = False" for node in ast.walk(tree))


def run_main_block(module_name: str, mode: str, cwd: Path) -> subprocess.CompletedProcess:
    """Run the module's block in a fresh process; `mode` is "preview" or "check"."""
    return subprocess.run(
        [sys.executable, "-c", RUN_MAIN_BLOCK, str(module_path(module_name)), mode],
        capture_output=True,
        text=True,
        cwd=cwd,
        check=False,
    )


CELL_MODULES = tuple(
    sorted(dotted_name(path) for path in (PACKAGE / "cells").rglob("*.py") if defines_a_cell(path))
)
CONVERTED_MODULES = tuple(name for name in CELL_MODULES if name not in NOT_YET_CONVERTED)
CHECKED_MODULES = tuple(name for name in CONVERTED_MODULES if has_the_switch(name))


def test_not_yet_converted_names_only_cell_modules() -> None:
    assert len(set(NOT_YET_CONVERTED)) == len(NOT_YET_CONVERTED)
    assert set(NOT_YET_CONVERTED) <= set(CELL_MODULES)


@pytest.mark.parametrize(
    "module_name",
    [
        pytest.param(
            name,
            marks=pytest.mark.xfail(
                name in NOT_YET_CONVERTED,
                reason="not converted yet; the PR that converts it deletes it from the list",
                strict=True,
            ),
        )
        for name in CELL_MODULES
    ],
)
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
    assert written in (FIXED_BLOCK, SHOW_ONLY_BLOCK)


@pytest.mark.parametrize("module_name", CONVERTED_MODULES)
def test_main_block_previews_in_a_fresh_process(module_name: str, tmp_path: Path) -> None:
    """Regression: a direct run built the cell before anything activated the PDK."""
    run = run_main_block(module_name, "preview", tmp_path)
    assert run.returncode == 0, run.stderr


@pytest.mark.parametrize("module_name", CHECKED_MODULES)
def test_main_block_build_passes_simulation_drc(module_name: str, tmp_path: Path) -> None:
    # SCGSim is in the `palace-notebooks` group; the simulation-drc job installs it.
    pytest.importorskip("scgsim", reason="needs the palace-notebooks dependency group")
    run = run_main_block(module_name, "check", tmp_path)
    assert run.returncode == 0, run.stderr
