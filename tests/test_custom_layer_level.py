import json
from pathlib import Path
from typing import Any

import pytest

from orcapen_sc_pdk.tech import (
    custom_layer_level,
    get_layer_stack,
    get_single_die_layer_stack,
)

BUILTIN_SNAPSHOT = Path(__file__).parent / "fixtures" / "builtin_physical_layers.json"


def _physical_layers(stack: Any) -> dict[str, Any]:
    return {
        name: level.info["physical_layer"]
        for name, level in stack.layers.items()
        if "physical_layer" in level.info
    }


def test_builtin_physical_layers_are_unchanged() -> None:
    expected = json.loads(BUILTIN_SNAPSHOT.read_text())

    assert _physical_layers(get_single_die_layer_stack()) == expected["1"]
    assert _physical_layers(get_layer_stack(2)) == expected["2"]


def test_custom_level_matches_builtin_finite_volume_facts() -> None:
    builtin = get_single_die_layer_stack().layers["D0_TOP_M2"]

    level = custom_layer_level(
        "D0_TOP_M2",
        gds_pair=(900, 0),
        zmin=builtin.zmin,
        thickness=builtin.thickness,
        material="Al",
        mesh_order=builtin.mesh_order,
        physical_layer_id="orcapen_sc_pdk:D0_TOP_M2",
    )

    physical = level.info["physical_layer"]
    builtin_physical = builtin.info["physical_layer"]
    for key in (
        "source_interval_um",
        "material_id",
        "feature_kind",
        "physical_dimensions",
        "source_contact_facts",
    ):
        assert physical[key] == builtin_physical[key]


def test_custom_level_z_facts_agree_with_level() -> None:
    level = custom_layer_level(
        "D0_TOP_BLOCK",
        gds_pair=(900, 0),
        zmin=0.5,
        thickness=2.0,
        material="In",
        mesh_order=50,
        info={"simulation_role": "conductor"},
    )

    physical = level.info["physical_layer"]
    assert physical["source_interval_um"] == [level.zmin, level.zmin + level.thickness]
    assert physical["source_interval_um"] == [0.5, 2.5]
    assert physical["physical_layer_id"] == "custom:D0_TOP_BLOCK"
    assert physical["source_level_id"] == "D0_TOP_BLOCK"
    assert physical["material_id"] == "In"
    assert physical["source_level_and_gds_pair"] == {"positive_or_logical_output_pair": [900, 0]}
    assert level.info["simulation_role"] == "conductor"


def test_custom_film_records_attachment_face() -> None:
    level = custom_layer_level(
        "FILM",
        gds_pair=(901, 0),
        zmin=1.0,
        thickness=0.1,
        material="Al",
        mesh_order=51,
        feature_kind="stack_film",
        attachment_face="upper",
    )

    physical = level.info["physical_layer"]
    assert physical["physical_dimensions"]["normal_thickness_um"] == 0.1
    assert physical["source_contact_facts"]["plane_endpoint"] == "source_interval_um[1]"


def test_custom_level_does_not_mutate_caller_info() -> None:
    info: dict[str, Any] = {"layer_type": "conductor"}

    custom_layer_level(
        "X", gds_pair=(900, 0), zmin=0.0, thickness=1.0, material="In", mesh_order=1, info=info
    )

    assert info == {"layer_type": "conductor"}


@pytest.mark.parametrize(
    "overrides",
    [
        {"thickness": 0.0},
        {"thickness": -1.0},
        {"thickness": float("nan")},
        {"zmin": float("inf")},
        {"feature_kind": "bogus"},
        {"attachment_face": "middle"},
        {"info": {"physical_layer": {}}},
    ],
)
def test_custom_level_rejects_bad_input(overrides: dict[str, Any]) -> None:
    arguments: dict[str, Any] = {
        "gds_pair": (900, 0),
        "zmin": 0.0,
        "thickness": 1.0,
        "material": "In",
        "mesh_order": 1,
    }
    arguments.update(overrides)

    with pytest.raises(ValueError):
        custom_layer_level("X", **arguments)
