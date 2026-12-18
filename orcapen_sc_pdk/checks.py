"""Check that a cell can go to SCGSim, set up as the Palace notebooks set it up.

This module owns how a component is handed to SCGSim's Simulation DRC: its
layer stack, materials, Surface-EPR films, vacuum and, unless the caller gives
them, its Nets. It does not own the check itself, which is SCGSim's
`simulation_drc`, or the Nets and settings of a real simulation, which its
notebook binds. SCGSim is in the `palace-notebooks` dependency group, so it is
imported only when a check runs.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from functools import partial
from typing import TYPE_CHECKING

import gdsfactory as gf

from orcapen_sc_pdk.materials import get_interface_preset_records, get_material_records
from orcapen_sc_pdk.tech import get_single_die_layer_stack, get_two_die_flip_chip_layer_stack

if TYPE_CHECKING:
    from scgsim.palace import EigenmodeSim, ElectrostaticSim, SimulationDrcReport

# The plan's name for the component; the Entity paths of `nets` are below it.
_ROOT_ID = "chip"
# The Net of the conductors that declare no `metadata.physical_net` beside those that do.
_UNDECLARED_NET = "undeclared"
# The vacuum the SCGSim roster layouts are checked with: air above and below the dies.
_VACUUM_PADDING_UM = (0.0, 0.0, 1000.0)
# The PDK stacks a check can use, smallest first.
_LAYER_STACKS = (
    get_single_die_layer_stack,
    partial(get_single_die_layer_stack, include_airbridges=True),
    get_two_die_flip_chip_layer_stack,
)


def check_simulation_drc(
    component: gf.Component,
    *,
    nets: Mapping[str, Sequence[str]] | None = None,
    simulations: Sequence[type[EigenmodeSim | ElectrostaticSim]] | None = None,
) -> list[SimulationDrcReport]:
    """Run SCGSim's Simulation DRC on a component, print each report and return them.

    The component goes to SCGSim as the Palace notebooks send a cell: on the
    smallest PDK layer stack that holds every level its semantics name (one die,
    one die with airbridges, then two dies), with the PDK materials, the
    literature-central MA, MS and SA Surface-EPR films and 1000 µm of vacuum
    above and below. Each placement whose cell declares its own
    `component_semantics` is registered under its path of instance names below
    the component, as `"device/bump_01"`; SCGSim refuses an unregistered one at
    any depth. The check runs once per simulation:
    Palace `EigenmodeSim`, then `ElectrostaticSim`, unless `simulations` names
    others, each on SCGSim's default route.

    The Nets come from the first of these that applies, and each printed report
    says which:

    - `nets`, which maps each Net to the Entity paths it holds below the
      component, for example `{"ground": ("GROUND", "AIRBRIDGE/DECK")}`;
    - the `metadata.physical_net` of the conductor regions, in the component
      and its registered placements: regions that name the same Net share it,
      and the regions that name none share one more Net, since they touch as
      an indium bump touches the ground planes it joins;
    - otherwise one Net for every conductor, since conductors that touch, such
      as an airbridge pier on its ground, must share one. The check then says
      whether the geometry models and meshes, not whether conductors meant to
      be apart touch; pass `nets` to check that too.

    A refusal raises SCGSim's own error, which says where the layout fails and
    how to fix it.

    Example:
        orcapen_sc_pdk.activate()
        component = small_airbridge_chip()
        check_simulation_drc(component)

    Raises:
        ValueError: The component declares no `component_semantics`, or names a
            level that none of the stacks holds.
        ModuleNotFoundError: SCGSim is not installed.
    """

    if "component_semantics" not in component.info:
        raise ValueError(
            f"{component.name} declares no component_semantics, so SCGSim cannot tell its "
            "conductors from its other polygons: it is a layout-only cell. Preview it with "
            "show(), or check an assembly that declares the semantics."
        )
    try:
        from scgsim.geometry import GeometryPlan
        from scgsim.palace import EigenmodeSim, ElectrostaticSim
    except ModuleNotFoundError as error:
        raise ModuleNotFoundError(
            "check_simulation_drc needs SCGSim, which is in the palace-notebooks dependency "
            "group: run `uv sync --group palace-notebooks`."
        ) from error

    # The placements that declare their own Entities, by their path below the
    # component. SCGSim registers a path only under its registered parent, so
    # the list grows as the loop walks it and each placement follows its parent.
    placements = [
        (child.name, child) for child in component.insts if "component_semantics" in child.cell.info
    ]
    for path, placement in placements:
        placements.extend(
            (f"{path}/{child.name}", child)
            for child in placement.cell.insts
            if "component_semantics" in child.cell.info
        )

    # The layer stack: the smallest that holds every level the semantics name.
    levels = {
        record["level"]
        for cell in (component, *(placement.cell for _, placement in placements))
        for kind in ("conductor_regions", "ground_plane_contributions")
        for record in cell.info["component_semantics"].get(kind, ())
    }
    for get_layer_stack in _LAYER_STACKS:
        layer_stack = get_layer_stack()
        if levels <= set(layer_stack.layers):
            break
    else:
        raise ValueError(
            f"{component.name} names levels {sorted(levels)}; the check has stacks for one "
            "die, one die with airbridges and two dies."
        )

    # The plan: the component, the placements that declare their own Entities, and the Nets.
    plan = GeometryPlan(
        component=component,
        root_id=_ROOT_ID,
        layer_stack=layer_stack,
        material_records=get_material_records(),
        coupon_padding_um=0.0,
    )
    for path, placement in placements:
        plan.register_instance(f"{_ROOT_ID}/{path}", placement)
    conductors = [entity for entity in plan.entities if entity.role == "metal"]
    declared_nets: dict[str, list[str]] = {}
    for entity in conductors:
        if "physical_net" in entity.metadata:
            declared_nets.setdefault(entity.metadata["physical_net"], []).append(entity.semantic_id)
    if nets is not None:
        binding = "the nets argument"
        plan.set_nets(
            {net: [f"{_ROOT_ID}/{path}" for path in paths] for net, paths in nets.items()}
        )
    elif declared_nets:
        binding = "metadata.physical_net"
        undeclared = [
            entity.semantic_id for entity in conductors if "physical_net" not in entity.metadata
        ]
        if undeclared:
            binding += ", and one Net for the conductors that name none"
            # A declared Net may carry the fallback's name; it keeps its members.
            fallback = _UNDECLARED_NET
            while fallback in declared_nets:
                fallback += "_"
            declared_nets[fallback] = undeclared
        plan.set_nets(declared_nets)
    else:
        # One Net, so touching conductors such as a pier on its ground are not a short.
        binding = "one Net for every conductor (no metadata.physical_net declared)"
        plan.set_nets({"conductors": [entity.semantic_id for entity in conductors]})

    # The surroundings: vacuum, and the films the Palace Eigenmode notebooks use.
    plan.set_vacuum_region(padding=_VACUUM_PADDING_UM)
    presets = get_interface_preset_records()
    plan.set_surface_epr(
        {
            kind: {
                key: presets[f"LiteratureCentral_{kind}"][key]
                for key in ("thickness", "permittivity", "loss_tangent")
            }
            for kind in ("MA", "MS", "SA")
        }
    )

    if simulations is None:
        simulations = (EigenmodeSim, ElectrostaticSim)
    reports = []
    for simulation in simulations:
        report = simulation.simulation_drc(plan)
        print(
            f"{component.name}, {simulation.__name__}, Nets from {binding}:\n"
            f"{report.render_text()}",
            flush=True,
        )
        reports.append(report)
    return reports


__all__ = ["check_simulation_drc"]
