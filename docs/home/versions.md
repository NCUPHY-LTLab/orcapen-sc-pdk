---
title: "Documentation versions"
sidebar: overview
---

This site documents OrcaPen **2.0.0**, the first published release. Install it
from the [`v2.0.0` tag](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/tree/v2.0.0) as described in
[distribution and installation](../distribution.md).

| Version | Installation | Documentation |
| --- | --- | --- |
| 2.0.0 (current) | Release tag `v2.0.0` | This site |
| Preview (metadata 1.0.0) | [Public source preview](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/tree/947a216d295d3ceadd1dc06bcd34e8aebf61ff0c) | Not archived |

The preview's package metadata reports `1.0.0`, but it was never tagged or
released, and its documentation is not kept as a separate edition. The version
menu lists released editions only.

See [simulation cases and downloads](../simulation/downloads.qmd) for version-bound simulation inputs and results.

## Upgrading from 1.x {#upgrading-from-1x}

2.0.0 changes the GDS layer and datatype pair of every die and face layer.
Layer names stay the same, and global layers such as `DICE` and `TEXT` keep
their pairs.

- Cells that draw with layer names, such as `L.D0_TOP_M1_DRAW`, need no
  change; rebuild them with 2.0.0.
- Code that hard-codes a layer tuple, such as `(1, 0)` for `D0_TOP_M1_DRAW`,
  must use the layer name or its 2.0.0 pair, here `(2051, 0)`.
- Convert a GDS file written with 1.x with
  `remap_legacy_layers(gf.import_gds(path))` from `orcapen_sc_pdk.tech`.

[Migrate a layout from OrcaPen 1.x](../start/layers.qmd#migrate-a-layout-from-orcapen-1x)
gives the complete example and the old-to-new pair table.

## Simulation-data snapshot

Simulation data uses independent `data-YYYY.MM.DD-rN` releases. The [data-2026.11.01-r1 snapshot](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/releases/tag/data-2026.11.01-r1) contains four Grounded Square Pad Qubit cases; each retains its recorded PDK, SCGSim and solver versions.
