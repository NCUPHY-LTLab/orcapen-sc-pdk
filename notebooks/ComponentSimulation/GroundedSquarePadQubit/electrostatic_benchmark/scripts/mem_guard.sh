#!/usr/bin/env bash
# Stop this run's Palace before the host runs out of memory (assumes a host without swap).
#
# Polls MemAvailable in /proc/meminfo every INTERVAL_S seconds and logs it once a minute, with the
# lowest value seen since the line before. Below
# THRESHOLD_GB it sends SIGTERM to the Palace ranks whose working directory is inside RUN_DIR, and
# SIGKILL to any still alive 30 s later. Palace of another run (another working directory) is never
# touched. Every finished AMR pass stays readable through inspect_run_trustworthiness.
#
# Usage: mem_guard.sh RUN_DIR [THRESHOLD_GB=40] [INTERVAL_S=5] [LAUNCHER_PID]
set -u
RUN_DIR=$(realpath "${1:?usage: mem_guard.sh RUN_DIR [THRESHOLD_GB] [INTERVAL_S]}")
THRESHOLD_GB=${2:-40}
INTERVAL_S=${3:-5}
launcher_pid=${4:-}
# Process name, not command line (Linux truncates it to 15 characters: palace-x86_64.b, palace-aarch64.), so a
# shell or tail in RUN_DIR whose command line mentions palace-*.bin is never signalled.
PATTERN='palace-.*\.bin|palace-.{8}'
threshold_kb=$((THRESHOLD_GB * 1024 * 1024))
seen=0
last_log=0
lowest_kb=""  # the lowest MemAvailable since the last line, so a short peak is not missed

# PIDs of Palace ranks whose /proc/<pid>/cwd is RUN_DIR or below it.
run_palace_pids() {
  local pid cwd
  for pid in $(pgrep -x "$PATTERN"); do
    cwd=$(readlink "/proc/$pid/cwd" 2>/dev/null) || continue
    case "$cwd/" in
      "$RUN_DIR"/*) echo "$pid" ;;
    esac
  done
}

echo "$(date -Is) guard start: $RUN_DIR; SIGTERM its Palace below ${THRESHOLD_GB} GB MemAvailable, every ${INTERVAL_S} s"
while true; do
  available_kb=$(awk '/^MemAvailable:/ {print $2}' /proc/meminfo)
  pids=$(run_palace_pids)
  now=$(date +%s)
  if [ -n "$pids" ] && { [ -z "$lowest_kb" ] || [ "$available_kb" -lt "$lowest_kb" ]; }; then
    lowest_kb=$available_kb
  fi
  if [ -n "$pids" ] && [ $((now - last_log)) -ge 60 ]; then
    echo "$(date -Is) MemAvailable $((available_kb / 1024 / 1024)) GB, lowest $((lowest_kb / 1024 / 1024)) GB, ranks $(echo $pids | wc -w)"
    last_log=$now
    lowest_kb=""
  fi
  if [ -n "$pids" ]; then
    seen=1
    if [ "$available_kb" -lt "$threshold_kb" ]; then
      echo "$(date -Is) MemAvailable $((available_kb / 1024 / 1024)) GB < ${THRESHOLD_GB} GB: SIGTERM" $pids
      kill -TERM $pids 2>/dev/null
      sleep 30
      alive=$(run_palace_pids)
      if [ -n "$alive" ]; then
        echo "$(date -Is) still running 30 s after SIGTERM: SIGKILL" $alive
        kill -KILL $alive 2>/dev/null
      fi
      exit 0
    fi
  elif [[ -n $launcher_pid && ! -d /proc/$launcher_pid ]]; then
    # A failed start can exit before the guard sees its first rank.
    echo "$(date -Is) launcher exited and no ranks remain; guard exits"
    exit 0
  elif [ "$seen" -eq 1 ]; then
    echo "$(date -Is) Palace of this run ended; guard exits"
    exit 0
  fi
  sleep "$INTERVAL_S"
done
