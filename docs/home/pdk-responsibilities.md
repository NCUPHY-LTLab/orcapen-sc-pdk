---
title: "PDK and simulation responsibilities"
sidebar: development
---

OrcaPen defines reusable public process inputs and source layouts, including
devices that can be public. SCGSim interprets those inputs for simulation; the
consuming design keeps its private devices and the choices that go with them.

| OrcaPen | SCGSim | Consuming design |
| --- | --- | --- |
| Materials, layers, physical stacks, cross-sections, reusable cells, source annotations, and devices that can be public | Geometry interpretation, backend assignments, meshing, solver handoff, and results | Private devices: their dimensions, assemblies, final Nets, reference conductors, and excitation, built on OrcaPen's materials, layers, stacks and cross-sections |

Whether a device can be public decides where it lives, not whether it fixes
dimensions, an assembly or Nets. A device that can be public belongs in
OrcaPen even when it fixes all of them, for example:

- a device for developing and testing tools, such as the
  [Disk flip-chip qubit](../public-pdk-examples/components/disk_flip_chip_qubit.qmd)
  adapted from Kosen et al. or a CPW test chip;
- a device for a research topic, such as the
  [Electrostatic against Eigenmode](../simulation/electrostatic-eigenmode-surface-participation.qmd)
  comparison;
- a device shared with an outside collaboration.

Read [Layers & Stack](../start/layers.qmd) and
[Materials & Interfaces](../start/materials.qmd) for PDK inputs. See
[Simulation](../notebooks.qmd) for tutorials and
[Workspace & Related Packages](ecosystem-workspace.md) for package relationships.

Keep private device geometry, parameters, layouts, and simulation records in
the consuming design repository. [QPDK](https://github.com/gdsfactory/quantum-rf-pdk)
is an external reference and example source, not the authority for OrcaPen
semantics or SCGSim runtime behavior.
