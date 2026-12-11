"""Reusable GDSFactory locators for layout-authored simulation ports and Net labels."""

from collections import Counter
from collections.abc import Iterable, Mapping
from typing import Any, NamedTuple

import gdsfactory as gf
from gdsfactory.typings import LayerSpec

from orcapen_sc_pdk.helpers.layout.geometry import Point
from orcapen_sc_pdk.port_metadata import NET_LABEL_PORT_TYPE, SimulationPortType


def _add_locator_port(
    component: gf.Component,
    *,
    name: str,
    center: Point,
    layer: LayerSpec,
    port_type: str,
    width: float = 1.0,
    orientation: float = 0.0,
) -> gf.Port:
    return component.add_port(
        name=name,
        center=center,
        width=width,
        orientation=orientation,
        layer=layer,
        port_type=port_type,
    )


def add_mesh_port(
    component: gf.Component,
    *,
    name: str,
    center: Point,
    layer: LayerSpec,
    width: float = 1.0,
    orientation: float = 0.0,
) -> gf.Port:
    """Add a named mesh-region locator on component-owned geometry.

    The locator identifies a layout feature. Mesh numeric policy stays with the
    SCGSim notebook or runtime.

    Example:
        add_mesh_port(
            c,
            name="o_mesh_island",
            center=(0.0, 0.0),
            layer=draw_layer,
        )
    """

    return _add_locator_port(
        component,
        name=name,
        center=center,
        layer=layer,
        port_type=SimulationPortType.MESH,
        width=width,
        orientation=orientation,
    )


def add_junction_lumped_port(
    component: gf.Component,
    *,
    name: str,
    center: Point,
    layer: LayerSpec,
    width: float = 1.0,
    orientation: float = 0.0,
) -> gf.Port:
    """Add a Josephson-junction sheet locator on layout geometry.

    Use when a cell authors a junction sheet that SCGSim should compile from
    this named port. Linearized inductance and mesh sizes stay notebook-local.

    Example:
        add_junction_lumped_port(
            c,
            name="o_junction_lumped",
            center=(0.0, 0.0),
            layer=jj_sim_layer,
        )
    """

    return _add_locator_port(
        component,
        name=name,
        center=center,
        layer=layer,
        port_type=SimulationPortType.JUNCTION_LUMPED,
        width=width,
        orientation=orientation,
    )


def add_driven_lumped_port(
    component: gf.Component,
    *,
    name: str,
    center: Point,
    layer: LayerSpec,
    width: float = 1.0,
    orientation: float = 0.0,
) -> gf.Port:
    """Add a driven lumped-sheet locator on layout geometry.

    Use when a launcher or chip authors an excitation sheet. Palace R, excitation,
    and activity flags stay with the SCGSim problem, not with this locator.

    Example:
        add_driven_lumped_port(
            c,
            name="o_lumped_readout_in",
            center=launcher.ports["o_lumped"].center,
            layer=sim_boundary_layer,
        )
    """

    return _add_locator_port(
        component,
        name=name,
        center=center,
        layer=layer,
        port_type=SimulationPortType.PALACE_LUMPED,
        width=width,
        orientation=orientation,
    )


def add_net_ports(component: gf.Component) -> tuple[gf.Port, ...]:
    """Label each conductor the cell declares with a Net port at its selector point.

    Reads ``component.info["component_semantics"]`` and adds one ``net_label``
    port, 1 µm wide, at every selector point, so KLayout's Show Ports names the
    Net of each conductor:

    - ``conductor_regions[*].geometry.selector_point_um`` gives
      ``net:<semantic_id>`` on the region's ``gds_layer``;
    - each point of ``conductor_regions[*].geometry.include_selector_points_um``
      gives ``net:<semantic_id>`` on the region's ``geometry.include_layer``,
      the layer SCGSim selects those points on;
    - ``ground_plane_contributions[*].selector_point_um`` gives
      ``net:<plane_id>`` on the contribution's ``layer``.

    A record without a selector point gets no port. A name repeated in one cell
    gets ``#2``, ``#3``, ... in declaration order. Call it once, inside the cell
    function, right after setting the semantics: ``@gf.cell`` locks the
    component when the function returns. Parents never copy these ports; see
    ``NON_SIMULATION_PORT_TYPES``.

    Example:
        c.info["component_semantics"] = {...}
        add_net_ports(c)
    """

    labels = _net_labels(component.info.get("component_semantics", {}))
    names = _numbered_port_names(label.net for label in labels)
    return tuple(
        _add_locator_port(
            component,
            name=name,
            center=label.center,
            layer=label.layer,
            port_type=NET_LABEL_PORT_TYPE,
        )
        for name, label in zip(names, labels, strict=True)
    )


class _NetLabel(NamedTuple):
    """One declared selector point and the conductor layer it selects on."""

    net: str
    center: Point
    layer: LayerSpec


def _net_labels(semantics: Mapping[str, Any]) -> list[_NetLabel]:
    labels = []
    for region in semantics.get("conductor_regions", ()):
        geometry = region.get("geometry", {})
        if "selector_point_um" in geometry:
            labels.append(
                _NetLabel(
                    region["semantic_id"],
                    _point(geometry["selector_point_um"]),
                    region["gds_layer"],
                )
            )
        for point in geometry.get("include_selector_points_um", ()):
            labels.append(
                _NetLabel(region["semantic_id"], _point(point), geometry["include_layer"])
            )
    for contribution in semantics.get("ground_plane_contributions", ()):
        if "selector_point_um" in contribution:
            labels.append(
                _NetLabel(
                    contribution["plane_id"],
                    _point(contribution["selector_point_um"]),
                    contribution["layer"],
                )
            )
    return labels


def _point(point: Iterable[float]) -> Point:
    x, y = point
    return (float(x), float(y))


def _numbered_port_names(nets: Iterable[str]) -> list[str]:
    # kfactory accepts two ports with one name, so repeats must be numbered here.
    seen: Counter[str] = Counter()
    names = []
    for net in nets:
        seen[net] += 1
        suffix = "" if seen[net] == 1 else f"#{seen[net]}"
        names.append(f"net:{net}{suffix}")
    return names


__all__ = [
    "add_driven_lumped_port",
    "add_junction_lumped_port",
    "add_mesh_port",
    "add_net_ports",
]
