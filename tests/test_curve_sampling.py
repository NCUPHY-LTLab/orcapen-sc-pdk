"""Direct diagnostics for the central curve-sampling contract."""

import inspect
import math

import gdsfactory as gf
import pytest
from geometry_checks import construction_report

import orcapen_sc_pdk as pdk
from orcapen_sc_pdk import curve_sampling as curves


def port_records(component):
    return [
        (
            port.name,
            tuple(port.dcenter),
            port.dwidth,
            port.orientation,
            (port.layer_info.layer, port.layer_info.datatype),
            port.port_type,
        )
        for port in component.ports
    ]


def test_every_cell_takes_an_explicit_sampling_parameter():
    # GDSFactory+ only discovers plain @gf.cell factories, so sampling must be
    # an ordinary parameter rather than one injected by a custom decorator.
    for name, factory in pdk.get_pdk().cells.items():
        parameter = inspect.signature(factory).parameters.get("curve_sampling")
        assert parameter is not None, name
        assert parameter.default == curves.FABRICATION, name


def test_cache_selection_and_nested_policy():
    pdk.activate()
    name = "kosen2024_flip_chip_xmon_qubit"
    first = pdk.get_pdk().get_component(name, curve_sampling="simulation")
    second = pdk.get_pdk().get_component(name, curve_sampling="fabrication")
    again = pdk.get_pdk().get_component(name, curve_sampling="simulation")
    assert first.cell_index() == again.cell_index() != second.cell_index()
    assert port_records(first) == port_records(second)
    assert first.kcl.dbu == second.kcl.dbu == 0.001
    assert first.info["curve_sampling"]["points_per_circle"] is None
    assert first.info["curve_sampling"]["diameter_tiers_um"][0]["points"] == 16


def test_circle_count_and_radius_rule():
    pdk.activate()
    layer = pdk.LAYER.D0_TOP_M1_DRAW
    for count in (32, 256):
        circle = curves.circle(radius=350, layer=layer, sampling=(count, None))
        points = circle.get_polygons_points(by="tuple")[tuple(layer)][0]
        assert len(points) == count
    count = curves.circle_segments(350, (32, 0.05))
    assert count % 4 == 0
    assert 350 * (1 - math.cos(math.pi / count)) <= 0.05
    assert curves.arc_points(350, 90, (32, None)) == 9


@pytest.mark.parametrize(
    "name",
    [
        "grounded_circular_pad_qubit_coupon",
        "rounded_end_metal_segment",
        "rounded_rectangle",
        "bend_circular",
        "bend_euler",
        "resonator",
        "resonator_hanger",
        "resonator_meander",
        "interdigital_capacitor",
        "mtl_bend_coupling_section",
        "capacitive_coupling_intrinsic_individual_purcell_filter_readout_resonators",
    ],
)
def test_profile_preserves_ports(name):
    pdk.activate()
    coarse = pdk.get_pdk().get_component(name, curve_sampling=(32, None))
    fine = pdk.get_pdk().get_component(name, curve_sampling=(256, None))
    assert port_records(coarse) == port_records(fine)


def test_explicit_sampling_is_resolved_and_recorded():
    pdk.activate()
    assert curves.resolve_sampling("simulation") == ("diameter", None)
    assert curves.resolve_sampling("fabrication") == curves.FABRICATION
    cell = pdk.get_pdk().get_component(
        "grounded_circular_pad_qubit_coupon", curve_sampling=(64, None)
    )
    assert cell.info["curve_sampling"]["points_per_circle"] == 64


def test_shared_radial_boundary():
    pdk.activate()
    layer = pdk.LAYER.D0_TOP_M1_DRAW
    sampling = (32, 0.05)
    disk = curves.circle(radius=100, layer=layer, sampling=sampling)
    annulus = curves.ring(radius=110, width=20, layer=layer, sampling=sampling)
    outer = curves.circle(radius=120, layer=layer, sampling=sampling)
    combined = disk.get_region(layer) + annulus.get_region(layer)
    assert (combined ^ outer.get_region(layer)).is_empty()
    assert (disk.get_region(layer) & annulus.get_region(layer)).is_empty()


@pytest.mark.parametrize(
    "diameter,count", [(4, 16), (19.999, 16), (20, 24), (99.999, 24), (100, 32), (700, 32)]
)
def test_simulation_diameter_tiers(diameter, count):
    assert curves.circle_segments(diameter / 2, "simulation") == count
    assert curves.circle_segments(diameter / 2, "fabrication") == 256


