# Grounded Square Pad Qubit: Electrostatic against Eigenmode

This folder holds the recorded per-pass data, the run scripts and the report
generator of the Grounded Square Pad Qubit benchmark that compares Palace **Electrostatic**
(capacitance, then a circuit mode) with Palace **Eigenmode** on the same
OrcaPen `grounded_square_pad_qubit_coupon`. What it compares, the versions and the results
are on the [report page's Details](../../../../docs/simulation/electrostatic-eigenmode-surface-participation.qmd#details);
this README says how to rerun each step.

```text
electrostatic_benchmark/
  README.md      this file
  scripts/       prepare, launch, analyse and report; paths come from environment variables
  data/          per-pass results of runs 04, 05, 06 and of the Eigenmode reference
```

The interactive report (one HTML file, about 6 MB with Plotly embedded) is not
committed: it is built from `data/` alone, without a solver.

```bash
cd notebooks/ComponentSimulation/GroundedSquarePadQubit/electrostatic_benchmark/scripts
python gen_grounded_square_pad_qubit_benchmark.py            # writes ../grounded_square_pad_qubit_es_benchmark.html
python gen_grounded_square_pad_qubit_benchmark.py --data-dir ../data --out /tmp/report.html
```

It needs Plotly 6, which the `palace-notebooks` group installs
(`uv sync --group palace-notebooks`).

## Environment

Every step runs in one environment, OrcaPen's own:

```bash
uv sync --group palace-notebooks --group circuit-notebooks
```

It holds SCGSim [`cd3eecd`](https://github.com/NCUPHY-LTLab/scgsim/commit/cd3eecd284282a44600de96fa33a0b5320a92b6b)
(with the scgsim#330 edge correction and the scgsim#341 flux-trap holes),
SCNSim [`2e4d811`](https://github.com/NCUPHY-LTLab/scnsim/commit/2e4d81101869d9b6724be3cee2baf1f02ef6f42f),
Plotly and Gmsh, as pinned in `pyproject.toml`.

Runs 04 to 06 stay as recorded: they were prepared with SCGSim `b51ce3e` and
OrcaPen
[`957e26f`](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/commit/957e26f2136e20e66865b0b977d22dd9028cb7a3).
This pin did not rerun them, so a mesh prepared now has not been compared with
those runs.

The solve uses the Palace build of
[awslabs/palace#1123](https://github.com/awslabs/palace/pull/1123) at head
`1736ad5`, a CPU build with Open MPI 5. `launch.sh` and `mem_guard.sh` read
`/proc`, so the launch step needs Linux.

## Environment variables

```bash
export GROUNDED_SQUARE_PAD_QUBIT_RUN_ROOT=/path/to/runs                         # one case folder per run
export PALACE_EXECUTABLE=/path/to/palace-pr1123/bin/palace
export PALACE_SETUP_COMMAND="source /path/to/palace-pr1123/activate.sh"   # optional
export GROUNDED_SQUARE_PAD_QUBIT_DATA_DIR=/path/to/tables                       # default: ../data
```

Steps 3 to 5 write their tables into `GROUNDED_SQUARE_PAD_QUBIT_DATA_DIR` and read the
Eigenmode reference table from it. To keep the recorded `data/` unchanged,
copy it to a new folder and point `GROUNDED_SQUARE_PAD_QUBIT_DATA_DIR` there.

## Shared Linux hosts

For standalone use, leave `PALACE_LOCK_FILE` unset and launch as below.
On a managed host, use the run root assigned by the operator. Before launching,
export `PALACE_LOCK_FILE` with the absolute path supplied by the operator.
All participating launchers must use the same persistent, writable file on a
local filesystem with `flock` support. Create it once outside all run folders
and cleanup paths. Keep the file in place between runs so the inode stays the same.

The benchmark and the ES step of `EsEigenmodeStudy` both use `scripts/launch.sh`.
With `PALACE_LOCK_FILE` set, the launcher takes an exclusive, nonblocking
lock before checking for at least 40 GiB of available memory and active Palace
processes visible across users. A competing
launcher exits immediately. Without it, the launcher writes one line to
`launcher.log` saying it takes no shared lock. Only processes named
`palace-*.bin` count as running solves (Linux cuts process names at 15
characters, so any 15-character `palace-` name counts too); a command line that merely mentions such
a path does not. If the lock or either check fails, see
`../launch/launcher.log` relative to the run directory and retry when ready.
The launcher returns the foreground run script's exit status. On success or
failure the lock is released automatically, even with `--bind`.

Direct calls to `run_palace.sh` bypass these checks. Input preparation, result
inspection and scheduled jobs do not acquire this lock.

## Steps

Run the scripts from `scripts/`; they import their sibling modules.

The scripts refuse inputs from different runs and name the fields that
disagree:

- `--label` must be a word of the case's run id (`run04` for `simplepad-es-run04-route-b`).
- `--route` must be the case's route.
- `mode_spr.py`'s `--match-case-root` must be run 04 on Route B.
- Step 6's `--table` must have the case's passes and element counts.
- The report refuses a data folder in which one run's tables disagree.

`run_identity.py` holds these checks.

1. **Prepare** (mesh, config and handoff; Palace does not start):
   `python grounded_square_pad_qubit_es.py --run 04`, then `05` and `06`. Prints the run
   folder and the wall time of each stage, and writes `mesh_inspection.json`
   beside the run folder. Its mesh quality is SCGSim's: `mesh()` checks the
   minSICN of every tetrahedron against its threshold (0.01 unless the run sets
   another) and delivers no mesh below it, and the inspection reads SCGSim's
   quality report (`mesh/*.quality.json`, pinned by the mesh manifest, which
   the handoff seals with the mesh) and the physical groups the manifest
   records, without opening the mesh. SCGSim also makes the config and archive
   checks before the folder leaves: `write_config` refuses an attribute that
   is not a physical group of the right dimension, and `prepare_handoff` reads
   the archive back and records `archive.readback` in
   `metadata/palace_resource_record.json`. The inspection checks that this
   record matched and names the `palace.msh` on disk now. The submit verdict
   requires a positive, finite minSICN and no threshold of its own.
2. **Launch** (Linux):
   `nohup ./launch.sh $GROUNDED_SQUARE_PAD_QUBIT_RUN_ROOT/simplepad-es-run04-route-b/palace --bind > /dev/null 2>&1 &`.
   It refuses to start while another Palace solve runs, starts `mem_guard.sh`
   (stops this run's Palace below 40 GB of available memory) and, with
   `--bind`, binds one Open MPI rank to each physical core through
   `PRTE_MCA_*` variables. Leave `OMP_PROC_BIND` and `OMP_PLACES` unset: inside
   Palace they put all of a rank's threads on its first core. 32 MPI × 1
   OpenMP suited the machine these runs used; time pass 1 under a few bound
   layouts before reusing it on another machine.
3. **Per-pass table**: `python per_pass_table.py --case-root <case folder> --label run04`
   writes `run04_per_pass.csv`.
4. **Summary**: `python grounded_square_pad_qubit_report.py --case-root <case folder> --route B --label run04`
   writes `run04_simplepad_summary.json` (milestones, the last pass within
   five minutes, the Eigenmode reference rows). Run 05 is Route A; run 06 is
   Route B.
5. **Mode SPR** (Electrostatic C, then an SCNSim circuit, then the mode's
   participation):
   `python mode_spr.py --case-root <run 04 case> --label run04 --route B --match-case-root <run 04 case>`.
   Runs 05 and 06 use `--route A` and `--route B`; `--match-case-root` is
   always run 04, where one matched inductance is fitted for all runs.
   The circuit mode and the band split are in `circuit_mode_spr.py`, which
   also takes two floating terminals for the
   [ES-vs-Eigenmode study](../../EsEigenmodeStudy/README.md); with one
   terminal it gives the recorded frequencies and mode voltages bit for bit.
6. **Q2D correction at read time** (no new solve), with the F records in `orcapen_sc_pdk/surface_epr_corrections/`:
   `python corrected_reanalysis.py --case-root <case> --record <F.json>... --output out.json`
   compares raw and corrected values;
   `python mode_spr_corrected.py --case-root <case> --table <label>_mode_spr.csv --record w20=<F.json> --record w10=<F.json>`
   adds the corrected rows to the mode SPR table.
7. **Report**: `python gen_grounded_square_pad_qubit_benchmark.py`.

Steps 3 to 6 read the Palace output of a run folder, which is not in this
repository; `data/` holds what they wrote. The Eigenmode reference table was
written once by
`python grounded_square_pad_qubit_report.py --write-reference --reference-table <simplepad_band_convergence_amr.csv> --reference-runs <SimplePadSurfaceBands folder>`.

## Data

| File | Contents |
| --- | --- |
| `run0{4,5,6}_per_pass.csv` | Electrostatic per pass: unknowns, elements, time and memory by phase, error indicator, and the participation of each terminal, interface and band |
| `run0{4,5,6}_mode_spr.csv` | Electrostatic to circuit to mode SPR per pass (`kind` = `raw`, `corrected_w20`, `corrected_w10`), with C, L, frequency and the Eigenmode values of the same pass |
| `run0{4,5,6}_simplepad_summary.json` | Per-pass summary, milestones, the five-minute pass and the Eigenmode reference rows |
| `simplepad_eigenmode_reference_per_pass.csv` | Eigenmode conforming AMR (Routes A and B) per pass: band values, elements, time and memory |
| `eigenmode_nc_amr_per_pass.csv` | Eigenmode nonconforming AMR per pass (no element count or memory) |
| `corrected_q2d_totals.json` | Q2D-corrected interface totals: the w = g = 20 µm record per pass, the 10 µm record on the last pass only |

`corrected_q2d_totals.json` holds values the step 6 scripts printed; it cannot
be recomputed from the CSV files here, only from the run folders.
