"""Validation data for an edge-factor record: whole-face film energies and the bands at every edge.

This script owns one validation computation for a record written by
``q2d_surface_epr_edge_factor.py``. It solves the record's variant again in AEDT 2D Extractor (Q2D)
with the films at each strip's outer metal end also cut into bands, integrates every film object,
the substrate and the region above it on that one solution, and writes a validation file: the
integral of every object, the film energy and participation of each interface type over the whole
face against the solution's total energy (1/2) C V^2, and the near, middle and side-wall bands at
all four metal edges. It does not change the
record or its factors F. The drawing, the integral and the solver steps are the record script's;
the section, films, film mesh and CG settings are read from the record.

Why a new solve: the record's project draws the films at each outer metal end inside one far
object with no length mesh, so their bands cannot be integrated without new objects. SCGSim's 3D
bands start at every metal edge next to open substrate (scgsim#330, orcapen-sc-pdk#110), so the
comparison needs them; the whole-face integrals come from the same solve.

Run where AEDT is installed, in an environment with PyAEDT (``pyaedt``, imported as
``ansys.aedt.core``) and this package, with ``q2d_surface_epr_edge_factor.py`` in the same folder:

    python scripts/q2d_surface_epr_validation.py \\
        --record orcapen_sc_pdk/surface_epr_corrections/literature_central_w10um_g10um.json \\
        --output-dir runs/w10_validation

The output directory gets the Q2D project, ``solve.json`` (what the project was solved from, and
when), ``result.json`` (raw integrals and AEDT reports) and ``validation.json``, which is copied to
``orcapen_sc_pdk/surface_epr_corrections/validation/`` under the record's file name.

Every number must belong to the inputs it is labelled with, so each path checks them first:
``--reuse-solved-project`` integrates the project already solved in that directory again without
solving, and ``--from-result`` writes ``validation.json`` from a run's ``result.json`` without
AEDT; both refuse, naming the differing fields, unless the stored inputs (record, section, film
mesh, films, drawing, CG settings, cores and AEDT version) equal those of ``--record`` and the
command line. The provenance keeps the solve's own commit and time apart from this run's.
"""

from __future__ import annotations

import argparse
import dataclasses
import datetime
import json
import math
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import q2d_surface_epr_edge_factor as edge_factor

REGION = "Region"  # PyAEDT's create_region name for the region the record script draws
VACUUM_PERMITTIVITY_F_PER_M = 8.8541878188e-12  # CODATA 2022
CAPACITANCE_UNITS_F = {"F": 1.0, "nF": 1e-9, "pF": 1e-12, "fF": 1e-15}
ISSUE = "https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/issues/110"
SCRIPT = "scripts/q2d_surface_epr_validation.py"
SOLVE_FILE = "solve.json"  # next to the saved project, written once its solve has finished
MODEL_NOTES = {
    "purpose": (
        "Validation data for scgsim#330 acceptance (b): 2D whole-face film energies and the "
        "bands at every metal edge, to compare with 3D participations. The record's factors "
        "come from the record's own solve and are not changed or recomputed from this file."
    ),
    "section": (
        "The record variant's section, films, film mesh and CG settings, read from the record. "
        "Its drawing is the record script's, with the films at each strip's outer metal end "
        "also cut into bands: MS and MA top take near [0, x0/2) and middle [x0/2, x0) from the "
        "outer end into the metal, SA the same bands from the outer end out over the open "
        "substrate, and the rest keeps the far object's name. The outer MA side wall was "
        "already its own object."
    ),
    "mesh": (
        "The length mesh of the record variant covers every band object at all four edges "
        "(near, middle and MA side wall); the far, gap and outer films are refined only by the "
        "adaptive passes."
    ),
    "why_a_new_solve": (
        "The record's saved project holds the outer-edge films inside the far objects, so their "
        "bands need new objects and a new solve. Every number in this file comes from this one "
        "solve; factors_this_solve shows how close it stays to the record."
    ),
    "field": (
        "CG (electrostatic) solution, 1 V on Signal with Ground as reference, at the last "
        "adaptive pass; raw unsmoothed area integral of Re(E . conj E) over each object, as the "
        "record's band_integrals_V2."
    ),
    "energy": (
        "Energy per metre of line of each object: (1/2) eps0 eps_r times its integral. "
        "whole_face sums every film object of one interface type. total_energy is (1/2) C V^2 "
        "with V = 1 V and C = C(Signal, Signal) of this solve, the energy AEDT itself reports at "
        "the last pass (passes). participation = energy / total_energy. object_sum_check sums "
        "the energy of every dielectric object (films, substrate and the region) as a check; "
        "the pec conductors are solved on their boundary and hold no field."
    ),
    "region": (
        "The region object the record script creates (PyAEDT create_region): everything above "
        "the substrate face that is not metal or film, with the material AEDT reports for it."
    ),
    "region_integral": (
        "Not yet explained: the region object's integral comes out far below the energy the "
        "air above the substrate should hold, so the sum over all objects falls short of "
        "total_energy (object_sum_check). It is reported as computed, not adjusted, and is used "
        "for neither total_energy nor participation."
    ),
}


