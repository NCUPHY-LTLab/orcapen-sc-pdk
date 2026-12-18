"""The study's case: which coupon, the plan, and the settings both solvers share (Issue #144).

Electrostatic (ES) and Eigenmode solve the same plan, built here once for both: an OrcaPen
coupon at its default parameters, the single-die stack, LiteratureCentral MA/MS/SA films with
inset bands at 0.5 and 1.0 µm, Route B, SCGSim's default ``FeatureRecipe``, and the junction
sheet declared as a ``LumpedElement`` with an inductance. Both use conforming AMR with update
fraction (θ) 0.35, tolerance 0.02 and at most 10 refinements, FEM order 2, a linear-solver
tolerance of 1e-6, and no field output. Because nothing in the mesh depends on the problem or on
the inductance value (SCGSim cuts the junction sheet the same way for both), an Eigenmode mesh
rebuilt from this plan is the ES mesh; ``prepare_eigenmode.py`` checks that by SHA-256.

This module only builds and configures; preparing, reading back and comparing are the scripts'.
It reuses the Grounded Square Pad Qubit benchmark's helpers (``common``, ``mesh_inspection``,
``circuit_mode_spr``) from that benchmark's ``scripts/`` folder.

    ES_EIGENMODE_STUDY_RUN_ROOT   folder that holds <case>/<attempt>/ for each prepared attempt
"""

from __future__ import annotations

import importlib.metadata
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple

import gdsfactory as gf
from scgsim.geometry import GeometryPlan, LumpedElement
from scgsim.meshing import DELAUNAY, FeatureRecipe, MesherOptions
from scgsim.palace import EigenmodeSim, ElectrostaticSim

import orcapen_sc_pdk
from orcapen_sc_pdk import (
    get_interface_preset_records,
    get_material_records,
    validate_interface_preset_records,
)
from orcapen_sc_pdk.tech import get_single_die_layer_stack

STUDY_DIR = Path(__file__).resolve().parents[1]
BENCHMARK_SCRIPTS = (
    STUDY_DIR.parent / "GroundedSquarePadQubit" / "electrostatic_benchmark" / "scripts"
)
# The benchmark's scripts import their siblings by name; put them on the path once, here.
sys.path.insert(0, str(BENCHMARK_SCRIPTS))

# --- Attempt folder layout: <run root>/<case>/<attempt>/ ------------------------------------
# One attempt holds both runs: the Eigenmode step checks its mesh against this attempt's ES handoff.
ES_RUN = "electrostatic"  # SCGSim run folder, run in place; its archive is electrostatic.tar.gz
EIGENMODE_RUN = "eigenmode"  # prepared for F1 and archived; nothing writes to it afterwards
# What F1 returns: the run folder eigenmode/, a copy of eigenmode.tar.gz beside it (SCGSim resolves
# a run only beside its archive and checks the archive's SHA-256) and eigenmode_sacct_<job>.txt.
RETURNED = "returned"
ES_RECORD = "electrostatic_record.json"
EIGENMODE_RECORD = "eigenmode_record.json"
ANALYSIS = "analysis"
# A case or attempt name becomes a folder and part of the Slurm job name: letters, digits, '.',
# '_' and '-', starting with a letter or digit (so never '.' or '..'), at most 64 characters.
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")


class Coupon(NamedTuple):
    """One OrcaPen coupon as the study models it.

    ``terminals`` are the ES terminals in the order the scripts read C. ``junction`` is the
    sheet's two ends: two terminals, or a terminal and None for ground.
    """

    factory: str
    case_prefix: str
    nets: dict[str, tuple[str, ...]]
    instance: str | None  # the placement whose pads the nets name, registered with the plan
    terminals: tuple[str, ...]
    junction: tuple[str, str | None]
    port: str  # the junction sheet


COUPONS = {
    "floating_square_pad_qubit_coupon": Coupon(
        factory="floating_square_pad_qubit_coupon",
        case_prefix="floating-square-pad-qubit",
        nets={
            "pad_a": ("chip/QUBIT/PAD_A",),
            "pad_b": ("chip/QUBIT/PAD_B",),
            "ground": ("chip/GROUND",),
        },
        instance="chip/QUBIT",
        terminals=("pad_a", "pad_b"),
        junction=("pad_a", "pad_b"),
        port="chip/QUBIT/o_junction_lumped",
    ),
    "grounded_square_pad_qubit_coupon": Coupon(
        factory="grounded_square_pad_qubit_coupon",
        case_prefix="grounded-square-pad-qubit",
        nets={"pad": ("chip/PAD",), "ground": ("chip/GROUND",)},
        instance=None,
        terminals=("pad",),
        junction=("pad", None),
        port="chip/o_junction_lumped",
    ),
}

# --- Plan ------------------------------------------------------------------------------------
VACUUM_PADDING_UM = (250.0, 250.0, 1000.0)
INSET_MARGINS_UM = (0.5, 1.0)
INTERFACE_KINDS = ("MA", "MS", "SA")
# ES leaves the junction open and reads no value of it: its mesh, config and Cp are the same for
# any L. The declaration marks the sheet as the junction, as Eigenmode does. 10 nH is the
# Eigenmode examples' value (FloatingSquarePadQubit, GroundedSquarePadQubit); the study's L is
# known only after ES and goes on the Eigenmode plan (junction_inductance.py).
ES_DECLARED_INDUCTANCE_H = 10e-9

