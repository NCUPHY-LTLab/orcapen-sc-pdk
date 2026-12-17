"""Prepare the Grounded Square Pad Qubit Electrostatic runs 04, 05 and 06 (benchmark against Eigenmode).

The benchmark separates "Electrostatic as a method" from any particular chip geometry. Everything
is copied from the Grounded Square Pad Qubit Eigenmode reference, OrcaPen's ``notebooks/SCGSimExamples/SurfaceBands/
SimplePad/palace_eigenmode_bands_prepare_run.ipynb`` at OrcaPen 596779e (the path as it was then), run as a conforming-AMR
experiment (2026-11-26; per-pass values in ``simplepad_band_convergence_amr.csv``, rows "Route B
C-AMR" and "Route A C-AMR"):

- OrcaPen ``grounded_square_pad_qubit_coupon``: 200 µm pad, 20 µm gap, 1000 µm die, 2 µm junction sheet;
  single-die stack, 0.1 µm Al; vacuum padding (250, 250, 1000) µm; LiteratureCentral MA, MS, SA
  films with 0.5 and 1.0 µm margins;
- run 04, Route B: SCGSim's default ``FeatureRecipe``; run 05, Route A: ``FeatureRecipe(
  band_mesh_size_multiple=8, max_size_divisor=10)``; both Delaunay, geometry order 1;
- order 2, conforming AMR, UpdateFraction 0.35, AMR Tol 0.02, 10 passes on Route B and 20 on
  Route A, every pass kept; linear solver "Default" at 1e-6 and 2000 iterations.

Run 06 is run 04 with one change, ``band_mesh_size_multiple=1``: band edges sized at one band
width (rounded down SCGSim's ladder) instead of four, so that band 1 is resolved from the first
pass. It has no Eigenmode reference of its own and is compared with run 04 and the Route B
reference.

Only the solver changes: Electrostatic with the pad as the one terminal and the ground Net at 0 V
(the reference's 10 nH junction inductor has no Electrostatic counterpart and is left out). The
Eigenmode qubit mode is the pad against ground, so its voltage vector is the pad's unit excitation.
No convergence declaration: as in the reference, Palace stops at Tol 0.02 or the pass limit. No
field output; 32 MPI x 1 OpenMP, bound (launch.sh --bind); the Palace PR #1123 build (the
reference ran SCGSim 4c3edca, OrcaPen 596779e and Palace 0.18.1, 30 x 2).

Each stage's wall time is recorded (component, plan preparation, mesh, config, handoff).

    export GROUNDED_SQUARE_PAD_QUBIT_RUN_ROOT=<folder for the runs>
    export PALACE_EXECUTABLE=<path of the PR #1123 bin/palace>
    export PALACE_SETUP_COMMAND="source <path of that build's activate.sh>"   # optional
    python grounded_square_pad_qubit_es.py --run 04     # then 05, 06
"""

from __future__ import annotations

import argparse
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import NamedTuple

import gdsfactory as gf
from common import (
    MESH_INSPECTION_FILE,
    PREPARE_RECORD_FILE,
    RECIPE_DIR,
    RUN_FOLDER,
    executable_identity,
    palace_executable,
    palace_setup_command,
    plain_summary,
    run_root,
    sha256,
    write_json,
)
from mesh_inspection import inspect_mesh
from scgsim.geometry import GeometryPlan
from scgsim.meshing import DELAUNAY, FeatureRecipe, MesherOptions
from scgsim.palace import ElectrostaticSim

import orcapen_sc_pdk
from orcapen_sc_pdk import (
    get_interface_preset_records,
    get_material_records,
    validate_interface_preset_records,
)
from orcapen_sc_pdk.tech import get_single_die_layer_stack

REFERENCE = {
    "notebook": "orcapen-sc-pdk 596779e notebooks/SCGSimExamples/SurfaceBands/SimplePad/"
    "palace_eigenmode_bands_prepare_run.ipynb",
    "experiment": "OrcaPen conforming-AMR experiment of the Grounded Square Pad Qubit notebook (2026-11-26)",
    "per_pass_csv": "simplepad_band_convergence_amr.csv (rows 'Route B C-AMR' and 'Route A C-AMR')",
}

