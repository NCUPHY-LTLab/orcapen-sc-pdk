"""Read the packaged Surface-EPR edge-correction records and check them against their schema.

The records follow SCGSim's ``scgsim.surface-epr-correction.v1`` (SCGSim 761d016a,
``scgsim.semantics.surface_correction``): exactly seven keys, one factor per interface type with
margins x0/2 and x0, ``factor`` a finite number of at least 1 and ``scope`` "global", one film per
factor type, positive film and conductor values, at least one cross-section and a named producer.
Issue #81 fixes the rest: x0 = 1 um, the LiteratureCentral films, the PDK metal thickness, and no
number for an earlier shared F whose source was not found.
"""

from __future__ import annotations

import json
import math
from importlib.resources import files
from typing import Any

import pytest

from orcapen_sc_pdk.materials import get_interface_preset_records
from orcapen_sc_pdk.tech import METAL_THICKNESS_UM

RECORD_DIRECTORY = files("orcapen_sc_pdk").joinpath("surface_epr_corrections")
RECORD_NAMES = (
    "literature_central_w10um_g10um.json",
    "literature_central_w20um_g20um.json",
)
PAYLOAD_KEYS = {
    "schema_version",
    "definition",
    "factors",
    "films",
    "conductor",
    "cross_sections",
    "producer",
}
FACTOR_KEYS = {"interface_type", "inner_margin_um", "outer_margin_um", "factor", "scope"}
INTERFACE_TYPES = ("MA", "MS", "SA")


def read_record(name: str) -> dict[str, Any]:
    return json.loads(RECORD_DIRECTORY.joinpath(name).read_text(encoding="utf-8"))


def test_record_directory_holds_exactly_the_documented_records() -> None:
    packaged = sorted(
        item.name for item in RECORD_DIRECTORY.iterdir() if item.name.endswith(".json")
    )

    assert packaged == sorted(RECORD_NAMES)


@pytest.mark.parametrize("name", RECORD_NAMES)
def test_record_meets_the_surface_epr_correction_schema(name: str) -> None:
    record = read_record(name)

    assert set(record) == PAYLOAD_KEYS
    assert record["schema_version"] == "scgsim.surface-epr-correction.v1"
    assert record["definition"] == "wang2015-edge-factor.v1"

    types = [factor["interface_type"] for factor in record["factors"]]
    assert types and len(set(types)) == len(types)
    for factor in record["factors"]:
        assert set(factor) == FACTOR_KEYS
        assert factor["interface_type"] in INTERFACE_TYPES
        assert is_positive(factor["inner_margin_um"]) and is_positive(factor["outer_margin_um"])
        assert math.isclose(2.0 * factor["inner_margin_um"], factor["outer_margin_um"])
        assert is_finite_number(factor["factor"]) and factor["factor"] >= 1.0
        assert factor["scope"] == "global"

    assert set(record["films"]) == set(types)
    for film in record["films"].values():
        assert set(film) == {"thickness_m", "relative_permittivity"}
        assert is_positive(film["thickness_m"]) and is_positive(film["relative_permittivity"])
    assert set(record["conductor"]) == {"thickness_m"}
    assert is_positive(record["conductor"]["thickness_m"])

    assert isinstance(record["cross_sections"], list) and record["cross_sections"]
    assert all(isinstance(section, dict) for section in record["cross_sections"])
    assert_finite_json(record["cross_sections"])
    assert isinstance(record["producer"], dict)
    assert isinstance(record["producer"].get("name"), str) and record["producer"]["name"]
    assert_finite_json(record["producer"])


@pytest.mark.parametrize("name", RECORD_NAMES)
def test_record_uses_the_issue_81_definition_inputs(name: str) -> None:
    record = read_record(name)
    presets = get_interface_preset_records()

    assert [factor["interface_type"] for factor in record["factors"]] == list(INTERFACE_TYPES)
    for factor in record["factors"]:
        assert (factor["inner_margin_um"], factor["outer_margin_um"]) == (0.5, 1.0)
    for interface_type, film in record["films"].items():
        preset = presets[f"LiteratureCentral_{interface_type}"]
        assert film["thickness_m"] == pytest.approx(preset["thickness"] * 1e-6, rel=1e-12)
        assert film["relative_permittivity"] == preset["permittivity"]
    assert record["conductor"]["thickness_m"] == pytest.approx(METAL_THICKNESS_UM * 1e-6)


@pytest.mark.parametrize(
    ("name", "accepted"),
    [
        (
            "literature_central_w10um_g10um.json",
            {"MA": 116.56454830173917, "MS": 9.69628054468296, "SA": 11.405274772851918},
        ),
        (
            "literature_central_w20um_g20um.json",
            {"MA": 114.18447517328558, "MS": 9.63024294623201, "SA": 11.582774597293602},
        ),
    ],
)
def test_record_keeps_the_accepted_factors(name: str, accepted: dict[str, float]) -> None:
    """#110 adds validation data and corrects the region note; F stays as accepted in #106."""
    record = read_record(name)

    assert {factor["interface_type"]: factor["factor"] for factor in record["factors"]} == accepted


@pytest.mark.parametrize("name", RECORD_NAMES)
def test_record_states_the_earlier_shared_factor_has_no_source(name: str) -> None:
    previous = read_record(name)["producer"]["previous_shared_factor"]

    assert previous["status"] == "no source found"
    assert "factor" not in previous


def is_finite_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def is_positive(value: Any) -> bool:
    return is_finite_number(value) and value > 0


def assert_finite_json(value: Any) -> None:
    """Python's json module reads NaN and Infinity; the record schema allows only finite numbers."""
    if isinstance(value, dict):
        for key, item in value.items():
            assert isinstance(key, str)
            assert_finite_json(item)
    elif isinstance(value, list):
        for item in value:
            assert_finite_json(item)
    elif isinstance(value, float):
        assert math.isfinite(value)
    else:
        assert value is None or isinstance(value, (str, bool, int))