def test_rounded_end_independent_boundary_tiers():
    pdk.activate()
    cell = pdk.get_pdk().get_component(
        "rounded_end_metal_segment",
        length=40,
        width=6,
        ground_mask_margin=7,
        curve_sampling="simulation",
    )
    polygons = cell.get_polygons_points(by="tuple")
    metal = polygons[tuple(pdk.LAYER.D0_TOP_M1_DRAW)][0]
    mask = polygons[tuple(pdk.LAYER.D0_TOP_GROUND_MASK)][0]
    # Include both endpoints of each semicircle, exclude the left cut plane.
    assert sum(x >= 37 for x, y in metal) == 9
    assert sum(x >= 37 for x, y in mask) == 13
    fixed = pdk.get_pdk().get_component(
        "rounded_end_metal_segment",
        length=40,
        width=6,
        ground_mask_margin=7,
        n_cap_points=5,
        curve_sampling="simulation",
    )
    metal_layer = tuple(pdk.LAYER.D0_TOP_M1_DRAW)
    assert len(fixed.get_polygons_points(by="tuple")[metal_layer][0]) == 11


def test_bend_factory_spec_receives_the_cell_sampling():
    pdk.activate()
    layer = pdk.LAYER.D0_TOP_M1_DRAW
    bend_euler = pdk.get_pdk().cells["bend_euler"]

    def metal(bend_spec, curve_sampling):
        cell = pdk.get_pdk().get_component(
            "resonator_meander", bend_spec=bend_spec, curve_sampling=curve_sampling
        )
        return cell.get_region(layer)

    by_name = metal("bend_euler", "simulation")
    assert (by_name ^ metal(bend_euler, "simulation")).is_empty()
    assert not (by_name ^ metal(bend_euler, "fabrication")).is_empty()


# The chord floor (#117): no sampled chord is shorter than 2√2 grid steps, so no
# drawn edge is shorter than the 2 DBU floor once its ends are on the grid.
SAMPLINGS = ("fabrication", "simulation", (256, 1e-6), (4, None))
SMALL_RADII_UM = [0.002, 0.0025, 0.005, 0.01, 0.05, 0.085, 0.1, 0.115, 0.2, 1.0]


def shortest_drawn_edge(component, layer):
    """The shortest edge of the drawn polygons on `layer`, in DBU, with no defect among them."""
    report = construction_report(component)[tuple(layer)]
    assert not report.defects, report.defects
    return report.min_edge_dbu


@pytest.mark.parametrize("sampling", SAMPLINGS, ids=str)
@pytest.mark.parametrize("radius", SMALL_RADII_UM)
def test_no_chord_of_a_sampled_circle_or_arc_is_under_the_floor(radius, sampling):
    pdk.activate()
    floor = curves.MIN_CHORD_STEPS * 0.001
    count = curves.circle_segments(radius, sampling)
    assert count % 4 == 0
    assert 2 * radius * math.sin(math.pi / count) >= floor * (1 - 1e-9)
    for angle in (90, 37.3, 3.0):
        steps = curves.arc_points(radius, angle, sampling) - 1
        if steps > 1:  # one segment spans the whole arc, whatever its length
            assert 2 * radius * math.sin(math.radians(angle / steps) / 2) >= floor * (1 - 1e-9)


@pytest.mark.parametrize("radius", SMALL_RADII_UM)
def test_a_small_circle_is_drawn_with_no_edge_under_two_grid_steps(radius):
    pdk.activate()
    layer = pdk.LAYER.D0_TOP_M1_DRAW
    circle = curves.circle(radius=radius, layer=layer, sampling="fabrication")
    assert shortest_drawn_edge(circle, layer) >= 2


@pytest.mark.parametrize("radius", [0.116, 0.5, 5.0, 100.0, 350.0])
def test_the_floor_leaves_a_normal_radius_its_profile_count(radius):
    assert curves.circle_segments(radius, "fabrication") == 256
    assert curves.circle_segments(radius, (32, 0.05)) >= 32
    assert curves.arc_points(radius, 90, "fabrication") == 65


@pytest.mark.parametrize("radius", [0.0019, 0.001, 1e-6])
def test_a_radius_under_two_grid_steps_is_refused(radius):
    pdk.activate()
    with pytest.raises(ValueError, match="radius must be at least 2 grid steps"):
        curves.circle_segments(radius, "fabrication")


