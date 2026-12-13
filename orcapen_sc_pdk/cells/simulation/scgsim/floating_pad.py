"""Floating-pad qubit coupons: one floating pad pair, and two coupled directly, on a die.

Each coupon places `floating_square_pad_pair` in one ground opening on a die;
the defaults are SimplePad's pad, junction sheet and pad-to-ground gap. The
ground is not drawn: the PDK recipe makes it the die minus the opening (R19).
Each pair declares its pads and junction port; the caller binds the Nets and
the junction inductance.
"""

import gdsfactory as gf

import orcapen_sc_pdk.curve_sampling as curves
from orcapen_sc_pdk.cells.layout.pad_pair import floating_square_pad_pair
from orcapen_sc_pdk.helpers.layout import check_finite_positive, require_on_grid
from orcapen_sc_pdk.ports import add_net_ports
from orcapen_sc_pdk.tech import LAYER


@gf.cell(tags=["simulation", "qubit", "floating_pad", "single_die"])
def floating_pad_coupon(
    pad_side_um: float = 200.0,
    pad_gap_um: float = 20.0,
    junction_width_um: float = 2.0,
    gap_um: float = 20.0,
    die_side_um: float = 1000.0,
    curve_sampling: curves.CurveSampling = curves.FABRICATION,
) -> gf.Component:
    """Return one floating pad pair in a ground opening, centred on a square die.

    The pair is placed as ``QUBIT``, so its Entities are ``QUBIT/PAD_A`` and
    ``QUBIT/PAD_B`` and its junction port is ``QUBIT/o_junction_lumped``. The
    opening clears ``gap_um`` around the pair on every side: 460 × 240 µm with
    the defaults. Neither pad touches the ground.

    The pad and sheet parameters go to ``floating_square_pad_pair``, which
    checks them. ``gap_um`` is at least 2 grid steps; ``die_side_um`` is a
    whole even number of grid steps, since the die is centred on the origin,
    and exceeds the longer side of the opening.

    Args:
        pad_side_um: side of each square pad, in µm.
        pad_gap_um: distance between the two pads, which the junction sheet spans, in µm.
        junction_width_um: width of the junction sheet, in µm.
        gap_um: distance from the pads to the ground on every side, in µm.
        die_side_um: side of the square die, in µm.
        curve_sampling: passed to the pair and recorded; nothing here is curved.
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
    pair = floating_square_pad_pair(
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

    # Ground opening around the pair; the recipe makes the ground the die minus it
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


@gf.cell(tags=["simulation", "qubit", "floating_pad", "coupling", "single_die"])
def direct_coupled_floating_pads_coupon(
    pad_side_um: float = 200.0,
    pad_gap_um: float = 20.0,
    junction_width_um: float = 2.0,
    gap_um: float = 20.0,
    coupling_gap_um: float = 20.0,
    die_size_um: tuple[float, float] = (1500.0, 1000.0),
    curve_sampling: curves.CurveSampling = curves.FABRICATION,
) -> gf.Component:
    """Return two floating pad pairs in a row in one ground opening, coupled only by their gap.

    The pairs are ``Q1`` on the left and ``Q2`` on the right, the same pair
    moved, not mirrored, so both junction ports point from ``PAD_A`` to
    ``PAD_B``. ``Q1/PAD_B`` faces ``Q2/PAD_A`` across ``coupling_gap_um``, with
    no ground and no coupler between them. The opening clears ``gap_um`` around
    the row: 900 × 240 µm with the defaults.

    The pad and sheet parameters go to ``floating_square_pad_pair``, which
    checks them. ``gap_um`` is at least 2 grid steps. ``coupling_gap_um`` and
    each side of ``die_size_um`` are whole even numbers of grid steps, since
    the pairs and the die are centred on the origin; the die exceeds the
    opening in both directions.

    Args:
        pad_side_um: side of each square pad, in µm.
        pad_gap_um: distance between the two pads of a pair, in µm.
        junction_width_um: width of each junction sheet, in µm.
        gap_um: distance from the pads to the ground on every side, in µm.
        coupling_gap_um: distance between ``Q1/PAD_B`` and ``Q2/PAD_A``, in µm.
        die_size_um: width and height of the die, in µm.
        curve_sampling: passed to the pairs and recorded; nothing here is curved.
    """
    centred = {"coupling_gap_um": coupling_gap_um}
    centred.update({f"die_size_um[{index}]": side for index, side in enumerate(die_size_um)})
    for name, value in (("gap_um", gap_um), *centred.items()):
        check_finite_positive(name, value, drawn=True)
        require_on_grid(name, value)
    # The pairs and the die are centred on the origin, so these lengths split
    # into halves on the grid only when they are even.
    for name, value in centred.items():
        if gf.kcl.to_dbu(value) % 2:
            raise ValueError(
                f"{name} must be an even number of grid steps ({gf.kcl.dbu} um), got {value!r} um."
            )
    pair = floating_square_pad_pair(
        pad_side_um=pad_side_um,
        pad_gap_um=pad_gap_um,
        junction_width_um=junction_width_um,
        curve_sampling=curve_sampling,
    )
    opening = (2 * pair.xsize + coupling_gap_um + 2 * gap_um, pair.ysize + 2 * gap_um)
    if die_size_um[0] <= opening[0] or die_size_um[1] <= opening[1]:
        raise ValueError(
            f"die_size_um must exceed the ground opening, {opening!r} um, in both directions, "
            f"got {die_size_um!r} um."
        )

    c = gf.Component()

    # Qubits, left (Q1) and right (Q2), the same pair moved
    pitch = pair.xsize + coupling_gap_um
    for name, x in (("Q1", -pitch / 2), ("Q2", pitch / 2)):
        qubit = c.add_ref(pair, name=name)
        qubit.dmove((x, 0.0))

    # Ground opening around both pairs; the recipe makes the ground the die minus it
    c << gf.components.rectangle(size=opening, centered=True, layer=LAYER.D0_TOP_GROUND_MASK)

    # Die
    c << gf.components.rectangle(size=die_size_um, centered=True, layer=LAYER.D0_SUBSTRATE_AREA)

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


__all__ = ["direct_coupled_floating_pads_coupon", "floating_pad_coupon"]


if __name__ == "__main__":
    # Imported here so importing a cell module loads neither the preview nor the check.
    from orcapen_sc_pdk.checks import check_simulation_drc
    from orcapen_sc_pdk.pdk import activate
    from orcapen_sc_pdk.preview import show

    RUN_SIMULATION_DRC = False

    activate()
    component = direct_coupled_floating_pads_coupon()
    show(component)
    if RUN_SIMULATION_DRC:
        check_simulation_drc(component)
