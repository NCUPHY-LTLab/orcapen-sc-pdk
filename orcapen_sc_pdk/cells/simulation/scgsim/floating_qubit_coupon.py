"""Floating qubit coupons: one floating square pad qubit, and two coupled through a CPW bus.

The single coupon places `floating_square_pad_qubit` in one ground opening on
a die; the 2Q coupon places two, each in its own opening, joined by
`cpw_coupling_bus`. The defaults are the pad, junction sheet and pad-to-ground
gap of `grounded_square_pad_qubit_coupon`. The ground is not drawn: the PDK recipe makes it the die
minus the openings (R19). Each qubit declares its pads and junction port and
the bus its centre conductor; the caller binds the Nets and the junction
inductances.
"""

import gdsfactory as gf

import orcapen_sc_pdk.curve_sampling as curves
from orcapen_sc_pdk.cells.layout.cpw_bus import cpw_coupling_bus
from orcapen_sc_pdk.cells.layout.floating_square_pad_qubit import floating_square_pad_qubit
from orcapen_sc_pdk.helpers.layout import check_finite_positive, require_on_grid
from orcapen_sc_pdk.ports import add_net_ports
from orcapen_sc_pdk.tech import LAYER


@gf.cell(tags=["simulation", "qubit", "floating", "single_die"])
def floating_square_pad_qubit_coupon(
    pad_side_um: float = 200.0,
    pad_gap_um: float = 20.0,
    junction_width_um: float = 2.0,
    gap_um: float = 20.0,
    die_side_um: float = 1000.0,
    curve_sampling: curves.CurveSampling = curves.FABRICATION,
) -> gf.Component:
    """Return one floating square pad qubit in a ground opening, centred on a square die.

    The qubit is placed as ``QUBIT``, so its Entities are ``QUBIT/PAD_A`` and
    ``QUBIT/PAD_B`` and its junction port is ``QUBIT/o_junction_lumped``. The
    opening clears ``gap_um`` around the qubit on every side: 460 × 240 µm with
    the defaults. Neither pad touches the ground.

    The pad and sheet parameters go to ``floating_square_pad_qubit``, which
    checks them. ``gap_um`` is at least 2 grid steps; ``die_side_um`` is a
    whole even number of grid steps, since the die is centred on the origin,
    and exceeds the longer side of the opening.

    Args:
        pad_side_um: side of each square pad, in µm.
        pad_gap_um: distance between the two pads, which the junction sheet spans, in µm.
        junction_width_um: width of the junction sheet, in µm.
        gap_um: distance from the pads to the ground on every side, in µm.
        die_side_um: side of the square die, in µm.
        curve_sampling: passed to the qubit and recorded; nothing here is curved.
    """
    for name, value in (("gap_um", gap_um), ("die_side_um", die_side_um)):
        check_finite_positive(name, value, drawn=True)
        require_on_grid(name, value)
    # The die is centred on the origin, so its side splits into halves on the grid only when even.
    if gf.kcl.to_dbu(die_side_um) % 2:
        raise ValueError(
            f"die_side_um must be an even number of grid steps ({gf.kcl.dbu} um), "
            f"got {die_side_um!r} um."
        )
    pair = floating_square_pad_qubit(
        pad_side_um=pad_side_um,
        pad_gap_um=pad_gap_um,
        junction_width_um=junction_width_um,
        curve_sampling=curve_sampling,
    )
    opening = (pair.xsize + 2 * gap_um, pair.ysize + 2 * gap_um)
    if die_side_um <= max(opening):
        raise ValueError(
            f"die_side_um must exceed the longer side of the ground opening, {max(opening)!r} um, "
            f"got {die_side_um!r} um."
        )

    c = gf.Component()

    # Qubit
    c.add_ref(pair, name="QUBIT")

    # Ground opening around the qubit; the recipe makes the ground the die minus it
    c << gf.components.rectangle(size=opening, centered=True, layer=LAYER.D0_TOP_GROUND_MASK)

    # Die
    c << gf.components.rectangle(
        size=(die_side_um, die_side_um), centered=True, layer=LAYER.D0_SUBSTRATE_AREA
    )

    c.info["component_semantics"] = {
        "schema_version": 2,
        "conductor_regions": [
            {
                "semantic_id": "GROUND",
                "level": "D0_TOP_M1",
                "gds_layer": tuple(LAYER.D0_TOP_GROUND_MASK),
            }
        ],
    }
    add_net_ports(c)
    curves.record_sampling(c, curve_sampling)
    return c


