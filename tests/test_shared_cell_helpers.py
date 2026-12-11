"""The shared cell helpers write what the cell copies they replace wrote."""

import math
import re

import pytest

from orcapen_sc_pdk.helpers.layout import check_finite_positive, conductor_region
from orcapen_sc_pdk.tech import LAYER


@pytest.mark.parametrize("value", [1e-9, 1.0, 1e9])
def test_a_finite_positive_value_passes(value: float) -> None:
    check_finite_positive("width", value)


@pytest.mark.parametrize("value", [0.0, -1.0, math.nan, math.inf, -math.inf])
def test_any_other_value_is_refused_by_name(value: float) -> None:
    message = f"width must be finite and positive, got {value!r}."
    with pytest.raises(ValueError, match=re.escape(message)):
        check_finite_positive("width", value)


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