# --- Geometry, plan and films: the reference notebook's -----------------------------------------
PAD_SIDE_UM = 200.0
GAP_UM = 20.0
DIE_SIDE_UM = 1000.0
JUNCTION_WIDTH_UM = 2.0
VACUUM_PADDING_UM = (250.0, 250.0, 1000.0)
INSET_MARGINS_UM = (0.5, 1.0)
INTERFACE_KINDS = ("MA", "MS", "SA")


# --- Mesh and numerics: the reference's conforming-AMR experiment, per run ---------------------
class Run(NamedTuple):
    """One control run: its SCGSim route, case folder, initial-mesh recipe and Palace pass limit."""

    route: str
    case: str
    recipe: FeatureRecipe
    amr_max_passes: int


RUNS = {
    "04": Run("B", "simplepad-es-run04-route-b", FeatureRecipe(), 10),
    "05": Run(
        "A",
        "simplepad-es-run05-route-a",
        FeatureRecipe(band_mesh_size_multiple=8.0, max_size_divisor=10.0),
        20,
    ),
    "06": Run(
        "B",
        "simplepad-es-run06-route-b-band-multiple-1",
        FeatureRecipe(band_mesh_size_multiple=1.0),
        10,
    ),
}
MESHER = MesherOptions(algorithm_3d=DELAUNAY, geometry_order=1, high_order_optimize=True)
# 32 MPI x 1 OpenMP, started with launch.sh --bind (one physical core per rank). The layout suits
# the machine these runs used; time pass 1 under a few bound layouts before reusing it elsewhere.
RESOURCES = {"processes": 32, "threads": 1, "command_style": "wrapper"}
FEM_ORDER = 2
AMR_TOLERANCE = 0.02
AMR_UPDATE_FRACTION = 0.35
LINEAR_TOLERANCE = 1e-6
LINEAR_MAX_ITERATIONS = 2000


def main() -> None:
    """Build, mesh, write the config and handoff of one run, timing each stage, and record."""
    run = RUNS[parse_arguments().run]
    case_root = run_root() / run.case
    if case_root.exists():
        raise FileExistsError(f"{case_root} exists; choose a new case root.")
    case_root.mkdir(parents=True)
    stages: dict[str, float] = {}
    started = time.perf_counter()
    component = build_component()
    stages["component_s"] = time.perf_counter() - started
    plan = build_plan(component)
    sim = ElectrostaticSim()
    sim.set_route(run.route)
    mark = time.perf_counter()
    sim.set_plan(plan.prepare())
    stages["plan_prepare_s"] = time.perf_counter() - mark
    configure(sim, case_root / RUN_FOLDER, run)
    mark = time.perf_counter()
    sim.mesh()
    stages["mesh_s"] = time.perf_counter() - mark
    mark = time.perf_counter()
    sim.write_config()
    stages["config_s"] = time.perf_counter() - mark
    mark = time.perf_counter()
    handoff = sim.prepare_handoff(
        profile="direct-local",
        executable=palace_executable(),
        resources=RESOURCES,
        setup_commands=(palace_setup_command(),) if palace_setup_command() else (),
    )
    stages["handoff_s"] = time.perf_counter() - mark
    inspection = inspect_mesh(Path(handoff.run_dir), handoff.handoff_id)
    write_json(case_root / MESH_INSPECTION_FILE, inspection)
    write_json(case_root / PREPARE_RECORD_FILE, record(case_root, handoff, sim, run, stages))
    print({"run_dir": str(handoff.run_dir), "handoff_id": handoff.handoff_id, **stages})


def parse_arguments() -> argparse.Namespace:
    """The run: 04, 05 or 06."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--run", choices=tuple(RUNS), required=True)
    return parser.parse_args()


def build_component() -> gf.Component:
    """The reference's ``grounded_square_pad_qubit_coupon``, under the OrcaPen PDK."""
    orcapen_sc_pdk.activate()
    gf.clear_cache()
    return gf.get_component(
        "grounded_square_pad_qubit_coupon",
        pad_side_um=PAD_SIDE_UM,
        gap_um=GAP_UM,
        die_side_um=DIE_SIDE_UM,
        junction_width_um=JUNCTION_WIDTH_UM,
    )