@dataclass(frozen=True)
class OuterEdge:
    """A strip's metal end away from the gap, and the direction (+1 or -1 in x) into its metal."""

    name: str
    metal: str
    facing_edge: str  # the record's name for the same strip's edge at the gap
    x_um: float
    into_metal: float


def main() -> None:
    arguments = parse_arguments()
    record_path = Path(arguments.record).resolve()
    record = json.loads(record_path.read_text(encoding="utf-8"))
    section_record = record["cross_sections"][0]
    variant = record_variant(section_record)
    films = section_record["materials"]
    solver = record_solver(section_record, arguments.cores)
    rectangles, bands = draw_validation_section(variant.section, films)
    inputs = solve_inputs(record, rectangles, bands, solver, arguments.aedt_version)
    output_dir = Path(arguments.output_dir).resolve()
    if arguments.from_result:
        result_path = Path(arguments.from_result).resolve()
        solved = json.loads(result_path.read_text(encoding="utf-8"))
        check_stored_inputs(solved.get("inputs"), inputs, result_path.name)
        output_dir.mkdir(parents=True, exist_ok=True)
    else:
        solved = solve_and_record(
            arguments, inputs, variant, rectangles, bands, films, solver, output_dir
        )
        edge_factor.write_json(output_dir / "result.json", solved)
    payload = validation_payload(
        solved, rectangles, bands, films, record, record_path.name, arguments.source_commit
    )
    edge_factor.write_json(output_dir / "validation.json", payload)


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--record", required=True, help="the edge-factor record to validate")
    parser.add_argument("--output-dir", required=True, help="new directory for project and JSON")
    parser.add_argument("--aedt-version", default="2024.2")
    parser.add_argument("--cores", type=int, default=8)
    parser.add_argument("--source-commit", default="", help="git commit of this script's checkout")
    parser.add_argument(
        "--reuse-solved-project",
        action="store_true",
        help="integrate the project solved in --output-dir from the same inputs, without solving",
    )
    parser.add_argument(
        "--from-result",
        help="write validation.json from a run's result.json of the same inputs, without AEDT",
    )
    return parser.parse_args()


def solve_inputs(
    record: dict[str, Any],
    rectangles: list[edge_factor.Rectangle],
    bands: dict[str, dict[str, dict[str, list[str]]]],
    solver: edge_factor.SolverSettings,
    aedt_version: str,
) -> dict[str, Any]:
    """Everything the validation solve depends on and its numbers are labelled with, as JSON."""
    section_record = record["cross_sections"][0]
    variant = record_variant(section_record)
    inputs = {
        "record_id": record["producer"]["record_id"],
        "design": validation_design(variant),
        "section": dataclasses.asdict(variant.section),
        "film_mesh_um": variant.film_mesh_um,
        "films": section_record["materials"],
        "drawing": {
            "rectangles": [dataclasses.asdict(rectangle) for rectangle in rectangles],
            "bands": bands,
        },
        "solver": dataclasses.asdict(solver),
        "aedt_version": aedt_version,
    }
    # Through JSON, so tuples become lists and compare equal to a stored copy.
    return json.loads(json.dumps(inputs))


