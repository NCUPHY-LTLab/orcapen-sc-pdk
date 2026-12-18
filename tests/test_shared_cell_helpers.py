"""The shared cell helpers write what the cell copies they replace wrote."""

import math
import re

import pytest

from orcapen_sc_pdk.helpers.layout import check_finite_positive, conductor_region, require_on_grid
from orcapen_sc_pdk.pdk import PDK
from orcapen_sc_pdk.tech import LAYER


@pytest.mark.parametrize("value", [1e-9, 1.0, 1e9])
def test_a_finite_positive_value_passes(value: float) -> None:
    check_finite_positive("width", value)


@pytest.mark.parametrize("value", [0.0, -1.0, math.nan, math.inf, -math.inf])
def test_any_other_value_is_refused_by_name(value: float) -> None:
    message = f"width must be finite and positive, got {value!r}."
    with pytest.raises(ValueError, match=re.escape(message)):
        check_finite_positive("width", value)


@pytest.mark.parametrize("value", [0.002, 0.0020000000000000005, 3.3])
def test_a_drawn_size_of_at_least_two_grid_steps_passes(value: float) -> None:
    PDK.activate()
    check_finite_positive("width", value, drawn=True)


@pytest.mark.parametrize("value", [0.001, 0.0019, 1e-9])
def test_a_drawn_size_under_two_grid_steps_is_refused_by_name(value: float) -> None:
    """#62's mechanical floor: a 1 nm width draws a 1 DBU edge; any other size need not."""
    PDK.activate()
    check_finite_positive("width", value)
    message = (
        f"width must be at least 0.002 um (2 grid steps), the smallest size a drawn "
        f"feature can have, got {value!r}."
    )
    with pytest.raises(ValueError, match=re.escape(message)):
        check_finite_positive("width", value, drawn=True)


# 3.3 and 59.925 are on the grid, yet gf.snap.is_on_grid refuses them: it compares floats exactly.
@pytest.mark.parametrize("value", [0.0, 0.001, 3.3, 59.925, -64.35, 1e5 + 0.001])
def test_an_on_grid_value_passes(value: float) -> None:
    PDK.activate()
    require_on_grid("width", value)


@pytest.mark.parametrize(
    ("value", "nearest"),
    [(59.92476, "59.924 and 59.925"), (10.0004, "10.0 and 10.001"), (-0.0005, "-0.001 and 0.0")],
)
def test_an_off_grid_value_is_refused_with_the_nearest_grid_values(
    value: float, nearest: str
) -> None:
    PDK.activate()
    message = (
        f"width must be aligned to the active manufacturing grid 0.001 um, got {value!r}; "
        f"the nearest grid values are {nearest}."
    )
    with pytest.raises(ValueError, match=re.escape(message)):
        require_on_grid("width", value)


@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf])
def test_a_value_that_is_not_finite_is_off_any_grid(value: float) -> None:
    with pytest.raises(ValueError, match=re.escape(f"width must be finite, got {value!r}.")):
        require_on_grid("width", value)


def test_conductor_region_is_the_schema_2_entry() -> None:
    region = conductor_region(
        "DECK",
        "D0_TOP_AIRBRIDGE",
        LAYER.D0_TOP_AB_DRAW,
        (0.0, -42.0),
        metadata={"source_kind": "authored"},
    )

    assert region == {
        "semantic_id": "DECK",
        "level": "D0_TOP_AIRBRIDGE",
        "gds_layer": (LAYER.D0_TOP_AB_DRAW.layer, LAYER.D0_TOP_AB_DRAW.datatype),
        "geometry": {"geometry_source": "gds_polygon", "selector_point_um": (0.0, -42.0)},
        "metadata": {"source_kind": "authored"},
    }
    # The key order and plain int tuple the cells wrote, so `c.info` serializes as before.
    assert list(region) == ["semantic_id", "level", "gds_layer", "geometry", "metadata"]
    assert type(region["gds_layer"]) is tuple
    assert all(type(value) is int for value in region["gds_layer"])


def test_conductor_region_without_metadata_has_no_metadata_key() -> None:
    region = conductor_region("PAD", "D0_TOP_M1", (2051, 0), (0.0, 0.0))

    assert "metadata" not in region
    assert region["gds_layer"] == (2051, 0)
