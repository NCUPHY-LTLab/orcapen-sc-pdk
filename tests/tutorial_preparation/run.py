"""Prepare selected simulation tutorials through handoff, without any solver.

Each generated notebook runs its code cells in order up to its handoff cell and
stops there. Cells that start AEDT, Palace or any other solver sit after that
cell and never run. The check fails when a cell raises or an expected handoff
file is missing.

Usage: python tests/tutorial_preparation/run.py [CASE ...]   (default: all cases)
"""

import json
import os
import re
import sys
import tempfile
import time
import traceback
from importlib.metadata import version
from pathlib import Path

os.environ.setdefault("MPLBACKEND", "Agg")
# The Palace handoff cells record the wrapper path in the generated script. Preparation
# neither opens nor runs it; /bin/true only names an executable file that exists.
os.environ.setdefault("PALACE_EXECUTABLE", "/bin/true")

REPO = Path(__file__).resolve().parents[2]
EXAMPLES = REPO / "notebooks" / "SCGSimExamples" / "ComponentSimulation"

# case -> (notebook, id of the handoff cell where preparation ends)
# The Q2D notebook (CrossSectionSimulation) is not in this list yet, see orcapen-sc-pdk#66.
CASES = {
    "grounded-square-pad-qubit-hfss-eigenmode": (
        "GroundedSquarePadQubit/aedt_hfss_eigenmode_prepare.ipynb",
        "hem-prepare-handoff",
    ),
    "cpw-finite-ground-hfss-eigenmode": (
        "CpwFiniteGround/aedt_hfss_eigenmode.ipynb",
        "hfss-eigenmode-10",
    ),
    "grounded-square-pad-qubit-q3d": ("GroundedSquarePadQubit/aedt_q3d.ipynb", "q3d-handoff"),
    "grounded-circular-pad-qubit-palace-eigenmode": (
        "GroundedCircularPadQubit/palace_eigenmode.ipynb",
        "cpe-handoff",
    ),
    "grounded-square-pad-qubit-palace-eigenmode": (
        "GroundedSquarePadQubit/palace_eigenmode.ipynb",
        "pem-handoff",
    ),
    "cpw-finite-ground-palace-eigenmode": (
        "CpwFiniteGround/palace_eigenmode.ipynb",
        "fcpe-handoff",
    ),
}
# Every handoff has a script and metadata. AEDT handoffs also carry spec, manifest and archive;
# Palace handoffs carry the Gmsh mesh and solver config that the notebook built before it.
HANDOFF_FILES = (
    "script_path",
    "spec_path",
    "metadata_path",
    "run_metadata_path",
    "manifest_path",
    "archive_path",
)
PALACE_INPUTS = ("palace.msh", "config.json")
ACTION_LINE = re.compile(r'^WORKFLOW_ACTION = "[A-Za-z_]+"', re.MULTILINE)


def prepare(case: str) -> dict:
    relative_path, last_cell_id = CASES[case]
    notebook = json.loads((EXAMPLES / relative_path).read_text(encoding="utf-8"))
    cells = [cell for cell in notebook["cells"] if cell["cell_type"] == "code"]
    ids = [cell["id"] for cell in cells]
    assert last_cell_id in ids, f"{relative_path} has no handoff cell {last_cell_id}"

    namespace = {"__name__": "__main__"}
    for cell in cells[: ids.index(last_cell_id) + 1]:
        source = ACTION_LINE.sub('WORKFLOW_ACTION = "prepare_handoff"', "".join(cell["source"]))
        exec(compile(source, f"{relative_path}:{cell['id']}", "exec"), namespace)

    handoff = namespace.get("HANDOFF") or namespace.get("handoff")
    assert handoff is not None, f"{relative_path} produced no handoff"
    files = {name: Path(getattr(handoff, name)) for name in HANDOFF_FILES if hasattr(handoff, name)}
    assert files.get("script_path") and files.get("metadata_path"), (
        "handoff lacks script or metadata"
    )
    if "palace" in relative_path:
        files.update({name: Path(handoff.run_dir) / name for name in PALACE_INPUTS})
    else:
        assert files.get("spec_path"), "AEDT handoff lacks its spec"
    missing = [name for name, path in files.items() if not path.exists()]
    assert not missing, f"handoff files not written: {missing}"
    return {"files": sorted(path.name for path in files.values())}


def main(arguments: list[str]) -> int:
    cases = arguments or list(CASES)
    unknown = [case for case in cases if case not in CASES]
    if unknown:
        print(f"Unknown case {unknown}; choose from {sorted(CASES)}")
        return 2
    print(f"scgsim {version('scgsim')}  orcapen-sc-pdk {version('orcapen-sc-pdk')}")
    failures = []
    for case in cases:
        started = time.monotonic()
        # Notebooks write under the current directory; keep that out of the checkout.
        with tempfile.TemporaryDirectory() as work:
            os.chdir(work)
            try:
                result = prepare(case)
            except Exception:
                traceback.print_exc()
                failures.append(case)
                print(f"FAIL {case}: {CASES[case][0]} ({time.monotonic() - started:.0f} s)")
            else:
                print(
                    f"OK   {case}: {CASES[case][0]} stopped after cell {CASES[case][1]}; "
                    f"handoff files {result['files']} ({time.monotonic() - started:.0f} s)"
                )
    print(f"{len(cases) - len(failures)} of {len(cases)} tutorials prepared through handoff")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