def solve_and_record(
    arguments: argparse.Namespace,
    inputs: dict[str, Any],
    variant: edge_factor.Variant,
    rectangles: list[edge_factor.Rectangle],
    bands: dict[str, dict[str, dict[str, list[str]]]],
    films: dict[str, dict[str, Any]],
    solver: edge_factor.SolverSettings,
    output_dir: Path,
) -> dict[str, Any]:
    """Solve, or reuse the project solved from the same inputs, and integrate, with provenance.

    ``solve`` keeps the solve's own commit, time and duration, so a reuse run cannot relabel an
    older solution; the top-level commit and time are this run's.
    """
    started = time.perf_counter()
    if arguments.reuse_solved_project:
        solve = reusable_solve(output_dir, inputs)
    else:
        output_dir.mkdir(parents=True, exist_ok=False)
        solve = None
    solved = solve_and_integrate(
        variant,
        rectangles,
        bands,
        films,
        solver,
        arguments.aedt_version,
        output_dir,
        inputs=inputs,
        source_commit=arguments.source_commit,
        solve=solve,
    )
    solved["inputs"] = inputs
    solved["solver"] = edge_factor.solver_payload(solver, arguments.aedt_version)
    solved["wall_time_s"] = time.perf_counter() - started
    solved["computed_utc"] = utc_now()
    solved["source_commit"] = arguments.source_commit
    solved["machine"] = f"lab workstation, AEDT {arguments.aedt_version}"
    return solved


def reusable_solve(output_dir: Path, inputs: dict[str, Any]) -> dict[str, Any]:
    """The stored solve of the project in output_dir, once its inputs equal this run's."""
    solve_file = output_dir / SOLVE_FILE
    if not solve_file.is_file():
        raise ValueError(
            f"{output_dir} holds no {SOLVE_FILE}, so its project cannot be matched to --record; "
            "solve again in a new directory."
        )
    stored = json.loads(solve_file.read_text(encoding="utf-8"))
    check_stored_inputs(stored.get("inputs"), inputs, SOLVE_FILE)
    return stored["solve"]


def check_stored_inputs(stored: Any, expected: dict[str, Any], source: str) -> None:
    """Refuse numbers whose stored inputs are missing or differ from --record and the CLI."""
    if stored is None:
        raise ValueError(
            f"{source} names no inputs, so it cannot be matched to --record; solve again in a "
            "new directory."
        )
    differing = differing_fields(stored, expected)
    if differing:
        shown = ", ".join(differing[:8])
        if len(differing) > 8:
            shown += f" and {len(differing) - 8} more"
        raise ValueError(
            f"{source} was not solved from record {expected['record_id']} with these settings: "
            f"{shown} differ."
        )


def differing_fields(stored: Any, expected: Any, path: str = "") -> list[str]:
    """Paths of the differing values, down through objects, such as films.MS.relative_permittivity.

    A list is one value (the drawn rectangles), so a changed section names it once.
    """
    if isinstance(stored, dict) and isinstance(expected, dict):
        keys = [*expected, *(key for key in stored if key not in expected)]
        return [
            field
            for key in keys
            for field in differing_fields(
                stored.get(key), expected.get(key), f"{path}.{key}" if path else key
            )
        ]
    return [] if stored == expected else [path]


def utc_now() -> str:
    return datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds")


def validation_design(variant: edge_factor.Variant) -> str:
    """The Q2D design name of the validation solve of a record variant."""
    return f"{variant.design}_outer_edge_bands"


