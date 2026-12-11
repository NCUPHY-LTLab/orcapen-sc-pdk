"""Input checks that read the same in every cell, written once.

A cell keeps the checks that decide its own geometry visible in its body, for
example one length that must exceed another. This module holds only the checks
that every cell would otherwise copy, so each cell refuses a bad value with the
same condition and message. The rules for input checks are R14 to R17 in
`docs/contributing/input-checks.md`.
"""

from math import isfinite


def check_finite_positive(name: str, value: float) -> None:
    """Raise a `ValueError` naming `name` unless `value` is finite and greater than 0.

    Example:
        for name, value in (("width", width), ("gap", gap)):
            check_finite_positive(name, value)
    """

    if not isfinite(value) or value <= 0:
        raise ValueError(f"{name} must be finite and positive, got {value!r}.")


__all__ = ["check_finite_positive"]
