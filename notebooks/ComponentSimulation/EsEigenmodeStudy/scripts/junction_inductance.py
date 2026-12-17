"""The study's junction inductance L, from the Electrostatic capacitance (I-LI, Issue #144).

Rule: take the capacitance the junction sees, C_Σ, from the last Electrostatic pass; the
charging energy E_C = e²/(2 C_Σ); choose the Josephson energy E_J so that the transmon's
f01 = (√(8 E_J E_C) − E_C)/h is 4.5 GHz; and L = (Φ0/2π)²/E_J, the linear inductance of that
E_J. The Eigenmode run gets this L on its junction sheet, so both solvers model the same
device. Since √(8 E_J E_C) = ħ/√(L C_Σ), the linear LC frequency 1/(2π√(L C_Σ)) is
f01 + E_C/h, not f01: the solvers compare that linear mode.

C_Σ = 1/(dᵀ C⁻¹ d), with C the Maxwell matrix and d the junction's incidence on the terminals:
d = (1, −1) for a junction between two floating islands, and d = (1) for one island to ground,
where C_Σ is C_pad,pad. Numbers only: no SCGSim or SCNSim here.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import asdict, dataclass

import numpy as np

# Exact SI values (2019 redefinition).
ELEMENTARY_CHARGE_C = 1.602176634e-19
PLANCK_J_S = 6.62607015e-34
FLUX_QUANTUM_WB = PLANCK_J_S / (2 * ELEMENTARY_CHARGE_C)  # Φ0 = h / 2e
F01_HZ = 4.5e9  # the transmon frequency the rule aims at (I-LI, #144)


@dataclass(frozen=True)
class JunctionInductance:
    """The rule's result and every number it went through, in SI units."""

    c_sigma_f: float
    f01_hz: float
    e_c_j: float  # charging energy e²/(2 C_Σ)
    e_j_j: float  # Josephson energy that puts f01 on target
    inductance_h: float  # (Φ0/2π)² / E_J
    linear_frequency_hz: float  # 1/(2π√(L C_Σ)) = f01 + E_C/h

    def to_payload(self) -> dict[str, float]:
        """The record as JSON numbers."""
        return asdict(self)


def c_sigma_f(
    terminals: Sequence[str], matrix_f: object, junction: tuple[str, str | None]
) -> float:
    """C_Σ = 1/(dᵀ C⁻¹ d) of the Maxwell matrix, symmetrised, over the junction ``(start, end)``.

    ``end`` None is ground. ``terminals`` name the rows of ``matrix_f``.
    """
    matrix = np.asarray(matrix_f, dtype=float)
    matrix = (matrix + matrix.T) / 2
    start, end = junction
    incidence = np.zeros(len(terminals))
    incidence[list(terminals).index(start)] = 1.0
    if end is not None:
        incidence[list(terminals).index(end)] = -1.0
    return float(1.0 / (incidence @ np.linalg.solve(matrix, incidence)))


def inductance_for_f01(c_sigma: float, f01_hz: float = F01_HZ) -> JunctionInductance:
    """The L whose transmon has f01 at ``f01_hz`` with charging capacitance ``c_sigma``.

    From √(8 E_J E_C) − E_C = h f01: E_J = (h f01 + E_C)² / (8 E_C).
    """
    if not (np.isfinite(c_sigma) and c_sigma > 0):
        raise ValueError(f"C_Σ must be a positive number of farads, got {c_sigma!r}")
    e_c = ELEMENTARY_CHARGE_C**2 / (2 * c_sigma)
    e_j = (PLANCK_J_S * f01_hz + e_c) ** 2 / (8 * e_c)
    inductance = (FLUX_QUANTUM_WB / (2 * np.pi)) ** 2 / e_j
    return JunctionInductance(
        c_sigma_f=float(c_sigma),
        f01_hz=float(f01_hz),
        e_c_j=float(e_c),
        e_j_j=float(e_j),
        inductance_h=float(inductance),
        linear_frequency_hz=float(1 / (2 * np.pi * np.sqrt(inductance * c_sigma))),
    )


def inductance_for_frequency(c_sigma: float, frequency_hz: float) -> float:
    """The L that puts the linear mode 1/(2π√(L C_Σ)) on ``frequency_hz`` (the study's L_ES)."""
    return float(1 / ((2 * np.pi * frequency_hz) ** 2 * c_sigma))