def record_variant(section_record: dict[str, Any]) -> edge_factor.Variant:
    """The record's variant: its section on the record domain and its film mesh length."""
    solved = next(
        variant
        for variant in section_record["variants"]
        if variant["design"] == section_record["record_variant"]
    )
    section = edge_factor.CrossSection(
        width_um=section_record["conductor_width_um"],
        gap_um=section_record["gap_um"],
        film_um=section_record["film_thickness_um"],
        metal_um=section_record["metal_thickness_um"],
        domain_um=solved["domain_um"],
    )
    return edge_factor.Variant(section, solved["film_mesh_max_length_um"], "validation")


def record_solver(section_record: dict[str, Any], cores: int) -> edge_factor.SolverSettings:
    """The record's CG adaptive settings, with the cores this run may use."""
    settings = section_record["solver"]
    return edge_factor.SolverSettings(
        max_passes=settings["cg_max_passes"],
        min_passes=settings["cg_min_passes"],
        min_converged_passes=settings["cg_min_converged_passes"],
        percent_error=settings["cg_percent_error"],
        percent_refinement=settings["cg_percent_refinement"],
        cores=cores,
        adaptive_frequency=settings["adaptive_frequency"],
    )


def outer_edges(section: edge_factor.CrossSection) -> tuple[OuterEdge, OuterEdge]:
    """The outer metal ends: Signal spans x in [-w, 0] and Ground x in [g, g + w]."""
    w, g = section.width_um, section.gap_um
    return (
        OuterEdge("signal_outer_edge", "Signal", "signal_edge", -w, 1.0),
        OuterEdge("ground_outer_edge", "Ground", "ground_edge", g + w, -1.0),
    )


def draw_validation_section(
    section: edge_factor.CrossSection, films: dict[str, dict[str, Any]]
) -> tuple[list[edge_factor.Rectangle], dict[str, dict[str, dict[str, list[str]]]]]:
    """The record's rectangles and bands, with the films at each outer metal end cut into bands.

    Each outer edge adds an entry to the bands, shaped like the facing edges' entries.
    """
    rectangles, bands = edge_factor.draw_cross_section(section, films)
    by_name = {rectangle.name: rectangle for rectangle in rectangles}
    pieces: dict[str, list[edge_factor.Rectangle]] = {}
    for edge in outer_edges(section):
        edge_pieces, bands[edge.name] = _cut_outer_edge(edge, by_name)
        pieces.update(edge_pieces)
    cut = [piece for rectangle in rectangles for piece in pieces.get(rectangle.name, [rectangle])]
    return cut, bands


def _cut_outer_edge(
    edge: OuterEdge, by_name: dict[str, edge_factor.Rectangle]
) -> tuple[dict[str, list[edge_factor.Rectangle]], dict[str, dict[str, list[str]]]]:
    # (far object that reaches the outer end, direction from the end into it, band name prefix)
    far_films = {
        "MS": (f"MS_{edge.facing_edge}_far", edge.into_metal, f"MS_{edge.name}"),
        "MA": (f"MA_{edge.facing_edge}_top_far", edge.into_metal, f"MA_{edge.name}_top"),
        "SA": (f"SA_{edge.metal}_outer", -edge.into_metal, f"SA_{edge.name}"),
    }
    pieces = {}
    bands = {}
    for interface_type, (far_name, direction, prefix) in far_films.items():
        far = by_name[far_name]
        near, middle, rest = _spans_from_end(far, edge.x_um, direction)
        pieces[far_name] = [
            dataclasses.replace(far, name=f"{prefix}_near", x_um=near),
            dataclasses.replace(far, name=f"{prefix}_middle", x_um=middle),
            dataclasses.replace(far, x_um=rest),
        ]
        bands[interface_type] = {
            "near": [f"{prefix}_near"],
            "middle": [f"{prefix}_middle"],
            "sidewall": [],
        }
    bands["MA"]["sidewall"] = [f"MA_{edge.metal}_outer_sidewall"]
    return pieces, bands


