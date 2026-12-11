"""Compute the Wang 2015 edge-correction factors F_MA, F_MS and F_SA on an AEDT Q2D cross-section.

This script owns one research computation: a metal-gap-metal cross-section drawn with explicit
LiteratureCentral MA/MS/SA films and the PDK metal thickness, its electrostatic (CG) solve in AEDT
2D Extractor (Q2D), the |E|^2 integrals over the film bands at the two facing metal edges, and the
factors and record built from them. It does not own the record schema (SCGSim
``scgsim.surface-epr-correction.v1``) or how a solver result applies the factors.

Definition (C. Wang et al., Appl. Phys. Lett. 107, 162601 (2015), supplement Eqs. S3-S4; F_SA by
Smirnov et al., arXiv:2311.16794, Eq. S5). With x the distance from a facing metal edge and
x0 = 1 um:

    F_tau = integral over [0, x0) / integral over [x0/2, x0) of |E|^2 in the film of type tau

MS is measured under the metal, MA on the metal's top face and SA from the metal edge out into the
gap. F_MA's numerator also holds the side-wall film (Eq. S4: x in [-t, 0], z in [0, h + t]). The
permittivity is constant inside each film, so the |E|^2 ratio is the film-energy ratio.

Run where AEDT is installed, in an environment with PyAEDT (``pyaedt``, imported as
``ansys.aedt.core``) and this package:

    python scripts/q2d_surface_epr_edge_factor.py --width-um 10 --gap-um 10 --output-dir runs/w10

Each variant is one Q2D design in one project: one per film mesh length on the main domain (the
mesh study), and one per extra domain size at the finest mesh (the domain check). The script writes
``result.json`` (band integrals, factors, solver settings and AEDT reports of every variant) and
``record.json`` (the ``scgsim.surface-epr-correction.v1`` record from the finest mesh on the main
domain) to the output directory.

The domain is smaller than the PDK stack (500 um Si under 1000 um vacuum) because AEDT 2024.2 Q2D
cannot solve the 2 nm films in a large model: with w = g = 10 um the CG solve stops with "Couldn't
find perimeter of closed object" at a domain of 80 um or more and runs at 60 um or less. The
domain check measures how much F still depends on it.
"""

from __future__ import annotations

import argparse
import datetime
import json
import time
from dataclasses import dataclass
from importlib.metadata import version as installed_version
from pathlib import Path
from typing import TYPE_CHECKING, Any

from orcapen_sc_pdk import get_interface_preset_records, get_material_records
from orcapen_sc_pdk.tech import METAL_THICKNESS_UM

if TYPE_CHECKING:
    from ansys.aedt.core import Q2d

SCHEMA_VERSION = "scgsim.surface-epr-correction.v1"
DEFINITION = "wang2015-edge-factor.v1"
INTERFACE_PRESETS = {
    "MA": "LiteratureCentral_MA",
    "MS": "LiteratureCentral_MS",
    "SA": "LiteratureCentral_SA",
}
INNER_MARGIN_UM = 0.5  # x0 / 2
OUTER_MARGIN_UM = 1.0  # x0
EDGES = ("signal_edge", "ground_edge")
SOLUTION = "Setup1 : LastAdaptive"
MODEL_NOTES = {
    "layout": (
        "Two strips of width w (Signal at x in [-w, 0], Ground at x in [g, g + w]) across a gap g. "
        "Films: MS under the metal and SA on the open substrate, both in y in [-t, 0]; MA on the "
        "metal top in y in [h, h + t] and on each metal end as a side wall t wide, y in [0, h + t]."
    ),
    "bands": (
        "Distances from each facing edge (x = 0 and x = g): near [0, x0/2), middle [x0/2, x0). MS "
        "and MA run into the metal, SA into the gap starting at the metal edge (under the MA side "
        "wall). F = (near + middle + side wall) / middle; only MA has a side wall."
    ),
    "factor_edges": (
        "The record's F sums each band over both facing edges; factors per edge are listed for "
        "each variant."
    ),
    "field": (
        "CG (electrostatic) solution, 1 V on Signal with Ground as reference; raw unsmoothed area "
        "integral of Re(E . conj E) over each film object at the last adaptive pass."
    ),
    "conductors": "Perfect conductor (pec), solved on the boundary.",
    "capacitance": "C(Signal, Signal) per metre of line, as Q2D reports it (design length 1 m).",
    "materials": (
        "Relative permittivity only; no loss tangent or conductivity is set, so the CG field is "
        "purely electrostatic."
    ),
    "region": (
        "Air region domain_um above the substrate face (PyAEDT create_region assigns AEDT's "
        "'air', relative permittivity 1.0006; vacuum_height_um is its height); substrate "
        "domain_um thick; both reach domain_um past each strip's outer end. The region's outer "
        "edge keeps the AEDT Q2D Open default; no boundary is assigned."
    ),
    "domain_limit": (
        'AEDT 2024.2 Q2D stops with "Couldn\'t find perimeter of closed object" when the 2 nm '
        "films sit in a large model (w = g = 10 um: domain 80 um or more fails, 60 um or less "
        "runs), so the PDK stack (500 um Si, 1000 um vacuum) is not drawn. The domain_check "
        "variants show how F depends on the domain."
    ),
}


