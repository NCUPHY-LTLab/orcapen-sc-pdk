"""Port types registered with GDSFactory: simulation locators and Net labels.

The ``sim_*`` strings identify sheet and marker ports on the cell. Mesh sizes,
Palace L/C/R, excitation, and AEDT assignment labels belong to SCGSim or the
notebook, not to PDK port metadata. ``net_label`` marks a Net port, which only
names the conductor under it for KLayout; ``NON_SIMULATION_PORT_TYPES`` lists
the types that code reading or copying ports skips.
"""

from enum import StrEnum
from typing import Final


class SimulationPortType(StrEnum):
    """Named layout locator roles that GDSFactory accepts as ``port_type``.

    Use when a cell authors a sheet or marker that SCGSim should later select by
    name and compile from geometry. The ``sim_*`` strings are locator roles, not
    Palace or AEDT config keys.

    Example:
        component.add_port("o_jj", port_type=SimulationPortType.JUNCTION_LUMPED)
    """

    CPW = "sim_cpw"
    MESH = "sim_mesh"
    PALACE_TERMINAL = "sim_terminal"
    PALACE_LUMPED = "sim_lumped"
    JUNCTION_LUMPED = "sim_junction_lumped"
    PALACE_WAVE = "sim_wave"
    PALACE_CURRENT = "sim_current"


SIMULATION_PORT_TYPES: Final[tuple[str, ...]] = tuple(
    str(port_type) for port_type in SimulationPortType
)

NET_LABEL_PORT_TYPE: Final = "net_label"
"""Type of a Net port, which names the Net of the conductor under it in KLayout."""

NON_SIMULATION_PORT_TYPES: Final[tuple[str, ...]] = (NET_LABEL_PORT_TYPE,)
"""Port types that only annotate a cell: never copied to a parent or simulated.

Code that copies a child's ports or reads every port of a cell skips these.

Example:
    parent.add_ports(
        port for port in child_ref.ports if port.port_type not in NON_SIMULATION_PORT_TYPES
    )
"""


def register_sim_port_types() -> None:
    """Register repository port types with GDSFactory.

    Use from PDK setup so GDSFactory accepts the ``SimulationPortType`` values,
    such as ``sim_mesh`` or ``sim_junction_lumped``, and ``net_label`` without
    warning. Component code should not call this directly;
    ``orcapen_sc_pdk.pdk.get_pdk()`` already does.

    Example:
        from orcapen_sc_pdk.pdk import get_pdk

        pdk = get_pdk()
    """

    import gdsfactory as gf

    for port_type in (*SIMULATION_PORT_TYPES, *NON_SIMULATION_PORT_TYPES):
        if port_type not in gf.CONF.port_types:
            if hasattr(gf.CONF.port_types, "append"):
                gf.CONF.port_types.append(port_type)
            else:
                gf.CONF.port_types += (port_type,)


__all__ = [
    "NET_LABEL_PORT_TYPE",
    "NON_SIMULATION_PORT_TYPES",
    "SIMULATION_PORT_TYPES",
    "SimulationPortType",
    "register_sim_port_types",
]
