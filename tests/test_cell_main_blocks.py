"""Cell modules end in the same `__main__` block, and the build it checks passes.

After its imports the block sets `RUN_SIMULATION_DRC = False`, builds the
module's main cell into `component`, shows it, and runs `check_simulation_drc`
only when the switch is on. With SCGSim installed, the build each block makes
passes the check, so turning the switch on passes too.
"""

import ast
import importlib.util
from pathlib import Path

import pytest

from orcapen_sc_pdk.checks import check_simulation_drc
from orcapen_sc_pdk.pdk import PDK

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
    "from orcapen_sc_pdk.preview import show",
    "RUN_SIMULATION_DRC = False",
    "component = <build>",
    "show(component)",
    "if RUN_SIMULATION_DRC:\n    check_simulation_drc(component)",
]


def main_block(module_name: str) -> list[ast.stmt]:
    """The statements of the module's `if __name__ == "__main__":` block."""
    source = Path(importlib.util.find_spec(module_name).origin).read_text(encoding="utf-8")
    blocks = [
        node.body
        for node in ast.parse(source).body
        if isinstance(node, ast.If) and ast.unparse(node.test) == "__name__ == '__main__'"
    ]
    assert len(blocks) == 1, f"{module_name} has {len(blocks)} __main__ blocks"
    return blocks[0]


def build_of(statements: list[ast.stmt]) -> ast.Assign:
    """The block's assignment to `component`."""
    builds = [
        statement
        for statement in statements
        if isinstance(statement, ast.Assign) and ast.unparse(statement.targets[0]) == "component"
    ]
    assert len(builds) == 1, "the block builds `component` once"
    return builds[0]


@pytest.mark.parametrize("module_name", CELL_MODULES)
def test_main_block_has_the_fixed_form(module_name: str) -> None:
    statements = main_block(module_name)
    build = build_of(statements)
    written = [
        "component = <build>" if statement is build else ast.unparse(statement)
        for statement in statements
    ]
    assert written == FIXED_BLOCK


@pytest.mark.parametrize("module_name", CELL_MODULES)
def test_main_block_build_passes_simulation_drc(module_name: str) -> None:
    # SCGSim is in the `palace-notebooks` group; the simulation-drc job installs it.
    pytest.importorskip("scgsim", reason="needs the palace-notebooks dependency group")
    PDK.activate()
    module = importlib.import_module(module_name)
    build = build_of(main_block(module_name))
    # Evaluate the block's own build, so this checks what the switch would check.
    component = eval(ast.unparse(build.value), vars(module))

    reports = check_simulation_drc(component)

    assert [report.passed for report in reports] == [True, True]