@dataclass(frozen=True)
class Rectangle:
    """One drawn object: AEDT material and extents in um (x across the section, y up the stack)."""

    name: str
    material: str
    x_um: tuple[float, float]
    y_um: tuple[float, float]


@dataclass(frozen=True)
class CrossSection:
    """Two metal strips of width w facing each other across a gap g on a substrate.

    The substrate is ``domain_um`` thick, the air region above it ``domain_um`` high, and both reach
    ``domain_um`` past each strip's outer end.
    """

    width_um: float
    gap_um: float
    film_um: float
    metal_um: float
    domain_um: float

    @property
    def name(self) -> str:
        return f"w{self.width_um:g}um_g{self.gap_um:g}um"


@dataclass(frozen=True)
class Variant:
    """One Q2D design: the section it draws and the film mesh length, and why it is solved."""

    section: CrossSection
    film_mesh_um: float
    role: str  # "mesh_study" on the main domain, "domain_check" on another domain

    @property
    def design(self) -> str:
        nanometres = f"{self.film_mesh_um * 1000:g}".replace(".", "p")
        return f"{self.section.name}_domain_{self.section.domain_um:g}um_film_mesh_{nanometres}nm"


@dataclass(frozen=True)
class SolverSettings:
    """CG adaptive controls shared by every mesh variant, and the cores the solve may use."""

    max_passes: int
    min_passes: int
    min_converged_passes: int
    percent_error: float
    percent_refinement: float
    cores: int
    adaptive_frequency: str = "1GHz"


def main() -> None:
    arguments = parse_arguments()
    section = cross_section_from_pdk(arguments.width_um, arguments.gap_um, arguments.domain_um)
    films = film_properties_from_pdk()
    finest_mesh_um = min(arguments.film_mesh_um)
    variants = [Variant(section, mesh, "mesh_study") for mesh in arguments.film_mesh_um] + [
        Variant(
            cross_section_from_pdk(arguments.width_um, arguments.gap_um, domain_um),
            finest_mesh_um,
            "domain_check",
        )
        for domain_um in arguments.domain_check_um
    ]
    check_one_design_per_variant(variants)
    solver = SolverSettings(
        max_passes=arguments.max_passes,
        min_passes=arguments.min_passes,
        min_converged_passes=2,
        percent_error=arguments.percent_error,
        percent_refinement=30.0,
        cores=arguments.cores,
    )
    output_dir = Path(arguments.output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=False)
    started = time.perf_counter()
    solved = solve_variants(variants, films, solver, arguments.aedt_version, output_dir)
    result = {
        "cross_section": section_payload(section, films),
        "solver": solver_payload(solver, arguments.aedt_version),
        "bands": draw_cross_section(section, films)[1],
        "variants": solved,
        "wall_time_s": time.perf_counter() - started,
        "computed_utc": datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds"),
        "aedt_version": arguments.aedt_version,
        "source_commit": arguments.source_commit,
    }
    write_json(output_dir / "result.json", result)
    write_json(output_dir / "record.json", correction_record(result, films, section))


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--width-um", type=float, required=True, help="strip width w")
    parser.add_argument("--gap-um", type=float, required=True, help="gap g between the strips")
    parser.add_argument("--output-dir", required=True, help="new directory for project and JSON")
    parser.add_argument("--aedt-version", default="2024.2")
    parser.add_argument("--cores", type=int, default=8)
    parser.add_argument(
        "--film-mesh-um",
        type=float,
        nargs="+",
        default=[0.002, 0.001, 0.0005],
        help="maximum element length in the edge-band films, one Q2D design per value",
    )
    parser.add_argument(
        "--domain-um",
        type=float,
        default=40.0,
        help="substrate thickness, air-region height and lateral padding of the main domain",
    )
    parser.add_argument(
        "--domain-check-um",
        type=float,
        nargs="*",
        default=[20.0],
        help="other domain sizes, each solved once at the finest film mesh",
    )
    parser.add_argument("--max-passes", type=int, default=20)
    parser.add_argument("--min-passes", type=int, default=6)
    parser.add_argument("--percent-error", type=float, default=0.01)
    parser.add_argument("--source-commit", default="", help="git commit of this script's checkout")
    return parser.parse_args()