# --- Mesh and numerics, the same in both solvers -------------------------------------------
ROUTE = "B"
RECIPE = FeatureRecipe()
MESHER = MesherOptions(algorithm_3d=DELAUNAY, geometry_order=1, high_order_optimize=True)
NUMERICAL = {
    "order": 2,
    "tolerance": 1e-6,
    "max_iterations": 2000,
    "solver_type": "Default",
    "preconditioner": "Default",
    "device": "CPU",
    "amr_max_passes": 10,  # Palace MaxIts: refinements, so up to 11 solves
    "amr_tolerance": 0.02,
    "amr_update_fraction": 0.35,
    "amr_nonconformal": False,
    "save_adapt_iterations": True,
    "output_paraview": False,
    "output_grid_function": False,
}
# 30 MPI x 1 OpenMP on the workstation (I-LI, #144), started by the benchmark's launch.sh --bind.
ES_RESOURCES = {"processes": 30, "threads": 1, "command_style": "wrapper"}
# One mode: the qubit's is the only one above 1 GHz (the box modes are far above it). Palace
# searches above the target, as the Grounded Square Pad Qubit Eigenmode reference did.
EIGENMODE_TARGET_HZ = 1e9
EIGENMODE_SOLVER_TOLERANCE = 1e-6


def run_root() -> Path:
    """The folder that holds the case folders, from ``ES_EIGENMODE_STUDY_RUN_ROOT``."""
    value = os.environ.get("ES_EIGENMODE_STUDY_RUN_ROOT")
    if not value:
        raise SystemExit("set ES_EIGENMODE_STUDY_RUN_ROOT to the folder that should hold the cases")
    return Path(value)


def build_plan(coupon: Coupon, inductance_h: float) -> GeometryPlan:
    """The coupon at its defaults on the single-die stack, with Nets, vacuum, films and junction."""
    orcapen_sc_pdk.activate()
    gf.clear_cache()
    component = gf.get_component(coupon.factory)
    plan = GeometryPlan(
        component=component,
        root_id="chip",
        layer_stack=get_single_die_layer_stack(),
        material_records=get_material_records(),
        coupon_padding_um=0.0,
    )
    if coupon.instance is not None:
        plan.register_instance(coupon.instance, component.insts[coupon.instance.split("/")[-1]])
    plan.set_nets(coupon.nets)
    plan.set_vacuum_region(padding=VACUUM_PADDING_UM)
    plan.set_surface_epr(films())
    plan.set_lumped_elements([LumpedElement(coupon.port, inductance_h=inductance_h)])
    return plan


def films() -> dict[str, dict]:
    """LiteratureCentral MA, MS and SA films, each banded at ``INSET_MARGINS_UM``."""
    records = validate_interface_preset_records(get_interface_preset_records())
    return {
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


def electrostatic_sim(coupon: Coupon, plan: GeometryPlan, run_dir: Path) -> ElectrostaticSim:
    """Each pad a terminal, ground at 0 V, the junction open; the shared mesh and numerics."""
    sim = ElectrostaticSim()
    sim.set_route(ROUTE)
    sim.set_plan(plan.prepare())
    sim.set_output_dir(run_dir)
    for terminal in coupon.terminals:
        sim.add_terminal(terminal, net_id=terminal)
    sim.add_ground(net_id="ground")
    sim.set_electrostatic(
        save_fields=0, unassigned_conductor_policy="error", exterior_boundary_policy="none"
    )
    sim.set_mesh(recipe=RECIPE, mesher=MESHER)
    sim.set_numerical(**NUMERICAL)
    return sim


def eigenmode_sim(coupon: Coupon, plan: GeometryPlan, run_dir: Path) -> EigenmodeSim:
    """One mode above the target, Surface EPR of MA, MS and SA; the shared mesh and numerics."""
    sim = EigenmodeSim()
    sim.set_route(ROUTE)
    sim.set_plan(plan.prepare())
    sim.set_output_dir(run_dir)
    sim.set_epr_request(
        surface_interfaces=INTERFACE_KINDS, bulk_domain_ids=None, port_names=(coupon.port,)
    )
    sim.set_eigenmode(
        num_modes=1, target=EIGENMODE_TARGET_HZ, tolerance=EIGENMODE_SOLVER_TOLERANCE, save=0
    )
    sim.set_mesh(recipe=RECIPE, mesher=MESHER)
    sim.set_numerical(**NUMERICAL)
    return sim


def shared_settings(coupon: Coupon) -> dict:
    """The settings both solvers share, as the records write them."""
    return {
        "coupon": coupon.factory,
        "coupon_parameters": "defaults",
        "route": ROUTE,
        "nets": coupon.nets,
        "terminals": coupon.terminals,
        "junction": coupon.junction,
        "junction_sheet": coupon.port,
        "vacuum_padding_um": VACUUM_PADDING_UM,
        "films": {kind: f"LiteratureCentral_{kind}" for kind in INTERFACE_KINDS},
        "inset_margins_um": INSET_MARGINS_UM,
        "mesh_recipe": repr(RECIPE),
        "mesher": repr(MESHER),
        "numerical": NUMERICAL,
        "convergence_declaration": None,
    }


def versions() -> dict:
    """SCGSim, SCNSim, Gmsh and GDSFactory as installed, and this checkout's commit."""
    packages = {}
    for name in ("scgsim", "scnsim", "gmsh", "gdsfactory"):
        distribution = importlib.metadata.distribution(name)
        # A Git pin records its commit in direct_url.json; a wheel from an index has none.
        origin = json.loads(distribution.read_text("direct_url.json") or "{}")
        commit = origin.get("vcs_info", {}).get("commit_id")
        packages[name] = {"version": distribution.version, "commit": commit}
    describe = subprocess.run(
        ["git", "describe", "--always", "--dirty", "--abbrev=40"],
        cwd=STUDY_DIR,
        capture_output=True,
        text=True,
    )
    packages["orcapen_sc_pdk"] = {"checkout": describe.stdout.strip() or None}
    return packages
