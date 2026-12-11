"""Input checks that read the same in every cell, written once.

A cell keeps the checks that decide its own geometry visible in its body, for
example one length that must exceed another. This module holds only the checks
that every cell would otherwise copy, so each cell refuses a bad value with the
same condition and message. The rules for input checks are R14 to R17 in
`docs/contributing/input-checks.md`.
"""

from math import floor, isfinite

import gdsfactory as gf

# Dividing a length by the grid step leaves a floating-point error of a few
# 1e-16 of the result, under 1e-6 steps for any length below 1e9 steps (1 m at
# 1 nm). A value within this of a whole step is on the grid; anything further
# is a real offset.
_GRID_TOLERANCE_STEPS = 1e-6


def check_finite_positive(name: str, value: float) -> None:
    """Raise a `ValueError` naming `name` unless `value` is finite and greater than 0.

    Example:
        for name, value in (("width", width), ("gap", gap)):
            check_finite_positive(name, value)
    """

    if not isfinite(value) or value <= 0:
        raise ValueError(f"{name} must be finite and positive, got {value!r}.")


def require_on_grid(name: str, value: float) -> None:
    """Raise a `ValueError` naming `name` unless `value` is a whole number of grid steps.

    The grid is the active database unit (DBU, 1 nm in this PDK). Call it for
    each length or position parameter that sets geometry directly (R16); the
    error gives the two nearest values on the grid. `gf.snap.is_on_grid` is not
    used because it compares floats exactly and refuses on-grid values such as
    3.3.

    Example:
        for name, value in (("width", width), ("gap", gap)):
            require_on_grid(name, value)
    """

    if not isfinite(value):
        raise ValueError(f"{name} must be finite, got {value!r}.")
    dbu = gf.kcl.dbu
    steps = value / dbu
    if abs(steps - round(steps)) > _GRID_TOLERANCE_STEPS:
        # Rounded to 1e-9 µm to drop the float noise of steps × dbu from the message.
        below, above = (round(step * dbu, 9) for step in (floor(steps), floor(steps) + 1))
        raise ValueError(
            f"{name} must be aligned to the active manufacturing grid {dbu} um, "
            f"got {value!r}; the nearest grid values are {below} and {above}."
        )


__all__ = ["check_finite_positive", "require_on_grid"]