def check_one_design_per_variant(variants: list[Variant]) -> None:
    """Refuse variants that share a Q2D design name.

    A repeated film mesh, or a domain check on the main domain, would reopen the solved design
    and draw into it again, so one variant's numbers would carry another's label.
    """
    designs = [variant.design for variant in variants]
    repeated = sorted({design for design in designs if designs.count(design) > 1})
    if repeated:
        raise ValueError(f"These variants would share one Q2D design: {', '.join(repeated)}.")


def cross_section_from_pdk(width_um: float, gap_um: float, domain_um: float) -> CrossSection:
    """The section with the PDK metal thickness and the LiteratureCentral film thickness."""
    film_thicknesses = {
        get_interface_preset_records()[preset]["thickness"] for preset in INTERFACE_PRESETS.values()
    }
    if len(film_thicknesses) != 1:
        raise ValueError(f"The three films must share one thickness; found {film_thicknesses}.")
    return CrossSection(
        width_um=width_um,
        gap_um=gap_um,
        film_um=film_thicknesses.pop(),
        metal_um=METAL_THICKNESS_UM,
        domain_um=domain_um,
    )


def film_properties_from_pdk() -> dict[str, dict[str, Any]]:
    """Each film's preset, thickness (um) and relative permittivity, and the substrate's."""
    presets = get_interface_preset_records()
    films = {
        interface_type: {
            "preset": preset,
            "thickness_um": presets[preset]["thickness"],
            "relative_permittivity": presets[preset]["permittivity"],
            "material": f"orcapen_{preset}",
        }
        for interface_type, preset in INTERFACE_PRESETS.items()
    }
    films["substrate"] = {
        "preset": "Si",
        "relative_permittivity": get_material_records()["Si"]["relative_permittivity"],
        "material": "orcapen_Si",
    }
    return films


def draw_cross_section(
    section: CrossSection, films: dict[str, dict[str, Any]]
) -> tuple[list[Rectangle], dict[str, dict[str, dict[str, list[str]]]]]:
    """Every rectangle of the section, and which film objects form each band at each facing edge.

    The signal strip spans x in [-w, 0] and the ground strip x in [g, g + w], so the facing edges
    are x = 0 and x = g. Films lie in y in [-t, 0] (MS under metal, SA elsewhere), on the metal top
    in y in [h, h + t], and on each metal end as a side wall in y in [0, h + t]. Bands are cut at
    x0/2 and x0 from each facing edge; the remaining film is drawn as one "far" object.
    """
    w, g, t = section.width_um, section.gap_um, section.film_um
    pad = section.domain_um
    material = {key: value["material"] for key, value in films.items()}
    rectangles = [
        Rectangle("Substrate", material["substrate"], (-w - pad, g + w + pad), (-pad, -t)),
        Rectangle("SA_gap_far", material["SA"], (OUTER_MARGIN_UM, g - OUTER_MARGIN_UM), (-t, 0.0)),
    ]
    bands: dict[str, dict[str, dict[str, list[str]]]] = {}
    # (edge name, metal name, facing-edge x, direction from the edge into the metal)
    for edge, metal, edge_x, into_metal in (
        ("signal_edge", "Signal", 0.0, -1.0),
        ("ground_edge", "Ground", g, 1.0),
    ):
        strip, strip_bands = _draw_strip(edge, metal, edge_x, into_metal, section, material)
        rectangles.extend(strip)
        bands[edge] = strip_bands
    return rectangles, bands