def _spans_from_end(
    rectangle: edge_factor.Rectangle, end_x: float, direction: float
) -> tuple[tuple[float, float], ...]:
    """x spans at [0, x0/2), [x0/2, x0) and [x0, length) from end_x, going along direction."""
    length = rectangle.x_um[1] - rectangle.x_um[0]

    def span(start: float, stop: float) -> tuple[float, float]:
        ends = (end_x + direction * start, end_x + direction * stop)
        return (min(ends), max(ends))

    whole = span(0.0, length)
    if length <= edge_factor.OUTER_MARGIN_UM or not all(map(math.isclose, whole, rectangle.x_um)):
        raise ValueError(f"{rectangle.name} does not run more than x0 from x = {end_x} um.")
    return (
        span(0.0, edge_factor.INNER_MARGIN_UM),
        span(edge_factor.INNER_MARGIN_UM, edge_factor.OUTER_MARGIN_UM),
        span(edge_factor.OUTER_MARGIN_UM, length),
    )


def solve_and_integrate(
    variant: edge_factor.Variant,
    rectangles: list[edge_factor.Rectangle],
    bands: dict[str, dict[str, dict[str, list[str]]]],
    films: dict[str, dict[str, Any]],
    solver: edge_factor.SolverSettings,
    aedt_version: str,
    output_dir: Path,
    inputs: dict[str, Any],
    source_commit: str,
    solve: dict[str, Any] | None,
) -> dict[str, Any]:
    """Solve the validation design, or reopen it solved when ``solve`` is given, and integrate.

    A fresh solve writes ``solve.json`` next to the project once it has finished: the inputs it
    was solved from and the solve's commit, time and duration.
    """
    # PyAEDT is installed only where AEDT runs; tests load this script's drawing without it.
    from ansys.aedt.core import Desktop, Q2d

    design = validation_design(variant)
    project_path = output_dir / f"validation_{variant.section.name}.aedt"
    dielectric_materials = {properties["material"] for properties in films.values()}
    objects = [rect.name for rect in rectangles if rect.material in dielectric_materials]
    with Desktop(version=aedt_version, non_graphical=True, new_desktop=True, close_on_exit=True):
        q2d = Q2d(project=str(project_path), design=design, solution_type="Open")
        if solve is None:
            solve_time_s = edge_factor.build_and_solve(
                q2d, films, rectangles, bands, variant, solver
            )
            q2d.save_project()
            solve = {
                "source_commit": source_commit,
                "computed_utc": utc_now(),
                "solve_wall_time_s": solve_time_s,
                "aedt_version": q2d.odesktop.GetVersion(),
            }
            edge_factor.write_json(output_dir / SOLVE_FILE, {"inputs": inputs, "solve": solve})
        work_dir = output_dir / design
        work_dir.mkdir(exist_ok=True)
        variation = edge_factor.excite_signal(q2d, solver)
        region_material = q2d.modeler[REGION].material_name
        solved = {
            "design": design,
            "aedt_version": q2d.odesktop.GetVersion(),
            "solve": solve,
            "region": {
                "material": region_material,
                "relative_permittivity": float(q2d.materials[region_material].permittivity.value),
            },
            "object_integrals_V2": {
                name: edge_factor.film_integral(q2d, name, variation, work_dir)
                for name in [*objects, REGION]
            },
            "capacitance_per_length": edge_factor.signal_capacitance(q2d),
            "reports": edge_factor.export_solver_reports(q2d, work_dir),
        }
        q2d.save_project()
    return solved


