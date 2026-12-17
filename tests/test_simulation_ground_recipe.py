"""Simulation cells take their ground from the PDK recipe and declare every conductor they draw.

SCGSim builds a face's ground from the PDK recipe: the die (`D{n}_SUBSTRATE_AREA`) minus the
face's `GROUND_MASK`, claimed by one record that names the mask layer and draws nothing. A cell
draws its signals and pads on M1 DRAW, never its ground; the rule is in
`docs/contributing/companion-layers.md#r19`.

The test finds every `@gf.cell` under `orcapen_sc_pdk/cells/simulation/` that declares
`component_semantics`, so a new cell is checked without being listed. It builds each with its
defaults and checks two things:

- Every merged polygon the cell draws on a face's M1 DRAW is read by one of its records: a
  selector point lies in it, or a ground include selects it. SCGSim reads drawn metal only
  through a record, so an unread polygon is metal the simulation silently leaves out.
- On each face whose M1 the PDK builds from the recipe, and where the cell draws or declares
  anything: the die holds the face's drawing, the ground mask covers every drawn conductor, so
  no ground is drawn on DRAW, and exactly one record claims the ground the recipe leaves. A
  mask that covers the whole die leaves no ground, and then no record may claim one.

A placement whose cell declares its own semantics is registered with SCGSim and reads its own
polygons, so the first check leaves them to that cell. The test reads only the built component
and its `info["component_semantics"]`, so it runs without SCGSim.
"""

import importlib
import inspect
import pkgutil
from dataclasses import dataclass

import gdsfactory as gf
import pytest

import orcapen_sc_pdk
import orcapen_sc_pdk.cells.simulation
from orcapen_sc_pdk.tech import LAYER, get_two_die_flip_chip_layer_stack

# Cells whose own ground has a special design, so they draw it: the cell's name and why.
# The ground check skips them. There are none; add one only with its reason.
GROUND_DRAWN_BY_DESIGN: dict[str, str] = {}


@dataclass(frozen=True)
class Face:
    """A die face, such as `D0_TOP`, with its M1 level and the layers the ground recipe reads."""

    name: str

    @property
    def level(self) -> str:
        return f"{self.name}_M1"

    @property
    def draw(self) -> tuple[int, int]:
        return tuple(LAYER[f"{self.name}_M1_DRAW"])

    @property
    def mask(self) -> tuple[int, int]:
        return tuple(LAYER[f"{self.name}_GROUND_MASK"])

    @property
    def die(self) -> tuple[int, int]:
        die = self.name.split("_")[0]
        return tuple(LAYER[f"{die}_SUBSTRATE_AREA"])


def simulation_cells() -> dict[str, gf.Component]:
    """Every `@gf.cell` under the simulation package that declares semantics, built by default."""
    orcapen_sc_pdk.activate()
    package = orcapen_sc_pdk.cells.simulation
    cells = {}
    for module_info in pkgutil.walk_packages(package.__path__, f"{package.__name__}."):
        module = importlib.import_module(module_info.name)
        for name, factory in inspect.getmembers(module, inspect.isfunction):
            if getattr(factory, "is_gf_cell", False) and factory.__module__ == module.__name__:
                component = factory()
                if declares_semantics(component):
                    cells[name] = component
    return cells


def declares_semantics(cell) -> bool:
    return "component_semantics" in cell.info


CELLS = simulation_cells()
FACES = [
    Face(name.removesuffix("_M1_DRAW")) for name in LAYER.__members__ if name.endswith("_M1_DRAW")
]
# The faces whose M1 the PDK stack builds as die minus ground mask: those toward another die.
RECIPE_FACES = [
    Face(level.removesuffix("_M1"))
    for level, record in get_two_die_flip_chip_layer_stack().layers.items()
    if record.info.get("geometry", {}).get("geometry_source") == "die_face_minus_ground_mask"
]


def test_the_sweep_finds_the_simulation_cells() -> None:
    """Guards the checks below against passing because the sweep found nothing."""
    assert {
        "grounded_circular_pad_qubit_coupon",
        "cpw_airbridge_coupon",
        "finite_ground_cpw_coupon",
        "flip_chip_pad_coupon",
        "small_airbridge_chip",
        "grounded_square_pad_qubit_coupon",
    } <= set(CELLS)
    assert [face.name for face in RECIPE_FACES] == ["D0_TOP", "D1_BOTTOM"]


def test_each_exception_names_a_simulation_cell_and_its_reason() -> None:
    for name, reason in GROUND_DRAWN_BY_DESIGN.items():
        assert name in CELLS, f"{name} is not a simulation cell that declares semantics"
        assert reason.strip(), f"{name} needs the reason its ground is drawn"