def _draw_strip(
    edge: str,
    metal: str,
    edge_x: float,
    into_metal: float,
    section: CrossSection,
    material: dict[str, str],
) -> tuple[list[Rectangle], dict[str, dict[str, list[str]]]]:
    w, t, h = section.width_um, section.film_um, section.metal_um
    top = round(h + t, 9)  # avoid 0.10200000000000001 in the drawn extents
    outer_x = edge_x + into_metal * w

    def span(origin: float, direction: float, start: float, stop: float) -> tuple[float, float]:
        ends = (origin + direction * start, origin + direction * stop)
        return (min(ends), max(ends))

    near = (0.0, INNER_MARGIN_UM)
    middle = (INNER_MARGIN_UM, OUTER_MARGIN_UM)
    far = (OUTER_MARGIN_UM, w)
    rectangles = [Rectangle(metal, "pec", span(edge_x, into_metal, 0.0, w), (0.0, h))]
    for band, (start, stop) in (("near", near), ("middle", middle), ("far", far)):
        under = span(edge_x, into_metal, start, stop)
        rectangles.append(Rectangle(f"MS_{edge}_{band}", material["MS"], under, (-t, 0.0)))
        rectangles.append(Rectangle(f"MA_{edge}_top_{band}", material["MA"], under, (h, top)))
    for band, (start, stop) in (("near", near), ("middle", middle)):
        gap_side = span(edge_x, -into_metal, start, stop)
        rectangles.append(Rectangle(f"SA_{edge}_{band}", material["SA"], gap_side, (-t, 0.0)))
    # Side walls own the top corner caps (Eq. S4 integrates z from 0 to h + t).
    rectangles.append(
        Rectangle(
            f"MA_{edge}_sidewall", material["MA"], span(edge_x, -into_metal, 0.0, t), (0.0, top)
        )
    )
    rectangles.append(
        Rectangle(
            f"MA_{metal}_outer_sidewall",
            material["MA"],
            span(outer_x, into_metal, 0.0, t),
            (0.0, top),
        )
    )
    rectangles.append(
        Rectangle(
            f"SA_{metal}_outer",
            material["SA"],
            span(outer_x, into_metal, 0.0, section.domain_um),
            (-t, 0.0),
        )
    )
    bands = {
        "MS": {"near": [f"MS_{edge}_near"], "middle": [f"MS_{edge}_middle"], "sidewall": []},
        "MA": {
            "near": [f"MA_{edge}_top_near"],
            "middle": [f"MA_{edge}_top_middle"],
            "sidewall": [f"MA_{edge}_sidewall"],
        },
        "SA": {"near": [f"SA_{edge}_near"], "middle": [f"SA_{edge}_middle"], "sidewall": []},
    }
    return rectangles, bands


def solve_variants(
    variants: list[Variant],
    films: dict[str, dict[str, Any]],
    solver: SolverSettings,
    aedt_version: str,
    output_dir: Path,
) -> list[dict[str, Any]]:
    """Build, solve and integrate every variant as one Q2D design, in one AEDT session."""
    # PyAEDT is installed only where AEDT runs; tests load this script's drawing without it.
    from ansys.aedt.core import Desktop, Q2d

    project_path = output_dir / f"edge_factor_{variants[0].section.name}.aedt"
    solved = []
    with Desktop(version=aedt_version, non_graphical=True, new_desktop=True, close_on_exit=True):
        for variant in variants:
            rectangles, bands = draw_cross_section(variant.section, films)
            q2d = Q2d(project=str(project_path), design=variant.design, solution_type="Open")
            solve_time_s = build_and_solve(q2d, films, rectangles, bands, variant, solver)
            variant_dir = output_dir / variant.design
            variant_dir.mkdir()
            integrals = band_integrals(q2d, bands, solver, variant_dir)
            solved.append(
                {
                    "design": variant.design,
                    "role": variant.role,
                    "domain_um": variant.section.domain_um,
                    "film_mesh_max_length_um": variant.film_mesh_um,
                    "aedt_version": q2d.odesktop.GetVersion(),
                    "solve_wall_time_s": solve_time_s,
                    "capacitance_per_length": signal_capacitance(q2d),
                    "reports": export_solver_reports(q2d, variant_dir),
                    "band_integrals": integrals,
                    "factors": edge_factors(integrals),
                }
            )
            q2d.save_project()
    return solved