def validation_payload(
    solved: dict[str, Any],
    rectangles: list[edge_factor.Rectangle],
    bands: dict[str, dict[str, dict[str, list[str]]]],
    films: dict[str, dict[str, Any]],
    record: dict[str, Any],
    record_file: str,
    payload_commit: str,
) -> dict[str, Any]:
    """The validation file: objects, whole-face energies, total energy, bands and the record's F.

    ``payload_commit`` is the commit of the script that writes this file. ``solved`` carries the
    commit and time of the run that integrated it and, under ``solve``, those of its solve.
    """
    objects = object_table(solved, rectangles, films)
    capacitance = solved["capacitance_per_length"]
    # (1/2) C V^2 at V = 1 V: the energy AEDT itself reports for the solution.
    total_energy = 0.5 * capacitance["value"] * CAPACITANCE_UNITS_F[capacitance["unit"]]
    object_sum = sum(entry["energy_J_per_m"] for entry in objects.values())
    integrals = {name: entry["integral_V2"] for name, entry in objects.items()}
    band_integrals = {
        edge: {
            interface_type: {
                band: sum(integrals[name] for name in names) for band, names in kinds.items()
            }
            for interface_type, kinds in edge_bands.items()
        }
        for edge, edge_bands in bands.items()
    }
    return {
        "record": record_file,
        "record_id": record["producer"]["record_id"],
        "record_variant": record["cross_sections"][0]["record_variant"],
        "model": MODEL_NOTES,
        "design": solved["design"],
        "solver": solved["solver"],
        "aedt_version": solved["aedt_version"],
        "solve_wall_time_s": solved["solve"]["solve_wall_time_s"],
        "passes": solved["reports"]["passes"],
        "capacitance_per_length": capacitance,
        "total_energy_J_per_m": total_energy,
        "object_sum_check": {
            "energy_J_per_m": object_sum,
            "relative_to_total_energy": object_sum / total_energy - 1.0,
            "region_energy_J_per_m": objects[REGION]["energy_J_per_m"],
            "note": MODEL_NOTES["region_integral"],
        },
        "whole_face": whole_face(objects, total_energy),
        "band_integrals_V2": band_integrals,
        "factors_this_solve": edge_factor.edge_factors(band_integrals),
        "record_factors": {
            factor["interface_type"]: factor["factor"] for factor in record["factors"]
        },
        "objects": objects,
        "producer": {
            "name": "OrcaPen SC PDK",
            "issue": ISSUE,
            "script": SCRIPT,
            "source_commit": solved["source_commit"],
            "solve_source_commit": solved["solve"]["source_commit"],
            "payload_source_commit": payload_commit,
            "machine": solved["machine"],
            "computed_utc": solved["computed_utc"],
            "solve_computed_utc": solved["solve"]["computed_utc"],
            "wall_time_s": solved["wall_time_s"],
        },
    }


def object_table(
    solved: dict[str, Any],
    rectangles: list[edge_factor.Rectangle],
    films: dict[str, dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    """Every integrated object: its kind (film type, substrate or region), extents and energy."""
    kinds = {properties["material"]: kind for kind, properties in films.items()}
    integrals = solved["object_integrals_V2"]
    table = {
        rectangle.name: {
            "kind": kinds[rectangle.material],
            "x_um": list(rectangle.x_um),
            "y_um": list(rectangle.y_um),
            "relative_permittivity": films[kinds[rectangle.material]]["relative_permittivity"],
            "integral_V2": integrals[rectangle.name],
        }
        for rectangle in rectangles
        if rectangle.material in kinds
    }
    table[REGION] = {
        "kind": "region",
        "material": solved["region"]["material"],
        "relative_permittivity": solved["region"]["relative_permittivity"],
        "integral_V2": integrals[REGION],
    }
    for entry in table.values():
        entry["energy_J_per_m"] = (
            0.5
            * VACUUM_PERMITTIVITY_F_PER_M
            * entry["relative_permittivity"]
            * entry["integral_V2"]
        )
    return table


def whole_face(objects: dict[str, dict[str, Any]], total_energy: float) -> dict[str, Any]:
    """Each interface type over every film object: integral, energy and participation."""
    summary = {}
    for interface_type in edge_factor.INTERFACE_PRESETS:
        members = [entry for entry in objects.values() if entry["kind"] == interface_type]
        energy = sum(entry["energy_J_per_m"] for entry in members)
        summary[interface_type] = {
            "objects": len(members),
            "integral_V2": sum(entry["integral_V2"] for entry in members),
            "energy_J_per_m": energy,
            "participation": energy / total_energy,
        }
    return summary


if __name__ == "__main__":
    main()
