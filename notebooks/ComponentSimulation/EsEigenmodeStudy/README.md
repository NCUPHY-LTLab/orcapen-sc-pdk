# Electrostatic against Eigenmode: mode SPR study

This folder holds the tooling of the study in
[Issue #144](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/issues/144): how far
the qubit mode's surface participation (**mode SPR**) from Palace
**Electrostatic** (ES) is from Palace **Eigenmode**, on the same OrcaPen coupon
and the same initial mesh. The Floating Square Pad Qubit comes first, then the
Grounded Square Pad Qubit. This README says how to prepare, run and compare
them. Both coupons have been run once; their tables are in `data/`, and the
report page is
[Electrostatic against Eigenmode: surface participation](../../../docs/simulation/electrostatic-eigenmode-surface-participation.qmd).

```text
EsEigenmodeStudy/
  README.md                    this file
  scripts/
    study_setup.py             the case: coupon, plan, settings both solvers share
    junction_inductance.py     the L rule (C_Σ → E_C → E_J → L)
    prepare_electrostatic.py   step 1: a new attempt folder; ES mesh, config and handoff
    prepare_eigenmode.py       step 3: L from the ES result, the same mesh, the F1 handoff
    study_runs.py              reads an attempt back and refuses unfinished runs
    compare_runs.py            step 5: the comparison tables and each run's compute
    record_band_geometry.py    the band map's bands, from SCGSim's geometry build of each cell (no mesh)
    plot_comparison.py         step 6: the report's interactive charts, from data/
    chart_page.py              writes one chart as a page that follows the docs theme
    plot_layouts.py            the report's layout plate of each coupon, from the cell
    record_sacct.sh            step 4: Slurm accounting after the F1 job
  data/<case>/                 the report's tables, band record and layout plate (see Recorded data)
```

It reuses the
[Grounded Square Pad Qubit benchmark](../GroundedSquarePadQubit/electrostatic_benchmark/README.md)'s
scripts: `launch.sh` and `mem_guard.sh` start the ES run, `circuit_mode_spr.py`
computes the circuit mode and the band split (generalised there from one
terminal to two), and `common.py` and `mesh_inspection.py` record the build and
the mesh.

## What is compared

Both solvers model the coupon at its default parameters on the single-die
stack, with LiteratureCentral MA, MS and SA films banded at 0.5 and 1.0 µm from
each gap edge, on Route B with SCGSim's default `FeatureRecipe`. Both use
conforming AMR with update fraction θ = 0.35, tolerance 0.02 and at most 10
refinements, FEM order 2, a linear-solver tolerance of 1e-6 and no field output.
Palace stops at its tolerance or its pass limit; no convergence is declared.

- **ES** (Palace build of awslabs/palace#1123, which writes each region's
  participation-weighted matrix Cp) holds each pad as a terminal and the ground
  at 0 V. The junction sheet is declared as a lumped element but stays open.
  ES reads no value of it, so its mesh, config and Cp are the same for any L;
  the declaration carries the Eigenmode examples' 10 nH because L is known only
  after ES.
- **L** comes from the last ES pass: C_Σ = 1/(dᵀC⁻¹d) with d = (1, −1) across
  the floating pads, or C_pad,pad for the grounded pad; E_C = e²/(2C_Σ); E_J
  from √(8E_JE_C) − E_C = h × 4.5 GHz; L = (Φ0/2π)²/E_J (decided on #144).
- **Eigenmode** (the same Palace build, on F1) has L on the junction sheet and
  solves one mode. Its mesh is rebuilt from the same plan and must have the
  SHA-256 the ES handoff sealed; SCGSim has no call that gives one simulation
  another's mesh, and nothing in the mesh depends on the problem or on L.
- **ES mode SPR**, pass by pass: SCGSim's Maxwell C, symmetrised, goes into an
  SCNSim circuit with L between the pads (or pad and ground); the mode's
  voltages v give each region's share ½vᵀCpv / ½vᵀCv through SCGSim's
  `energies(v)`.

The tables compare, at equal pass numbers and at each run's last pass: C_Σ,
the mode frequency (ES circuit at L against Eigenmode), L_ES (the L that puts
the ES mode on the Eigenmode frequency), the mode SPR of MA, MS and SA in
band 0, band 1, band 2 and band 1+2, and the Q2D-corrected total band 2 + F·band 1
with OrcaPen's w = g = 10 µm and 20 µm F records, beside SCGSim's own corrected
total for ES. The error is (ES − Eigenmode)/Eigenmode. Field maps and the old
band rule are not part of the study (decided on #144).

SPR convergence is judged on band 1+2 and band 2 only (decided on #144,
2026-12-18): band 0 need not converge. The tables keep every band and the Q2D
totals; the charts show band 1+2 and band 2.

## Environment

One environment, OrcaPen's own, on the workstation that prepares both runs:

```bash
uv sync --group palace-notebooks --group circuit-notebooks
```

It pins SCGSim and SCNSim as `pyproject.toml` says. Prepare the ES and the
Eigenmode run of one attempt on the same host, checkout and environment: the
Eigenmode step rebuilds the mesh and stops if its SHA-256 differs. `launch.sh`
reads `/proc`, so the ES launch needs Linux. The F1 job needs the Palace
PR #1123 build on F1 and Python 3.12 or newer as `python3` (step 3).

```bash
export ES_EIGENMODE_STUDY_RUN_ROOT=/path/to/cases          # <case>/<attempt>/ for each attempt
export PALACE_EXECUTABLE=/path/to/palace-pr1123/bin/palace  # the workstation wrapper, for ES
export PALACE_SETUP_COMMAND="source /path/to/palace-pr1123/activate.sh"   # optional
export PALACE_LABEL="awslabs/palace PR #1123 head <commit>"   # optional: the build's name in the record
```

For managed local ES runs, configure the
[shared Palace lock](../GroundedSquarePadQubit/electrostatic_benchmark/README.md#shared-linux-hosts)
in the shell that launches the prepared run.

## Attempts

Each try of a case is an **attempt**, with an ID you choose on the command
line (`--attempt`) and its own folder, `<run root>/<case>/<attempt>/`. Step 1
refuses an attempt folder that exists, so a new try never overwrites an earlier
one; give each try a new ID, for example the date and a counter
(`2026-12-17.1`). An ID, like a case name, uses letters, digits, `.`, `_` and
`-`, starts with a letter or digit and has at most 64 characters, because it
becomes a folder name and part of the Slurm job name. The ES and the Eigenmode
run of one attempt share its folder: the Eigenmode step checks its rebuilt mesh
against that attempt's ES handoff.

Case folders prepared before attempts existed (`<run root>/<case>/` with the
runs directly inside) are compared with the checkout that prepared them.

## Steps

Run the scripts from `scripts/`. Each attempt goes through the steps in order;
do the floating coupon first.

1. **Prepare ES** (a new attempt folder, then mesh, config and handoff; Palace
   does not start):

   ```bash
   python prepare_electrostatic.py --coupon floating_square_pad_qubit_coupon --attempt <attempt>
   ATTEMPT=$ES_EIGENMODE_STUDY_RUN_ROOT/floating-square-pad-qubit/<attempt>
   ```

   It writes the attempt folder `$ATTEMPT` (`--case NAME` chooses another case
   name than the coupon's) and prints its launch command. The grounded case is
   `--coupon grounded_square_pad_qubit_coupon`.
2. **Run ES on the workstation**, 30 MPI × 1 OpenMP, with the command step 1
   printed:

   ```bash
   nohup ../../GroundedSquarePadQubit/electrostatic_benchmark/scripts/launch.sh \
       "$ATTEMPT/electrostatic" --bind > /dev/null 2>&1 &
   ```

   It refuses to start while another Palace solve runs, and its memory guard
   stops only this run's Palace below 40 GB of available memory.
3. **Prepare Eigenmode** for F1, once the ES run has finished:

   ```bash
   python prepare_eigenmode.py --attempt-root "$ATTEMPT" \
       --palace-executable <F1 path of the PR #1123 palace-*.bin> \
       --nodes <N> --ntasks <ranks> --cpus-per-task <threads> \
       --partition <partition> --account <account> \
       --approval <URL of the approving comment, or a one-line note> [--time <limit>] \
       [--mem <per node> | --mem-per-cpu <per CPU>] [--setup "module load ..."]
   ```

   It stops with a message if the ES run is missing or not complete. It
   writes `eigenmode_record.json` with the case and attempt, L, the C_Σ and
   pass it came from, the ES handoff id, both handoffs' mesh SHA-256 and the
   approval, and prints L and the files to upload. Partition, account and
   approval have no default, and more than one node needs `--mem` or
   `--mem-per-cpu`. The job is named `orcapen-<case>-<attempt>-eigenmode`, so
   Slurm's accounting leads back to the attempt; it sets Open MPI to `ob1` with
   TCP on `ib0`, and starts Palace with
   `srun --mpi=pmix --cpu-bind=cores --cpus-per-task=<threads>` (Slurm 22.05's
   `srun` does not inherit the job's CPUs per task). Show the generated
   `eigenmode/run_palace.sbatch` and its cost to I-LI before submitting it.

   Before Palace starts, the job checks its nodes, whether it has one or
   several ([SCGSim's guide](https://github.com/NCUPHY-LTLab/scgsim/blob/v4.5.0/docs/guides/run-elsewhere.qmd)).
   The check takes about half a minute. If a rank does not have the CPUs it was
   given, or is more than 3 times slower than the fastest quarter of the ranks,
   the job ends with exit code 3 and Palace does not start; the log in `logs/`
   names the node. To run on other nodes, leave the named one out:
   `sbatch --exclude=<node> run_palace.sbatch`. That is a new paid job, so show it
   to I-LI again first. When every rank is equally slow, as in a job whose only
   node is slow, the check passes.

   Each rank needs a little more than 1 GiB of memory for the check. With less,
   Slurm can end a rank, and the job stops with exit code 3 although the node is
   fine; the log then says that ranks are missing and what each one needs. So
   request more than 1 GiB per rank with `--mem` (per node) or `--mem-per-cpu`.
   For one node both may be left out; then the site's default must be enough.

   The job's `python3` must be Python 3.10 or newer on `PATH`, on every node:
   SCGSim's receipt recorder and node check run with it, and the job stops
   before Palace starts otherwise. When the site's default `python3` is older,
   add a `--setup` line that puts a newer one first on `PATH`. A shell function
   named `python3` is not enough, because `srun` does not see it:

   ```bash
   --setup 'export PATH=<folder that holds a newer python3>:$PATH'
   ```

4. **Run Eigenmode on F1.** Transfers go through the site's data-transfer node
   with `sftp -b`, which stops at the first failing command and does not
   prompt, so the login must not need a password typed in. Use a new
   `<remote dir>` for each attempt: `mkdir` fails on one that exists. SCGSim's
   archive leaves out `metadata/palace_resource_record.json`; upload it beside
   the archive, and the job refuses to start without it:

   ```bash
   # workstation → F1: the archive, the record it leaves out, and the accounting script
   sftp -b - <dtn host> <<EOF
   mkdir <remote dir>
   cd <remote dir>
   put $ATTEMPT/eigenmode.tar.gz
   put $ATTEMPT/eigenmode/metadata/palace_resource_record.json
   put record_sacct.sh
   EOF
   # on F1
   cd <remote dir> && tar -xzf eigenmode.tar.gz && mv palace_resource_record.json eigenmode/metadata/
   cd eigenmode && sbatch run_palace.sbatch
   # on F1, after the job has ended: ElapsedRaw, CPUTimeRAW, MaxRSS beside the run
   bash <remote dir>/record_sacct.sh <job id> <remote dir>/eigenmode
   ```

   Bring the results back into the attempt's `returned/` folder, apart from
   the prepared `eigenmode/` and `eigenmode.tar.gz`, which stay as they were
   uploaded:

   ```bash
   # F1 → workstation: the run folder and its accounting
   mkdir "$ATTEMPT/returned"
   sftp -b - <dtn host> <<EOF
   lcd $ATTEMPT/returned
   cd <remote dir>
   get -R eigenmode
   get eigenmode_sacct_<job id>.txt
   EOF
   cp "$ATTEMPT/eigenmode.tar.gz" "$ATTEMPT/returned/"
   ```

   The copy of the archive is there because SCGSim reads a returned run only
   beside its archive, named like the run folder, and checks the archive's
   SHA-256 against the run's own record.
5. **Compare** (reads `returned/eigenmode` and the ES run; writes
   `$ATTEMPT/analysis/`):

   ```bash
   python compare_runs.py --attempt-root "$ATTEMPT"
   ```

   Besides the tables, `comparison.json` records what each run used. For
   Eigenmode it is the F1 job's core-hours: the parent job's `CPUTimeRAW / 3600`
   from `eigenmode_sacct_<job id>.txt`, for the job the returned run's receipt
   names, counted once. The job steps' time, the node check's included, lies
   within the parent's. These are core-hours, not SU: the site's billing rate
   turns them into SU, and this study does not apply it. The ES run is local, so
   it gets Palace's total wall time and its processes × threads instead.
6. **Charts** (from the tables alone). Copy step 5's `comparison.csv`,
   `values.csv`, `passes.csv` and `comparison.json` (private paths removed),
   and step 4's `eigenmode_sacct_<job>.txt`, into `data/<case>/`; then redraw
   the report's charts:

   ```bash
   python record_band_geometry.py   # the band map's bands; once per checkout
   python plot_comparison.py
   ```

Then repeat steps 1 to 6 with `--coupon grounded_square_pad_qubit_coupon`.

## Attempt folder

| Path | Written by | Contents |
| --- | --- | --- |
| `electrostatic/`, `electrostatic.tar.gz` | step 1, then the run | SCGSim's ES run folder and its archive |
| `electrostatic_record.json` | step 1 | case, attempt, handoff id, initial-mesh SHA-256, settings, versions, Palace build |
| `electrostatic_mesh_inspection.json` | step 1 | the benchmark's check of the sealed mesh and its quality report |
| `launch/` | step 2 | launcher, memory-guard and Palace output logs |
| `eigenmode/`, `eigenmode.tar.gz` | step 3 | SCGSim's Eigenmode run folder and its archive, as uploaded; nothing writes to them afterwards |
| `eigenmode_record.json` | step 3 | case, attempt, L and its C_Σ, ES handoff id, both mesh SHA-256, the Slurm request, the approval |
| `eigenmode_mesh_inspection.json` | step 3 | as for ES |
| `returned/eigenmode/` | step 4 | the Eigenmode run folder F1 returned |
| `returned/eigenmode.tar.gz` | step 4 | a copy of the prepared archive, which SCGSim checks the returned run against |
| `returned/eigenmode_sacct_<job>.txt` | step 4 | Slurm's ElapsedRaw, CPUTimeRAW and MaxRSS per job step |
| `analysis/comparison.csv` | step 5 | ES against Eigenmode per quantity, at equal passes and last passes |
| `analysis/values.csv` | step 5 | every pass of each run on its own |
| `analysis/passes.csv` | step 5 | elements, unknowns, error indicator, time and peak memory per pass |
| `analysis/comparison.json` | step 5 | case and attempt, handoff ids, mesh SHA-256, L, why each run stopped, versions, the approval, and each run's compute (ES wall time and processes × threads, Eigenmode core-hours) |

## Recorded data

`data/<case>/` holds what the report page shows for each coupon:

| File | Contents |
| --- | --- |
| `comparison.csv`, `values.csv`, `passes.csv`, `comparison.json` | step 5's tables, copied from `analysis/` with private paths removed from `comparison.json` |
| `eigenmode_sacct_<job>.txt` | step 4's Slurm accounting of the Eigenmode job |
| `band_geometry.json` | the SA, MA and MS bands, conductors and junction sheet in µm, from `record_band_geometry.py`, with the versions that cut them |
| `layout.png` | the coupon at its default parameters, drawn by `plot_layouts.py` from the cell |

The report's charts are standalone Plotly pages beside the report page, in
`docs/simulation/charts/es-eigenmode/` and
`docs/zh-TW/simulation/charts/es-eigenmode/`, with one shared
`docs/simulation/charts/plotly.min.js`. Redraw them without a solver, from
`scripts/`:

```bash
uv run --group palace-notebooks python plot_comparison.py
uv run --group palace-notebooks --group circuit-notebooks python record_band_geometry.py
uv run --group palace-notebooks python plot_layouts.py
```

The first reads only the committed files in `data/`. The other two build each
coupon from this checkout (the band record through SCGSim's geometry build,
without a mesh), so they show the cell as it is now; the runs used the cell at
the checkout `comparison.json` records, and `band_geometry.json` records the
checkout that cut its bands.