def build_and_solve(
    q2d: Q2d,
    films: dict[str, dict[str, Any]],
    rectangles: list[Rectangle],
    bands: dict[str, dict[str, dict[str, list[str]]]],
    variant: Variant,
    solver: SolverSettings,
) -> float:
    """Build the design, save it and solve Setup1; return the solve's wall time in seconds."""
    build_design(q2d, films, rectangles, bands, variant, solver)
    q2d.save_project()
    started = time.perf_counter()
    if not q2d.analyze_setup("Setup1", cores=solver.cores):
        messages = q2d.odesktop.GetMessages(q2d.project_name, q2d.design_name, 0)
        raise RuntimeError(f"Q2D solve failed for {q2d.design_name}: {list(messages)}")
    return time.perf_counter() - started


def build_design(
    q2d: Q2d,
    films: dict[str, dict[str, Any]],
    rectangles: list[Rectangle],
    bands: dict[str, dict[str, dict[str, list[str]]]],
    variant: Variant,
    solver: SolverSettings,
) -> None:
    """Materials, rectangles, air region, conductors, edge-band mesh and the CG setup."""
    section = variant.section
    q2d.modeler.model_units = "um"
    for properties in films.values():
        if properties["material"] not in q2d.materials.material_keys:
            created = q2d.materials.add_material(properties["material"])
            created.permittivity = properties["relative_permittivity"]
    for rectangle in rectangles:
        q2d.modeler.create_rectangle(
            origin=[rectangle.x_um[0], rectangle.y_um[0]],
            sizes=[rectangle.x_um[1] - rectangle.x_um[0], rectangle.y_um[1] - rectangle.y_um[0]],
            name=rectangle.name,
            material=rectangle.material,
        )
    # The region (PyAEDT assigns AEDT's "air") reaches domain_um above the substrate face at y = 0.
    top_of_objects_um = section.metal_um + section.film_um
    q2d.modeler.create_region(
        pad_value=[0, 0, section.domain_um - top_of_objects_um, 0], pad_type="Absolute Offset"
    )
    q2d.assign_single_conductor(
        assignment=q2d.modeler["Signal"],
        name="Signal",
        conductor_type="SignalLine",
        solve_option="SolveOnBoundary",
        thickness=section.metal_um,
    )
    q2d.assign_single_conductor(
        assignment=q2d.modeler["Ground"],
        name="Ground",
        conductor_type="ReferenceGround",
        solve_option="SolveOnBoundary",
        thickness=section.metal_um,
    )
    band_objects = sorted(
        name
        for edge in bands.values()
        for kinds in edge.values()
        for names in kinds.values()
        for name in names
    )
    q2d.mesh.assign_length_mesh(
        band_objects,
        maximum_length=f"{variant.film_mesh_um}um",
        maximum_elements=None,
        name="EdgeBandFilms",
    )
    setup = q2d.create_setup(name="Setup1")
    setup.props["AdaptiveFreq"] = solver.adaptive_frequency
    setup.props["SaveFields"] = True
    setup.props["CGDataBlock"].update(
        {
            "MaxPass": solver.max_passes,
            "MinPass": solver.min_passes,
            "MinConvPass": solver.min_converged_passes,
            "PerError": solver.percent_error,
            "PerRefine": solver.percent_refinement,
        }
    )
    # Only the electrostatic (CG) solution is needed; skip the RL solve.
    setup.props["RLDataBlock"]["Included"] = False
    setup.update()


def band_integrals(
    q2d: Q2d,
    bands: dict[str, dict[str, dict[str, list[str]]]],
    solver: SolverSettings,
    work_dir: Path,
) -> dict[str, dict[str, dict[str, float]]]:
    """Integral of Re(E . conj E) over each band's film objects, per edge, type and band.

    The field is the CG solution with 1 V on Signal and Ground as the reference.
    """
    variation = excite_signal(q2d, solver)
    return {
        edge: {
            interface_type: {
                band: sum(film_integral(q2d, name, variation, work_dir) for name in names)
                for band, names in kinds.items()
            }
            for interface_type, kinds in edge_bands.items()
        }
        for edge, edge_bands in bands.items()
    }


