"""Check what the #110 validation script decides around its AEDT solve, without AEDT.

``scripts/q2d_surface_epr_validation.py`` solves the w10 record's variant again with the films at
each strip's outer metal end cut into bands. These tests cover the parts a wrong result could hide
in: that it solves the record's own variant, where the outer-edge bands sit, that the cut films
still cover the record's films exactly once, and how the object integrals become whole-face
energies, participations and bands.
"""

from __future__ import annotations

import importlib.util
import json
import math
import sys
from collections import defaultdict
from importlib.resources import as_file, files
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

ROOT = Path(__file__).parents[1]
RECORD = files("orcapen_sc_pdk").joinpath(
    "surface_epr_corrections", "literature_central_w10um_g10um.json"
)
W20_RECORD = files("orcapen_sc_pdk").joinpath(
    "surface_epr_corrections", "literature_central_w20um_g20um.json"
)
VALIDATION = files("orcapen_sc_pdk").joinpath(
    "surface_epr_corrections", "validation", "literature_central_w10um_g10um.json"
)


def load_script(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    # Dataclasses and the validation script's sibling import look the module up by name.
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


edge_factor = load_script("q2d_surface_epr_edge_factor")
validation = load_script("q2d_surface_epr_validation")


@pytest.fixture(scope="module")
def record() -> dict[str, Any]:
    return json.loads(RECORD.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def drawing(record: dict[str, Any]) -> tuple[list[Any], dict[str, Any]]:
    section_record = record["cross_sections"][0]
    variant = validation.record_variant(section_record)
    return validation.draw_validation_section(variant.section, section_record["materials"])


def test_validation_solves_the_record_variant(record: dict[str, Any]) -> None:
    section_record = record["cross_sections"][0]
    variant = validation.record_variant(section_record)
    solver = validation.record_solver(section_record, cores=8)

    assert variant.design == section_record["record_variant"]
    assert variant.section == edge_factor.CrossSection(10.0, 10.0, 0.002, 0.1, 40.0)
    assert variant.film_mesh_um == 0.0005
    assert solver == edge_factor.SolverSettings(20, 6, 2, 0.01, 30.0, 8, "1GHz")


def test_outer_edge_bands_start_at_each_outer_metal_end(
    drawing: tuple[list[Any], dict[str, Any]],
) -> None:
    rectangles, bands = drawing
    x_um = {rectangle.name: rectangle.x_um for rectangle in rectangles}
    # Signal spans x in [-10, 0] and Ground x in [10, 20]: MS and MA top run into the metal from
    # its outer end, SA out over the open substrate.
    expected = {
        "signal_outer_edge": {
            "MS": ((-10.0, -9.5), (-9.5, -9.0)),
            "MA": ((-10.0, -9.5), (-9.5, -9.0)),
            "SA": ((-10.5, -10.0), (-11.0, -10.5)),
        },
        "ground_outer_edge": {
            "MS": ((19.5, 20.0), (19.0, 19.5)),
            "MA": ((19.5, 20.0), (19.0, 19.5)),
            "SA": ((20.0, 20.5), (20.5, 21.0)),
        },
    }

    for edge, types in expected.items():
        for interface_type, (near, middle) in types.items():
            [near_name] = bands[edge][interface_type]["near"]
            [middle_name] = bands[edge][interface_type]["middle"]
            assert (x_um[near_name], x_um[middle_name]) == (near, middle)
    assert bands["signal_outer_edge"]["MA"]["sidewall"] == ["MA_Signal_outer_sidewall"]
    assert bands["ground_outer_edge"]["MA"]["sidewall"] == ["MA_Ground_outer_sidewall"]
    assert bands["signal_outer_edge"]["MS"]["sidewall"] == []
    assert bands["ground_outer_edge"]["SA"]["sidewall"] == []


def test_cut_films_cover_the_record_films_exactly_once(
    record: dict[str, Any], drawing: tuple[list[Any], dict[str, Any]]
) -> None:
    rectangles, bands = drawing
    section_record = record["cross_sections"][0]
    variant = validation.record_variant(section_record)
    record_rectangles, record_bands = edge_factor.draw_cross_section(
        variant.section, section_record["materials"]
    )

    assert area_by_material(rectangles) == pytest.approx(area_by_material(record_rectangles))
    for first, second in pairs(rectangles):
        assert overlap_area(first, second) == 0.0, (first.name, second.name)
    assert {edge: bands[edge] for edge in record_bands} == record_bands


def test_validation_payload_sums_every_object_once(
    record: dict[str, Any], drawing: tuple[list[Any], dict[str, Any]]
) -> None:
    rectangles, bands = drawing
    films = record["cross_sections"][0]["materials"]
    kinds = {properties["material"]: kind for kind, properties in films.items()}
    # Each object's integral is its area, so every sum is a known area.
    solved = synthetic_solve(rectangles, record)

    payload = validation.validation_payload(
        solved, rectangles, bands, films, record, "literature_central_w10um_g10um.json", "abc"
    )

    film_areas: dict[str, float] = defaultdict(float)
    eps_r_times_area = 1.0006 * solved["object_integrals_V2"]["Region"]
    for rectangle in rectangles:
        if rectangle.material in kinds:
            film_areas[kinds[rectangle.material]] += area(rectangle)
            eps_r_times_area += films[kinds[rectangle.material]]["relative_permittivity"] * area(
                rectangle
            )
    # The total is AEDT's (1/2) C V^2; the object sum is only a check against it.
    total = 0.5 * 86.8e-12
    object_sum = 0.5 * validation.VACUUM_PERMITTIVITY_F_PER_M * eps_r_times_area
    assert payload["total_energy_J_per_m"] == pytest.approx(total)
    check = payload["object_sum_check"]
    assert check["energy_J_per_m"] == pytest.approx(object_sum)
    assert check["relative_to_total_energy"] == pytest.approx(object_sum / total - 1.0)
    assert payload["producer"]["payload_source_commit"] == "abc"
    for interface_type in ("MA", "MS", "SA"):
        whole = payload["whole_face"][interface_type]
        assert whole["integral_V2"] == pytest.approx(film_areas[interface_type])
        assert whole["participation"] == pytest.approx(whole["energy_J_per_m"] / total)
    assert {kind: entry["objects"] for kind, entry in payload["whole_face"].items()} == {
        "MA": 14,
        "MS": 10,
        "SA": 11,
    }
    assert payload["objects"]["Region"]["relative_permittivity"] == 1.0006
    outer_ma = payload["band_integrals_V2"]["ground_outer_edge"]["MA"]
    assert outer_ma == pytest.approx(
        {"near": 0.5 * 0.002, "middle": 0.5 * 0.002, "sidewall": 0.002 * 0.102}
    )
    assert payload["record_factors"] == {
        factor["interface_type"]: factor["factor"] for factor in record["factors"]
    }


def test_packaged_validation_belongs_to_the_w10_record(record: dict[str, Any]) -> None:
    """The docs point to this file; it must hold the w10 record's variant and the record's F."""
    packaged = json.loads(VALIDATION.read_text(encoding="utf-8"))
    capacitance = packaged["capacitance_per_length"]

    assert packaged["record"] == "literature_central_w10um_g10um.json"
    assert packaged["design"] == f"{record['cross_sections'][0]['record_variant']}_outer_edge_bands"
    assert packaged["record_factors"] == {
        factor["interface_type"]: factor["factor"] for factor in record["factors"]
    }
    assert capacitance["unit"] == "pF"
    assert packaged["total_energy_J_per_m"] == pytest.approx(0.5 * capacitance["value"] * 1e-12)


def test_from_result_refuses_a_result_solved_for_another_record(
    record: dict[str, Any], drawing: tuple[list[Any], dict[str, Any]], tmp_path: Path
) -> None:
    """Codex on #115: a w10 result.json with --record w20 passed, because every record draws the
    same object names, and came out labelled with the w20 extents."""
    rectangles, _ = drawing
    result = tmp_path / "result.json"
    result.write_text(json.dumps(synthetic_solve(rectangles, record)), encoding="utf-8")

    with pytest.raises(ValueError, match="w20um_g20um: record_id, section, design differ"):
        run_from_result(W20_RECORD, result, tmp_path / "w20")
    assert not (tmp_path / "w20").exists()

    run_from_result(RECORD, result, tmp_path / "w10")
    written = json.loads((tmp_path / "w10" / "validation.json").read_text(encoding="utf-8"))
    assert written["objects"]["MS_signal_outer_edge_near"]["x_um"] == [-10.0, -9.5]


def test_from_result_refuses_a_result_that_names_no_inputs(
    record: dict[str, Any], drawing: tuple[list[Any], dict[str, Any]]
) -> None:
    solved = synthetic_solve(drawing[0], record)
    del solved["inputs"]

    with pytest.raises(ValueError, match="names no inputs"):
        validation.check_result_matches_record(solved, record)


def run_from_result(record: Any, result: Path, output_dir: Path) -> None:
    """The script's entry point as ``--from-result`` runs it from the command line."""
    with as_file(record) as record_path, pytest.MonkeyPatch.context() as patch:
        patch.setattr(
            sys,
            "argv",
            [
                "q2d_surface_epr_validation.py",
                *("--record", str(record_path), "--output-dir", str(output_dir)),
                *("--from-result", str(result)),
            ],
        )
        validation.main()


def synthetic_solve(rectangles: list[Any], record: dict[str, Any]) -> dict[str, Any]:
    """What solve_with_provenance returns, with each dielectric object's area as its integral."""
    section_record = record["cross_sections"][0]
    materials = {properties["material"] for properties in section_record["materials"].values()}
    integrals = {rect.name: area(rect) for rect in rectangles if rect.material in materials}
    return {
        "design": validation.validation_design(validation.record_variant(section_record)),
        "aedt_version": "2024.2.0",
        "solve_wall_time_s": 1.0,
        "region": {"material": "air", "relative_permittivity": 1.0006},
        "object_integrals_V2": integrals | {"Region": 1000.0},
        "capacitance_per_length": {"value": 86.8, "unit": "pF"},
        "reports": {"passes": []},
        "inputs": validation.solved_inputs(record),
        "solver": section_record["solver"],
        "wall_time_s": 2.0,
        "computed_utc": "2026-12-11T00:00:00+00:00",
        "source_commit": "",
        "machine": "lab workstation, AEDT 2024.2",
    }


def area(rectangle: Any) -> float:
    return (rectangle.x_um[1] - rectangle.x_um[0]) * (rectangle.y_um[1] - rectangle.y_um[0])


def area_by_material(rectangles: list[Any]) -> dict[str, float]:
    totals: dict[str, float] = defaultdict(float)
    for rectangle in rectangles:
        totals[rectangle.material] += area(rectangle)
    return dict(totals)


def pairs(items: list[Any]) -> list[tuple[Any, Any]]:
    return [(first, second) for index, first in enumerate(items) for second in items[index + 1 :]]


def overlap_area(first: Any, second: Any) -> float:
    width = min(first.x_um[1], second.x_um[1]) - max(first.x_um[0], second.x_um[0])
    height = min(first.y_um[1], second.y_um[1]) - max(first.y_um[0], second.y_um[0])
    overlap = max(width, 0.0) * max(height, 0.0)
    # Neighbours share an edge; float rounding there leaves only a sliver.
    return 0.0 if math.isclose(overlap, 0.0, abs_tol=1e-12) else overlap
