"""Public simulation components pass SCGSim's layout check as they are drawn.

Each case builds a component with `curve_sampling="simulation"`, binds it to the
Nets, layer stack, Surface-EPR specs and vacuum its Palace notebooks use, and runs
`simulation_drc` once per Palace simulation. A pass means the geometry models; it
does not certify that a drawing defect is absent.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from functools import partial

import gdsfactory as gf
import pytest

import orcapen_sc_pdk
from orcapen_sc_pdk import get_interface_preset_records, get_material_records
from orcapen_sc_pdk.tech import get_single_die_layer_stack, get_two_die_flip_chip_layer_stack

# SCGSim is in the `palace-notebooks` group, which the package job does not install;
# the simulation-drc job does, and fails there if the install is broken.
pytest.importorskip("scgsim", reason="needs the palace-notebooks dependency group")

from scgsim.geometry import GeometryPlan  # noqa: E402
from scgsim.palace import EigenmodeSim, ElectrostaticSim  # noqa: E402

# The vacuum the SCGSim roster layouts are checked with: air above and below the dies.
VACUUM_PADDING_UM = (0.0, 0.0, 1000.0)
SIMULATIONS = (EigenmodeSim, ElectrostaticSim)
BUMP_NAMES = ("BUMP_MM", "BUMP_MP", "BUMP_PM", "BUMP_PP")


@dataclass(frozen=True)
class Case:
    """One component with the Nets and layer stack its simulations use."""

    cell: str
    nets: dict[str, tuple[str, ...]]
    layer_stack: Callable = get_single_die_layer_stack
    registered_instances: tuple[str, ...] = field(default=())


CASES = (
    Case("square_pad_capacitor", {"pad": ("PAD",), "ground": ("GROUND",)}),
    Case("circular_pad_capacitor", {"pad": ("PAD",), "ground": ("GROUND",)}),
    Case("straight_to_circular_strip", {"trace": ("TRACE",)}),
    Case("interpolation_spline_strip", {"trace": ("TRACE",)}),
    Case("bspline_strip", {"trace": ("TRACE",)}),
    Case(
        "finite_ground_cpw_coupon",
        {"signal": ("SIGNAL",), "ground": ("GROUND_MINUS", "GROUND_PLUS")},
    ),
    Case(
        "cpw_airbridge_coupon",
        {
            "signal": ("SIGNAL",),
            "ground": (
                "GROUND_MINUS",
                "GROUND_PLUS",
                "AIRBRIDGE/DECK",
                "AIRBRIDGE/PIER_MINUS",
                "AIRBRIDGE/PIER_PLUS",
            ),
        },
        layer_stack=partial(get_single_die_layer_stack, include_airbridges=True),
        registered_instances=("AIRBRIDGE",),
    ),
    Case(
        "flip_chip_pad_coupon",
        {
            "pad": ("LOWER_PAD_DIE/PAD",),
            "ground": (
                "LOWER_PAD_DIE/GROUND",
                "UPPER_GROUND",
                *(f"{name}/D0_D1_INDIUM_BUMP" for name in BUMP_NAMES),
            ),
        },
        layer_stack=get_two_die_flip_chip_layer_stack,
        registered_instances=("LOWER_PAD_DIE", *BUMP_NAMES),
    ),
)


def _surface_epr_specs() -> dict[str, dict[str, float]]:
    """The literature-central MA, MS and SA films the Palace Eigenmode notebooks use."""
    records = get_interface_preset_records()
    return {
        kind: {
            key: records[f"LiteratureCentral_{kind}"][key]
            for key in ("thickness", "permittivity", "loss_tangent")
        }
        for kind in ("MA", "MS", "SA")
    }


def _plan(case: Case) -> GeometryPlan:
    orcapen_sc_pdk.activate()
    component = gf.get_component(case.cell, curve_sampling="simulation")
    plan = GeometryPlan(
        component=component,
        root_id="chip",
        layer_stack=case.layer_stack(),
        material_records=get_material_records(),
        coupon_padding_um=0.0,
    )
    for name in case.registered_instances:
        plan.register_instance(f"chip/{name}", component.insts[name])
    plan.set_nets(
        {net: tuple(f"chip/{path}" for path in paths) for net, paths in case.nets.items()}
    )
    plan.set_vacuum_region(padding=VACUUM_PADDING_UM)
    plan.set_surface_epr(_surface_epr_specs())
    return plan


@pytest.mark.parametrize("simulation", SIMULATIONS, ids=lambda sim: sim.__name__)
@pytest.mark.parametrize("case", CASES, ids=lambda case: case.cell)
def test_simulation_component_passes_simulation_drc(case: Case, simulation) -> None:
    report = simulation.simulation_drc(_plan(case))
    assert report.geometry.passed
    assert report.meshing.passed


@pytest.mark.parametrize("cell", ("bspline_strip", "interpolation_spline_strip"))
def test_spline_strips_declare_spline_curves_only_for_fabrication(cell: str) -> None:
    """SCGSim reads lines and arcs as curves, so the simulation strip is a polygon."""
    orcapen_sc_pdk.activate()
    simulation = gf.get_component(cell, curve_sampling="simulation")
    fabrication = gf.get_component(cell, curve_sampling="fabrication")
    assert "boundary_curves" not in simulation.info["component_semantics"]
    assert "boundary_curves" in fabrication.info["component_semantics"]
