#!/usr/bin/env bash
# Start a prepared Grounded Square Pad Qubit ES run (grounded_square_pad_qubit_es.py) with its memory guard.
#
# 1. Refuse to start while any Palace solve (a process named palace-*.bin) is running: others' jobs are not disturbed.
# 2. Start mem_guard.sh for RUN_DIR (stop this run's Palace below 40 GB MemAvailable; poll 2 s,
#    since saving the fields of a pass can add memory quickly). Linux only (/proc).
# 3. With --bind, bind the ranks to physical cores through the environment the run script passes
#    on to mpirun (the run script and its handoff stay as SCGSim wrote them): Open MPI 5 maps each
#    rank to THREADS whole cores (slot:PE=THREADS) and binds it to them, SMT siblings included;
#    its OpenMP threads move freely inside that set. One thread per rank: one core ("core").
#    OMP_PROC_BIND/OMP_PLACES stay unset: inside Palace they put all of a rank's threads on its
#    first core (probe: allowed CPUs 0,32 for every thread of rank 0, half the CPU time of the
#    unpinned threads), although a plain OpenMP program places them one per core under the same
#    settings. THREADS is read from the run script.
#    120 s after the start every thread's own allowed CPUs and last CPU are written to binding.txt.
# 4. Run RUN_DIR/run_palace.sh, which SCGSim wrote.
# Logs go to RUN_DIR/../launch/ (launcher.log, mem_guard.log, run_palace.out, binding.txt), outside
# the run folder the handoff archive seals.
#
# Usage: nohup launch.sh RUN_DIR [--bind] > /dev/null 2>&1 &
set -u
RUN_DIR=$(realpath "${1:?usage: launch.sh RUN_DIR [--bind]}") || exit 2
BIND=${2:-}
RECIPE_DIR=$(dirname "$(realpath "$0")")
LOG_DIR="$(dirname "$RUN_DIR")/launch"
mkdir -p "$LOG_DIR"
exec >> "$LOG_DIR/launcher.log" 2>&1

echo "$(date -Is) launcher $$ for $RUN_DIR $BIND"
threshold_gib=40
# Match the process name, not the command line: an ssh or tail command that only mentions a
# palace-*.bin path is not a solver. Linux truncates the name to 15 characters (palace-x86_64.bin
# shows up as palace-x86_64.b, palace-aarch64.bin as palace-aarch64.), so any 15-character
# palace- name counts too.
SOLVER='palace-.*\.bin|palace-.{8}'
if [[ ${PALACE_LOCK_FILE+x} ]]; then
  if [[ $PALACE_LOCK_FILE != /* || ! -f $PALACE_LOCK_FILE ]]; then
    echo "PALACE_LOCK_FILE must name an existing file by absolute path"
    exit 2
  fi
  lock_path=$(realpath "$PALACE_LOCK_FILE") || exit 2
  if [[ $lock_path == "$RUN_DIR"/* ]]; then
    echo "Keep PALACE_LOCK_FILE outside the run directory"
    exit 2
  fi
  exec 9>>"$lock_path" || exit 2
  if ! flock -n 9; then
    echo "Cannot acquire the shared Palace lock: $lock_path"
    exit 3
  fi
  available_kib=$(awk '/^MemAvailable:/ {print $2}' /proc/meminfo) || exit 2
  if [[ ! $available_kib =~ ^[0-9]+$ ]] || (( available_kib < threshold_gib * 1024 * 1024 )); then
    echo "Cannot confirm at least $threshold_gib GiB MemAvailable"
    exit 3
  fi
else
  echo "PALACE_LOCK_FILE is unset: this launch takes no shared lock"
fi

uptime
if pgrep -x "$SOLVER" > /dev/null; then
  echo "$(date -Is) a Palace solve is running; not starting:"
  pgrep -a -x "$SOLVER"
  exit 3
elif [[ $? != 1 ]]; then
  echo "Cannot check for existing Palace processes"
  exit 2
fi

# Neither background helper may keep the launcher's lock after the run exits.
if [ "$BIND" = "--bind" ]; then
  threads=$(sed -n 's/^PALACE_THREADS=//p' "$RUN_DIR/run_palace.sh")
  if [ "$threads" -gt 1 ]; then export PRTE_MCA_rmaps_default_mapping_policy="slot:PE=$threads"
  else export PRTE_MCA_rmaps_default_mapping_policy=core PRTE_MCA_hwloc_default_binding_policy=core; fi
  env | grep -E "^(PRTE_MCA_|OMP_PROC_BIND|OMP_PLACES)" | sort | sed "s/^/$(date -Is) binding: /"
  (
    sleep 120
    {
      echo "$(date -Is) binding of $RUN_DIR"
      for pid in $(pgrep -x "$SOLVER"); do
        case "$(readlink "/proc/$pid/cwd" 2>/dev/null)/" in "$RUN_DIR"/*) ;; *) continue ;; esac
        echo "rank pid $pid"
        for task in /proc/$pid/task/*; do
          echo "  thread ${task##*/} cpu-ticks,last-cpu $(cut -d' ' -f14,39 "$task/stat") allowed $(grep Cpus_allowed_list "$task/status" | cut -f2)"
        done
      done
    } > "$LOG_DIR/binding.txt"
  ) 9>&- &
fi

nohup "$RECIPE_DIR/mem_guard.sh" "$RUN_DIR" "$threshold_gib" 2 "$$" 9>&- >> "$LOG_DIR/mem_guard.log" 2>&1 &
echo "$(date -Is) guard pid $!; starting $RUN_DIR/run_palace.sh"
cd "$RUN_DIR" || exit 2
./run_palace.sh > "$LOG_DIR/run_palace.out" 2>&1
status=$?
echo "$(date -Is) run_palace.sh exited $status"
exit "$status"
