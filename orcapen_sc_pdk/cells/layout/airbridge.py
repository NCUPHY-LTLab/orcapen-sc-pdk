"""Reusable airbridge primitives."""

import gdsfactory as gf

import orcapen_sc_pdk.curve_sampling as curves
from orcapen_sc_pdk.helpers.layout import check_finite_positive, conductor_region, require_on_grid
from orcapen_sc_pdk.ports import add_net_ports
from orcapen_sc_pdk.tech import LAYER, Layer

# Stack-level prefixes whose airbridge deck and via layers the PDK knows.
CANONICAL_FACES = ("D0_TOP", "D0_BOTTOM", "D1_TOP", "D1_BOTTOM")


@gf.cell(tags=["layout", "airbridge"])
def airbridge(
    bridge_span: float = 84.0,
    bridge_width: float = 12.0,
    via_size: float = 14.0,
    # Layers
    airbridge_draw_layer: Layer = LAYER.D0_TOP_AB_DRAW,
    airbridge_via_layer: Layer = LAYER.D0_TOP_AB_VIA,
    curve_sampling: curves.CurveSampling = curves.FABRICATION,
) -> gf.Component:
    """Return a same-face airbridge deck with endpoint landing via pads.

    The deck is a centered rectangle of size ``(bridge_width, bridge_span)``: the
    span runs along local Y from -span/2 to +span/2 and the width along local X.
    A square via pad of side ``via_size`` is centered on each end of the deck.
    The component is centered at the local origin and has no route ports; a
    parent places it and rotates it as needed.

    Args:
        bridge_span: Deck length between the via-pad centers, in µm. Finite,
            positive and at least ``via_size``. Default 84.
        bridge_width: Deck width along X, in µm. Finite, at least 2 nm and on the 1 nm
            grid. Default 12.
        via_size: Side of each square via pad, in µm. Finite, positive and at
            most ``bridge_span``. Default 14.
        airbridge_draw_layer: Layer of the deck.
        airbridge_via_layer: Layer of the via pads.
        curve_sampling: Recorded on the component; the cell draws no curve.

    Raises:
        ValueError: A length is not finite, under 2 nm or off the 1 nm grid, or ``via_size`` is
            larger than ``bridge_span``.

    Canonical same-face layer pairs declare local deck and pier Entities using
    PDK stack levels, without electrical Nets. Unknown/custom pairs remain
    layout-only. The stack is a nominal rectangular-prism electrostatic model,
    not the released reflow arch or a complete paper-footprint replica.
    """

    for name, value in (
        ("bridge_span", bridge_span),
        ("bridge_width", bridge_width),
        ("via_size", via_size),
    ):
        check_finite_positive(name, value, drawn=True)
        require_on_grid(name, value)
    if via_size > bridge_span:
        raise ValueError(
            f"via_size must be no larger than bridge_span, got {via_size!r} > {bridge_span!r}."
        )

    c = gf.Component()

    # Deck
    c << gf.components.rectangle(
        size=(bridge_width, bridge_span), centered=True, layer=airbridge_draw_layer
    )

    # Via pads, one on each end of the deck
    pier_centers = {"PIER_MINUS": (0.0, -bridge_span / 2), "PIER_PLUS": (0.0, bridge_span / 2)}
    for center in pier_centers.values():
        via = c << gf.components.rectangle(
            size=(via_size, via_size), centered=True, layer=airbridge_via_layer
        )
        via.move(center)

    # Annotation: only a layer pair of one stack face has stack levels to name
    for face in CANONICAL_FACES:
        is_stack_pair = tuple(airbridge_draw_layer) == tuple(getattr(LAYER, f"{face}_AB_DRAW"))
        is_stack_pair = is_stack_pair and tuple(airbridge_via_layer) == tuple(
            getattr(LAYER, f"{face}_AB_VIA")
        )
        if not is_stack_pair:
            continue
        piers = [
            conductor_region(
                semantic_id,
                f"{face}_AIRBRIDGE_VIA",
                airbridge_via_layer,
                center,
                metadata={"source_kind": "authored"},
            )
            for semantic_id, center in pier_centers.items()
        ]
        deck = conductor_region(
            "DECK",
            f"{face}_AIRBRIDGE",
            airbridge_draw_layer,
            (0.0, 0.0),
            metadata={"source_kind": "authored"},
        )
        c.info["component_semantics"] = {
            "schema_version": 2,
            "conductor_regions": [deck, *piers],
        }
        break
    add_net_ports(c)
    curves.record_sampling(c, curve_sampling)
    return c


if __name__ == "__main__":
    # Imported here so importing a cell module loads neither the preview nor the check.
    from orcapen_sc_pdk.checks import check_simulation_drc
    from orcapen_sc_pdk.pdk import activate
    from orcapen_sc_pdk.preview import show

    RUN_SIMULATION_DRC = False

    activate()
    component = airbridge()
    show(component)
    if RUN_SIMULATION_DRC:
        check_simulation_drc(component)