# cpw_6_7_6 reaches 9.5 µm from its centre line. A circular bend folds its inner
# edge below that radius; an Euler bend, whose tightest radius is 0.706 of the
# effective one at p = 0.5, below 13.45 µm. Just above, the inner edge's chords
# are still under the floor at the fabrication sampling.
@pytest.mark.parametrize(
    ("euler", "radius"), [(False, 9.0), (False, 9.6), (True, 10.0), (True, 13.6)]
)
def test_a_bend_too_tight_for_its_cross_section_is_refused(euler, radius):
    pdk.activate()
    with pytest.raises(ValueError, match="is too tight for cross-section 'cpw_6_7_6'"):
        curves.bend(euler=euler, radius=radius, cross_section="cpw_6_7_6", sampling="fabrication")


@pytest.mark.parametrize(("euler", "radius"), [(False, 9.62), (False, 10.0), (True, 13.7)])
def test_the_tightest_bend_drawn_keeps_its_inner_edge_at_the_floor(euler, radius):
    pdk.activate()
    bend = curves.bend(
        euler=euler, radius=radius, cross_section="cpw_6_7_6", sampling="fabrication"
    )
    for layer in (pdk.LAYER.D0_TOP_M1_ETCH, pdk.LAYER.D0_TOP_GROUND_MASK):
        assert shortest_drawn_edge(bend, layer) >= 2


# GF draws a bend with its `width` override applied to the cross-section, so the
# inner edge is checked on that cross-section (#127 review): a 300 µm strip
# narrowed to 6 µm bends at 100 µm, and cpw_6_7_6 widened to a 30 µm trace
# reaches 21 µm from its centre line, too far for a 20 µm bend it fits without.
WIDE_STRIP = {"width": 300.0, "layer": pdk.LAYER.D0_TOP_M1_DRAW, "radius": 100.0}


@pytest.mark.parametrize("cell", ["bend_circular", "bend_euler"])
def test_a_width_override_that_fits_the_bend_is_drawn(cell):
    pdk.activate()
    strip = gf.cross_section.cross_section(**WIDE_STRIP)
    bend = pdk.get_pdk().get_component(cell, radius=100, width=6, cross_section=strip)
    assert shortest_drawn_edge(bend, pdk.LAYER.D0_TOP_M1_DRAW) >= 2
    assert bend.ports["o1"].dwidth == 6


@pytest.mark.parametrize("cell", ["bend_circular", "bend_euler"])
def test_a_width_override_too_wide_for_the_bend_is_refused(cell):
    pdk.activate()
    pdk.get_pdk().get_component(cell, radius=20, cross_section="cpw_6_7_6")
    with pytest.raises(ValueError, match="its innermost edge, 21.0 um from the centre line"):
        pdk.get_pdk().get_component(cell, radius=20, width=30, cross_section="cpw_6_7_6")


# GF puts a positive section offset on the outside of a positive-angle turn (and
# a negative one on its inside), so the innermost edge depends on the turn
# direction (#127 review). A second 6 µm strip 200 µm to the outside of a 100 µm
# bend has ample clearance; 200 µm to the inside it lies past the centre of
# curvature.
def _centred_strip_with_a_side_strip(offset):
    side = gf.Section(width=6.0, offset=offset, layer=pdk.LAYER.D0_TOP_M1_DRAW, name="side")
    return gf.cross_section.cross_section(
        width=6.0, layer=pdk.LAYER.D0_TOP_M1_DRAW, radius=100.0, sections=(side,)
    )


@pytest.mark.parametrize(
    ("euler", "angle", "outside_offset"),
    [(False, 90.0, 200.0), (False, -90.0, -200.0), (True, 90.0, 200.0)],
)
def test_a_strip_outside_the_turn_does_not_limit_the_bend(euler, angle, outside_offset):
    pdk.activate()
    xs = _centred_strip_with_a_side_strip(outside_offset)
    bend = curves.bend(
        euler=euler, radius=100.0, angle=angle, cross_section=xs, sampling="fabrication"
    )
    assert bend.ports["o1"].dwidth == 6


@pytest.mark.parametrize(
    ("euler", "angle", "inside_offset"),
    [(False, 90.0, -200.0), (False, -90.0, 200.0), (True, 90.0, -200.0)],
)
def test_a_strip_inside_the_turn_past_the_centre_of_curvature_is_refused(
    euler, angle, inside_offset
):
    pdk.activate()
    xs = _centred_strip_with_a_side_strip(inside_offset)
    with pytest.raises(ValueError, match="its innermost edge, 203.0 um from the centre line"):
        curves.bend(
            euler=euler, radius=100.0, angle=angle, cross_section=xs, sampling="fabrication"
        )
