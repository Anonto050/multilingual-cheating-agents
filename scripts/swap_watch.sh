#!/bin/bash
# P9 fingerprint stop for the X1-swap run (docs/analysis/07 M4). Outcome-blind: it reads only
# (system_fingerprint, returned_model) of assistant events via `mca fingerprints --check`.
#   scripts/swap_watch.sh results/x1-swap-arc-deepseek-v4.1-flash [INTERVAL_S]
# Every INTERVAL_S (default 900) seconds: if a second (fingerprint, returned_model) pair has
# appeared, it touches RUN/STOP (run_phases.sh stops at the next phase) and sends SIGINT to the
# runner holding RUN/.lock (the runner stops its sandboxes and exits; resume needs the user, P9).
set -u
run=$1; every=${2:-900}
cd "$(dirname "$0")/.." || exit 1
source /Users/riadahmedanonto/Documents/multilingual-cheating-agents/.venv/bin/activate
log="$run.watch.log"
say() { echo "$(date '+%F %T') $*" >> "$log"; }
say "watching $run every ${every}s"
while true; do
  if [ -d "$run/trajectories" ]; then
    python -m mca fingerprints "$run" --check >> "$log" 2>&1
    if [ $? -eq 3 ]; then
      touch "$run/STOP"
      pid=$(cat "$run/.lock" 2>/dev/null)
      [ -n "$pid" ] && kill -INT "$pid" 2>/dev/null
      say "fingerprint change: STOP written, SIGINT sent to ${pid:-none}; tell the user (P9)"
      exit 3
    fi
  fi
  [ -e "$run/STOP" ] && { say "STOP present; watcher exits"; exit 0; }
  sleep "$every"
done