@gf.cell(tags=["simulation", "qubit", "floating", "coupling", "single_die"])
def bus_coupled_floating_qubits_coupon(
    pad_side_um: float = 200.0,
    pad_gap_um: float = 20.0,
    junction_width_um: float = 2.0,
    gap_um: float = 20.0,
    bus_length_um: float = 46.0,
    crossbar_gap_um: float = 20.0,
    ground_border_um: float = 270.0,
    die_height_um: float = 1000.0,
    curve_sampling: curves.CurveSampling = curves.FABRICATION,
) -> gf.Component:
    """Return two floating square pad qubits coupled by a floating CPW bus.

    Each qubit sits in its own ground opening.

    ``Q1`` is on the left, the bus runs along x, and ``Q2`` is on the right: the
    same qubit moved, not mirrored, so both junction ports point from ``PAD_A``
    to ``PAD_B``. The bus is ``cpw_coupling_bus`` placed as ``BUS``: the PDK
    ``cpw`` line, ``bus_length_um`` long, with a crossbar as long as a pad side
    at each end and ``gap_um`` of ground clearance around each crossbar. Its
    centre conductor ``BUS/CENTER`` touches nothing. ``Q1/PAD_B`` faces the
    bus's ``o1`` and ``Q2/PAD_A`` its ``o2``, ``crossbar_gap_um`` away. Each
    qubit's opening clears ``gap_um`` around its qubit and reaches the crossbar
    in front of it; the bus's mask joins the two openings. The die is
    ``ground_border_um`` wider than the openings on each side and
    ``die_height_um`` tall, so its width follows ``bus_length_um``.

    The default ``bus_length_um`` of 46 µm is the shortest whose line runs one
    ``cpw`` gap, 6 µm, through ground between the two openings:
    2 × ``gap_um`` + 6 µm. It is a parameter to sweep, not a design target. The
    defaults draw a 1526 × 1000 µm die; ``ground_border_um`` is the single
    coupon's border, (1000 − 460) / 2 µm.

    The pad and sheet parameters go to ``floating_square_pad_qubit``, which
    checks them. Every other length is at least 2 grid steps and on the grid.
    ``bus_length_um`` and ``die_height_um`` are centred on the origin, so each
    is a whole even number of grid steps. ``bus_length_um`` exceeds 2 ×
    ``gap_um``, or the two openings would merge, and the die is taller than the
    openings.

    Args:
        pad_side_um: side of each square pad, and length of each crossbar, in µm.
        pad_gap_um: distance between the two pads of a qubit, in µm.
        junction_width_um: width of each junction sheet, in µm.
        gap_um: distance from the pads, and from each crossbar, to the ground, in µm.
        bus_length_um: length of the bus line between its two crossbars, in µm.
        crossbar_gap_um: distance from each crossbar to the pad it faces, in µm.
        ground_border_um: ground beyond the openings at each end of the die, in µm.
        die_height_um: height of the die, in µm.
        curve_sampling: passed to the qubits and the bus and recorded; nothing here is curved.
    """
    for name, value in (
        ("gap_um", gap_um),
        ("bus_length_um", bus_length_um),
        ("crossbar_gap_um", crossbar_gap_um),
        ("ground_border_um", ground_border_um),
        ("die_height_um", die_height_um),
    ):
        check_finite_positive(name, value, drawn=True)
        require_on_grid(name, value)
    # The bus and the die are centred on the origin, so these lengths split
    # into halves on the grid only when they are even.
    for name, value in (("bus_length_um", bus_length_um), ("die_height_um", die_height_um)):
        if gf.kcl.to_dbu(value) % 2:
            raise ValueError(
                f"{name} must be an even number of grid steps ({gf.kcl.dbu} um), got {value!r} um."
            )
    if bus_length_um <= 2 * gap_um:
        raise ValueError(
            f"bus_length_um must exceed twice gap_um, {2 * gap_um!r} um, so the two qubit "
            f"openings stay apart, got {bus_length_um!r} um."
        )
    pair = floating_square_pad_qubit(
        pad_side_um=pad_side_um,
        pad_gap_um=pad_gap_um,
        junction_width_um=junction_width_um,
        curve_sampling=curve_sampling,
    )
    bus = cpw_coupling_bus(
        length_um=bus_length_um,
        crossbar_length_um=pad_side_um,
        clearance_um=gap_um,
        curve_sampling=curve_sampling,
    )
    opening_height = pair.ysize + 2 * gap_um
    if die_height_um <= opening_height:
        raise ValueError(
            f"die_height_um must exceed the ground openings' height, {opening_height!r} um, "
            f"got {die_height_um!r} um."
        )

    c = gf.Component()

    # Bus, centred on the origin
    c.add_ref(bus, name="BUS")

    # Qubits, left (Q1) and right (Q2), each crossbar_gap_um from the crossbar it faces
    crossbar_front = bus.ports["o2"].dcenter[0]
    pair_offset = crossbar_front + crossbar_gap_um + pair.xsize / 2
    for name, x in (("Q1", -pair_offset), ("Q2", pair_offset)):
        qubit = c.add_ref(pair, name=name)
        qubit.dmove((x, 0.0))

    # Ground openings: gap_um around each qubit, reaching the crossbar in front of it
    inner = min(pair_offset - pair.xsize / 2 - gap_um, crossbar_front)
    outer = pair_offset + pair.xsize / 2 + gap_um
    half_height = opening_height / 2
    for x0, x1 in ((-outer, -inner), (inner, outer)):
        c.add_polygon(
            [(x0, -half_height), (x1, -half_height), (x1, half_height), (x0, half_height)],
            layer=LAYER.D0_TOP_GROUND_MASK,
        )

    # Die
    c << gf.components.rectangle(
        size=(2 * (outer + ground_border_um), die_height_um),
        centered=True,
        layer=LAYER.D0_SUBSTRATE_AREA,
    )

    c.info["component_semantics"] = {
        "schema_version": 2,
        "conductor_regions": [
            {
                "semantic_id": "GROUND",
                "level": "D0_TOP_M1",
                "gds_layer": tuple(LAYER.D0_TOP_GROUND_MASK),
            }
        ],
    }
    add_net_ports(c)
    curves.record_sampling(c, curve_sampling)
    return c


__all__ = ["bus_coupled_floating_qubits_coupon", "floating_square_pad_qubit_coupon"]


if __name__ == "__main__":
    # Imported here so importing a cell module loads neither the preview nor the check.
    from orcapen_sc_pdk.checks import check_simulation_drc
    from orcapen_sc_pdk.pdk import activate
    from orcapen_sc_pdk.preview import show

    RUN_SIMULATION_DRC = False

    activate()
    component = bus_coupled_floating_qubits_coupon()
    show(component)
    if RUN_SIMULATION_DRC:
        check_simulation_drc(component)
