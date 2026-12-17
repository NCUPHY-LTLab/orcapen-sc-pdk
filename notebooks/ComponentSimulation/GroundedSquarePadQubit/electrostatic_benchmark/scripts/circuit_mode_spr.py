"""The circuit mode and the band split of an Electrostatic mode SPR, for one or two terminals.

Mode SPR (surface participation ratio of a mode) from an Electrostatic run takes three steps:
the Maxwell capacitance C goes into an SCNSim circuit with the junction's linear inductance,
the circuit's one oscillating mode gives the terminals' voltages, and SCGSim's ``energies(v)``
gives each region's share ½ vᵀ Cp v / ½ vᵀ C v. This module owns the first and the last
bookkeeping step: ``linear_mode`` (the circuit) and ``band_split`` (regions into bands). It
reads no run folder; ``mode_spr.py`` of this benchmark (one grounded terminal) and the
ES-vs-Eigenmode study in ``notebooks/ComponentSimulation/EsEigenmodeStudy`` (two floating
terminals, or one grounded) call it.

Bands per interface type, from the whole-surface rows and their 0.5 and 1.0 µm margin rows:
band 0 is 0 to 0.5 µm from a gap edge (the banded whole surfaces less their 0.5 µm rows),
band 1 is 0.5 to 1.0 µm, band 2 is at least 1.0 µm, band 1+2 is the 0.5 µm rows, and the
whole surface is every whole-surface row of the type (side walls and unbanded faces included).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, NamedTuple

import numpy as np
from scnsim import CircuitPlan, CircuitRun, LinearModesSpec, components
from scnsim import units as u

KINDS = ("MA", "MS", "SA")  # metal-air, metal-substrate, substrate-air
INNER_MARGIN_UM = 0.5
OUTER_MARGIN_UM = 1.0


@dataclass(frozen=True)
class LinearMode:
    """The one oscillating mode of a circuit: its frequency and each terminal's voltage.

    SCNSim scales the voltages so that vᵀ C v = 1 J and signs them so that the largest is
    positive; a participation, a ratio of two quadratic forms in v, does not depend on either.
    """

    frequency_hz: float
    voltages: dict[str, float]


def linear_mode(
    terminals: Sequence[str],
    matrix_f: Any,
    inductance_h: float,
    junction: tuple[str, str | None],
) -> LinearMode:
    """SCNSim's mode of the Electrostatic capacitance with a linear inductor across the junction.

    ``terminals`` name the rows of ``matrix_f``, the Maxwell C in farads against ground.
    ``junction`` is the inductor's two ends: two terminals, or one terminal and None for
    ground. A two-terminal matrix goes in as ``capacitance_network``, symmetrised to
    (C + Cᵀ)/2 because SCNSim takes only an exactly symmetric matrix; one terminal is a
    capacitor to ground, since ``capacitance_network`` needs two. With two floating islands
    and one inductor between them, moving both together has no inductance: SCNSim counts it
    as a zero-frequency mode and leaves it out, so one mode remains.
    """
    matrix = np.asarray(matrix_f, dtype=float)
    plan = CircuitPlan(id="es_circuit")
    buses = {name: plan.bus(id=name) for name in terminals}
    if len(terminals) == 1:
        maxwell = plan.add(components.capacitor(id="es_maxwell_c", capacitance=matrix[0, 0] * u.F))
        plan.branch(
            id="es_maxwell_c_branch", at=buses[terminals[0]], elements=(maxwell,), end=plan.ground
        )
    else:
        network = plan.add(
            components.capacitance_network(
                id="es_maxwell_c", terminals=tuple(terminals), matrix=(matrix + matrix.T) / 2 * u.F
            )
        )
        for name, bus in buses.items():
            plan.link(id=f"bind_{name}", endpoints=(bus, network.pin(name)))
    start, end = junction
    inductor = plan.add(components.inductor(id="junction", inductance=inductance_h * u.H))
    plan.branch(
        id="junction_branch",
        at=buses[start],
        elements=(inductor,),
        end=plan.ground if end is None else buses[end],
    )
    return _solve(plan, terminals)


def _solve(plan: CircuitPlan, terminals: Sequence[str]) -> LinearMode:
    """The one nonzero mode SCNSim finds for ``plan``, refused if there is not exactly one."""
    run = CircuitRun(plan=plan, storage="memory")
    try:
        result = run.evaluate(run.original, LinearModesSpec())
    finally:
        run.close()
    frequencies = np.asarray(result.frequencies.to("Hz").magnitude, dtype=float)
    shapes = np.asarray(result.shapes.to("V").magnitude, dtype=float)
    if frequencies.size != 1:
        raise ValueError(f"expected one mode, SCNSim gave {frequencies.size}")
    nodes = list(result.nodes)
    return LinearMode(
        frequency_hz=float(frequencies[0]),
        voltages={name: float(shapes[nodes.index(name), 0]) for name in terminals},
    )


class SurfaceShare(NamedTuple):
    """One surface region's participation (whole surface or margin row) for ``band_split``."""

    interface: str  # MA, MS or SA
    index: int  # the region's Palace Index
    baseline_index: int  # the Index of its whole surface (its own for a whole surface)
    margin_um: float | None  # None for a whole surface, else the inset margin of the row
    participation: float


def electrostatic_shares(es: Any, energies: Any) -> list[SurfaceShare]:
    """The surface regions of an SCGSim Electrostatic result with their share of ``energies``."""
    return [
        SurfaceShare(
            interface=region.selection.interface_type,
            index=region.index,
            baseline_index=region.selection.baseline_index,
            margin_um=region.selection.margin_um,
            participation=energies.participation[region],
        )
        for region in es.regions
        if region.kind == "surface"
    ]


def band_split(shares: Sequence[SurfaceShare], scale: float) -> dict[tuple[str, str], float]:
    """Per type: band 0, 1, 2, band 1+2 and the whole surface, each times ``scale``.

    The sums run in region order, as the benchmark's recorded tables were computed.
    """
    by_index = {share.index: share for share in shares}
    values = {}
    for kind in KINDS:
        rows = [share for share in shares if share.interface == kind]
        whole = [share for share in rows if share.margin_um is None]
        inner = [share for share in rows if share.margin_um == INNER_MARGIN_UM]
        outer = [share for share in rows if share.margin_um == OUTER_MARGIN_UM]
        banded = [by_index[share.baseline_index] for share in inner]
        m05, m10 = _total(inner), _total(outer)
        values[(kind, "band0")] = scale * (_total(banded) - m05)
        values[(kind, "band1")] = scale * (m05 - m10)
        values[(kind, "band2")] = scale * m10
        values[(kind, "band1+band2")] = scale * m05
        values[(kind, "whole_surface")] = scale * _total(whole)
    return values


def _total(shares: list[SurfaceShare]) -> float:
    return sum(share.participation for share in shares)