def build_plan(component: gf.Component) -> GeometryPlan:
    """The reference's plan: single-die stack, pad and ground Nets, vacuum, banded films."""
    plan = GeometryPlan(
        component=component,
        root_id="chip",
        layer_stack=get_single_die_layer_stack(),
        material_records=get_material_records(),
        coupon_padding_um=0.0,
    )
    plan.set_nets({"pad": ("chip/PAD",), "ground": ("chip/GROUND",)})
    plan.set_vacuum_region(padding=VACUUM_PADDING_UM)
    records = validate_interface_preset_records(get_interface_preset_records())
    plan.set_surface_epr(
        {
            kind: {
                "thickness": records[f"LiteratureCentral_{kind}"]["thickness"],
                "permittivity": records[f"LiteratureCentral_{kind}"]["permittivity"],
                "loss_tangent": records[f"LiteratureCentral_{kind}"]["loss_tangent"],
                "source": records[f"LiteratureCentral_{kind}"]["source"],
                "preset": f"LiteratureCentral_{kind}",
                "inset_margins_um": INSET_MARGINS_UM,
            }
            for kind in INTERFACE_KINDS
        }
    )
    return plan


def configure(sim: ElectrostaticSim, run_dir: Path, run: Run) -> None:
    """The pad as terminal, ground at 0 V, no fields; the reference's mesh and AMR."""
    sim.set_output_dir(run_dir)
    sim.add_terminal("pad", net_id="pad")
    sim.add_ground(net_id="ground")
    sim.set_electrostatic(
        save_fields=0, unassigned_conductor_policy="error", exterior_boundary_policy="none"
    )
    sim.set_mesh(recipe=run.recipe, mesher=MESHER)
    sim.set_numerical(
        order=FEM_ORDER,
        tolerance=LINEAR_TOLERANCE,
        max_iterations=LINEAR_MAX_ITERATIONS,
        solver_type="Default",
        preconditioner="Default",
        device="CPU",
        amr_max_passes=run.amr_max_passes,
        amr_tolerance=AMR_TOLERANCE,
        amr_update_fraction=AMR_UPDATE_FRACTION,
        amr_nonconformal=False,
        save_adapt_iterations=True,
        output_paraview=False,
        output_grid_function=False,
    )


def record(case_root: Path, handoff, sim: ElectrostaticSim, run: Run, stages: dict) -> dict:
    """What was prepared, how long each stage took, and what it copies from the reference."""
    run_dir = Path(handoff.run_dir)
    return {
        "run_id": case_root.name,
        "case_root": str(case_root),
        "run_dir": str(run_dir),
        "handoff_id": handoff.handoff_id,
        "script_path": str(handoff.script_path),
        "prepared_utc": datetime.now(UTC).isoformat(),
        "stage_wall_s": stages,
        "prepare_wall_s": sum(stages.values()),
        "mesh_sha256": sha256(run_dir / "palace.msh"),
        "config_sha256": sha256(run_dir / "config.json"),
        "mesh_summary": plain_summary(sim.mesh_summary()),
        "recipe_sha256": {path.name: sha256(path) for path in sorted(RECIPE_DIR.glob("*.py"))},
        "reference": REFERENCE,
        "settings": {
            "route": run.route,
            "terminals": ["pad"],
            "ground": "ground",
            "vacuum_padding_um": VACUUM_PADDING_UM,
            "inset_margins_um": INSET_MARGINS_UM,
            "mesh_recipe": repr(run.recipe),
            "mesher": repr(MESHER),
            "fem_order": FEM_ORDER,
            "linear_tolerance": LINEAR_TOLERANCE,
            "linear_max_iterations": LINEAR_MAX_ITERATIONS,
            "amr_max_passes": run.amr_max_passes,
            "amr_tolerance": AMR_TOLERANCE,
            "amr_update_fraction": AMR_UPDATE_FRACTION,
            "amr_nonconformal": False,
            "convergence_declaration": None,
            "save_fields": 0,
            "output_paraview": False,
            "resources": RESOURCES,
        },
        "executable": executable_identity(),
        "launch": f"nohup {RECIPE_DIR / 'launch.sh'} {run_dir} > /dev/null 2>&1 &",
    }


if __name__ == "__main__":
    main()