def excite_signal(q2d: Q2d, solver: SolverSettings) -> list[str]:
    """Put 1 V on Signal, Ground as reference; return the variation the calculator writes at."""
    q2d.edit_sources(cg={"Signal": ("1V", "0deg")})
    # The setup's default intrinsics name Freq "All", which CalculatorWrite rejects.
    return ["Freq:=", solver.adaptive_frequency, "Phase:=", "0deg"]


def film_integral(q2d: Q2d, object_name: str, variation: list[str], work_dir: Path) -> float:
    """Raw (unsmoothed) area integral of Re(E . conj E) over one object, in SI units."""
    calculator = q2d.ofieldsreporter
    calculator.CalcStack("clear")
    calculator.EnterQty("E")
    calculator.CalcStack("push")
    calculator.CalcOp("Conj")
    calculator.CalcOp("Dot")
    calculator.CalcOp("Real")
    calculator.EnterSurf(object_name)
    calculator.CalcOp("Integrate")
    path = work_dir / f"{object_name}.fld"
    calculator.CalculatorWrite(str(path), ["Solution:=", SOLUTION], variation)
    calculator.CalcStack("clear")
    return float(path.read_text().strip().splitlines()[-1])


def edge_factors(integrals: dict[str, dict[str, dict[str, float]]]) -> dict[str, dict[str, float]]:
    """F per type at each facing edge and over both edges together (sums of the band integrals)."""

    def factor(bands_by_edge: list[dict[str, float]]) -> float:
        numerator = sum(b["near"] + b["middle"] + b["sidewall"] for b in bands_by_edge)
        return numerator / sum(b["middle"] for b in bands_by_edge)

    factors: dict[str, dict[str, float]] = {}
    for interface_type in INTERFACE_PRESETS:
        per_edge = {edge: [integrals[edge][interface_type]] for edge in EDGES}
        factors[interface_type] = {edge: factor(bands) for edge, bands in per_edge.items()}
        factors[interface_type]["both_edges"] = factor(
            [integrals[edge][interface_type] for edge in EDGES]
        )
    return factors


def signal_capacitance(q2d: Q2d) -> dict[str, Any]:
    """C(Signal, Signal) per unit length from the last adaptive pass, with AEDT's unit."""
    expression = "C(Signal,Signal)"
    data = q2d.post.get_solution_data(
        expressions=[expression], setup_sweep_name=SOLUTION, context="Original"
    )
    return {
        "value": float(data.get_expression_data(expression)[1][0]),
        "unit": str(data.units_data[expression]),
    }


def export_solver_reports(q2d: Q2d, work_dir: Path) -> dict[str, Any]:
    """AEDT's own CG convergence and mesh statistics, kept verbatim, and the pass table."""
    convergence = work_dir / "convergence_cg.txt"
    mesh_stats = work_dir / "mesh_stats_cg.txt"
    q2d.odesign.ExportConvergence("Setup1", "", "CG", str(convergence), True)
    q2d.odesign.ExportMeshStats("Setup1", "", "CG", str(mesh_stats))
    convergence_text = convergence.read_text(errors="replace")
    return {
        "convergence_cg": convergence_text,
        "mesh_stats_cg": mesh_stats.read_text(errors="replace"),
        "passes": convergence_passes(convergence_text),
    }


def convergence_passes(text: str) -> list[dict[str, Any]]:
    """The pass table of an AEDT Q2D CG convergence export: triangles and energy per pass."""
    rows = []
    for line in text.splitlines():
        cells = [cell.strip() for cell in line.split("|")]
        if len(cells) < 5 or not cells[0].isdigit():
            continue
        rows.append(
            {
                "pass": int(cells[0]),
                "triangles": int(cells[1]),
                "total_energy_J": float(cells[2]),
                "delta_energy_percent": None if cells[3] == "N/A" else float(cells[3]),
                "energy_error_percent": float(cells[4]),
            }
        )
    return rows


def section_payload(section: CrossSection, films: dict[str, dict[str, Any]]) -> dict[str, Any]:
    return {
        "name": section.name,
        "conductor_width_um": section.width_um,
        "gap_um": section.gap_um,
        "metal_thickness_um": section.metal_um,
        "film_thickness_um": section.film_um,
        "substrate_thickness_um": section.domain_um,
        "vacuum_height_um": section.domain_um,
        "lateral_padding_um": section.domain_um,
        "materials": films,
    }


