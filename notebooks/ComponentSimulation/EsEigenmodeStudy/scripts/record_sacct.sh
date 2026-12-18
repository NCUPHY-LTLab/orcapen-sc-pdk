#!/usr/bin/env bash
# Record what Slurm accounted for a finished F1 Eigenmode job, beside its run folder.
#
# Run on F1 after the job has ended (sacct's values are final then). Writes
# <RUN_DIR>_sacct_<JOB_ID>.txt next to RUN_DIR (outside the folder the handoff sealed): one line
# per job step with ElapsedRaw (s), CPUTimeRAW (CPU-s) and MaxRSS, plus the job's name, state,
# exit code, nodes and CPUs. Refuses a job whose name does not start with orcapen-, so a record
# never lands beside the wrong run, and a job that is still pending or running.
#
# Usage: record_sacct.sh JOB_ID RUN_DIR
set -euo pipefail
JOB_ID=${1:?usage: record_sacct.sh JOB_ID RUN_DIR}
RUN_DIR=$(realpath "${2:?usage: record_sacct.sh JOB_ID RUN_DIR}")
FIELDS=JobID,JobName,State,ExitCode,ElapsedRaw,CPUTimeRAW,MaxRSS,NNodes,NCPUS

name=$(sacct -j "$JOB_ID" -X --noheader --parsable2 --format=JobName)
state=$(sacct -j "$JOB_ID" -X --noheader --parsable2 --format=State)
case "$name" in
  orcapen-*) ;;
  *) echo "job $JOB_ID is named '$name', not orcapen-*; not recording" >&2; exit 3 ;;
esac
case "$state" in
  PENDING|RUNNING|REQUEUED|RESIZING|SUSPENDED)
    echo "job $JOB_ID is $state; record it after it ends" >&2; exit 3 ;;
esac

out="${RUN_DIR}_sacct_${JOB_ID}.txt"
sacct -j "$JOB_ID" --parsable2 --units=M --format="$FIELDS" > "$out"
echo "$out"