@pytest.mark.parametrize("name", sorted(CELLS))
def test_every_drawn_conductor_is_read_by_a_record(name: str) -> None:
    component = CELLS[name]
    semantics = component.info["component_semantics"]
    dbu = component.kcl.dbu

    unread = [
        f"{face.name} M1 DRAW polygon at {polygon.bbox().to_dtype(dbu)} µm"
        for face in FACES
        for polygon in own_polygons(component, face.draw).each()
        if not any(
            polygon.to_dtype(dbu).inside(gf.kdb.DPoint(*point))
            for point in selector_points(semantics, face.draw)
        )
    ]

    assert not unread, (
        f"{name} draws metal that no record reads, so SCGSim leaves it out: {unread}. "
        "Declare it with conductor_region, include it in the ground, or delete it."
    )


@pytest.mark.parametrize("name", sorted(set(CELLS) - set(GROUND_DRAWN_BY_DESIGN)))
def test_the_ground_comes_from_the_recipe(name: str) -> None:
    component = CELLS[name]
    regions = declared_regions(component)

    problems = [
        problem
        for face in RECIPE_FACES
        for problem in recipe_ground_problems(component, regions, face)
    ]

    assert not problems, f"{name}: " + "; ".join(problems)


def own_polygons(component: gf.Component, layer: tuple[int, int]) -> gf.kdb.Region:
    """The merged polygons on `layer` that the cell's own records read.

    SCGSim reads a cell's records against the cell without its registered children, the
    placements whose cell declares its own semantics.
    """
    index = gf.get_layer(layer)
    region = gf.kdb.Region(component.shapes(index))
    for child in component.insts:
        if not declares_semantics(child.cell):
            child_region = gf.kdb.Region(child.cell.begin_shapes_rec(index))
            region += child_region.transformed(child.cplx_trans)
    return region.merged()


def selector_points(semantics: dict, layer: tuple[int, int]) -> list[tuple[float, float]]:
    """The points, in µm, at which the cell's records select polygons drawn on `layer`."""
    points = []
    for region in semantics.get("conductor_regions", ()):
        geometry = region.get("geometry", {})
        if tuple(region["gds_layer"]) == layer and "selector_point_um" in geometry:
            points.append(geometry["selector_point_um"])
        if tuple(geometry.get("include_layer", ())) == layer:
            points.extend(geometry["include_selector_points_um"])
    for contribution in semantics.get("ground_plane_contributions", ()):
        if tuple(contribution["layer"]) == layer:
            points.append(contribution["selector_point_um"])
    return points


def declared_regions(component: gf.Component) -> list[dict]:
    """The conductor regions of the cell and of every placement SCGSim registers below it."""
    cells = [component]
    # SCGSim registers a placement only below a registered one, so the walk
    # extends the list it reads and each placement follows its parent.
    for cell in cells:
        cells.extend(child.cell for child in cell.insts if declares_semantics(child.cell))
    return [
        region
        for cell in cells
        for region in cell.info["component_semantics"].get("conductor_regions", ())
    ]


def recipe_ground_problems(component: gf.Component, regions: list[dict], face: Face) -> list[str]:
    """What breaks the recipe ground on one face: no die, drawn ground, or not one ground record."""
    draw = component.get_region(face.draw, merge=True)
    mask = component.get_region(face.mask, merge=True)
    die = component.get_region(face.die, merge=True)
    on_face = [region for region in regions if region["level"] == face.level]
    if draw.is_empty() and mask.is_empty() and not on_face:
        return []  # the cell does not use this face
    if die.is_empty():
        return [f"{face.name} has no die: draw its {face.die} rectangle around the face"]

    # A recipe ground is a record on the face's M1 that names the face's mask layer.
    grounds = [region for region in on_face if tuple(region["gds_layer"]) == face.mask]
    problems = []
    if not ((draw + mask) - die).is_empty():
        problems.append(f"{face.name} draws outside its die")
    if not (draw - mask).is_empty():
        problems.append(
            f"{face.name} draws metal outside its ground mask, where the recipe makes the "
            "ground: cover each conductor and its gap with the mask, and draw no ground"
        )
    expected = 0 if (die - mask).is_empty() else 1
    if len(grounds) != expected:
        problems.append(
            f"{face.name} has {len(grounds)} records that claim the recipe ground, not "
            f"{expected}: declare it once as level {face.level!r} on gds_layer {face.mask}"
        )
    return problems