def solver_payload(solver: SolverSettings, aedt_version: str) -> dict[str, Any]:
    return {
        "tool": f"AEDT {aedt_version} 2D Extractor (Q2D), Open solution type",
        "pyaedt": installed_version("pyaedt"),
        "orcapen_sc_pdk": installed_version("orcapen-sc-pdk"),
        "adaptive_frequency": solver.adaptive_frequency,
        "cg_max_passes": solver.max_passes,
        "cg_min_passes": solver.min_passes,
        "cg_min_converged_passes": solver.min_converged_passes,
        "cg_percent_error": solver.percent_error,
        "cg_percent_refinement": solver.percent_refinement,
        "cores": solver.cores,
    }


def correction_record(
    result: dict[str, Any], films: dict[str, dict[str, Any]], section: CrossSection
) -> dict[str, Any]:
    """The ``scgsim.surface-epr-correction.v1`` record from the finest mesh on the main domain."""
    mesh_study = [variant for variant in result["variants"] if variant["role"] == "mesh_study"]
    finest = min(mesh_study, key=lambda variant: variant["film_mesh_max_length_um"])
    return {
        "schema_version": SCHEMA_VERSION,
        "definition": DEFINITION,
        "factors": [
            {
                "interface_type": interface_type,
                "inner_margin_um": INNER_MARGIN_UM,
                "outer_margin_um": OUTER_MARGIN_UM,
                "factor": finest["factors"][interface_type]["both_edges"],
                "scope": "global",
            }
            for interface_type in INTERFACE_PRESETS
        ],
        "films": {
            interface_type: {
                "thickness_m": micrometres_to_metres(films[interface_type]["thickness_um"]),
                "relative_permittivity": films[interface_type]["relative_permittivity"],
            }
            for interface_type in INTERFACE_PRESETS
        },
        "conductor": {"thickness_m": micrometres_to_metres(section.metal_um)},
        "cross_sections": [
            {
                **result["cross_section"],
                "solver": result["solver"],
                "model": MODEL_NOTES,
                "record_variant": finest["design"],
                "record_variant_passes": finest["reports"]["passes"],
                "variants": [variant_summary(variant) for variant in result["variants"]],
                "band_integrals_V2": finest["band_integrals"],
                "computed_utc": result["computed_utc"],
            }
        ],
        "producer": producer_payload(result, section),
    }


def variant_summary(variant: dict[str, Any]) -> dict[str, Any]:
    """One solved variant as the record lists it: what it varied and the factors it gave."""
    return {
        key: variant[key]
        for key in (
            "design",
            "role",
            "domain_um",
            "film_mesh_max_length_um",
            "aedt_version",
            "capacitance_per_length",
            "solve_wall_time_s",
            "factors",
        )
    } | {"final_pass": variant["reports"]["passes"][-1]}


def producer_payload(result: dict[str, Any], section: CrossSection) -> dict[str, Any]:
    """Who computed the factors, with what, and what became of the earlier shared F."""
    return {
        "name": "OrcaPen SC PDK",
        "record_id": f"literature_central_{section.name}",
        "issue": "https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/issues/81",
        "script": "scripts/q2d_surface_epr_edge_factor.py",
        "source_commit": result["source_commit"],
        "machine": f"lab workstation, AEDT {result['aedt_version']}",
        "previous_shared_factor": {
            "status": "no source found",
            "note": (
                "No value or source for an earlier shared F was found, so this record carries "
                "no number for it. Searched: OrcaPen SC PDK git history on all branches, "
                "including the SimplePad Q2D interface example (d413d04, whose recorded run "
                "published no factor values); SCGSim 2.0.0rc12 documentation at 90fb50ef "
                "(section 'Future Q2D correction (paused)', which gives the relation "
                "p = p_ge1 + F p_0.5-1 without a value); code and Issue search across the "
                "NCUPHY-LTLab organization."
            ),
        },
    }


def micrometres_to_metres(value_um: float) -> float:
    # Through the decimal text: 0.002 um becomes 2e-09 m, not 2.0000000000000003e-09.
    return float(f"{value_um!r}e-6")


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.write_text(json.dumps(payload, indent=2, allow_nan=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
