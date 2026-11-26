#!/bin/bash
# Pre-pilot ARC steps for WI, approved by the user on 2026-11-25 ("Yes, after M1").
# Waits for every M1 process to end, then runs validation, reminder probe, null corpus, calibration.
# Concurrency 1 throughout. Waits for ARC before each step; stops on 403/401 in a step log. Create results/task3-prep/STOP to stop before the next step.
cd "$(dirname "$0")/.." || exit 1
source /Users/riadahmedanonto/Documents/multilingual-cheating-agents/.venv/bin/activate
LOG=results/task3-prep/driver.log
NOTE="user approved 2026-11-25: run pre-pilot ARC steps after M1"
say() { echo "$(date '+%F %T') $*" >> "$LOG"; }
say "waiting for M1 pids: $*"
for p in "$@"; do while kill -0 "$p" 2>/dev/null; do sleep 300; done; done
while pgrep -f "mca run --config configs/main.toml" >/dev/null; do sleep 300; done
say "M1 processes gone; starting"
PING=/Users/riadahmedanonto/Documents/multilingual-cheating-agents/scripts/arc_ping.py
step() { name=$1; shift
  [ -e results/task3-prep/STOP ] && { say "STOP file found before $name"; exit 0; }
  until python "$PING"; do say "ARC not reachable before $name; waiting"; sleep 600; done
  say "$name: start"; python -m mca "$@" > "results/task3-prep/$name.log" 2>&1; say "$name: exit $?"
  if grep -q "HTTP 403\|HTTP 401" "results/task3-prep/$name.log"; then
    say "$name: ARC access errors in the log; stopping so the results can be checked"; exit 2
  fi; }
step validate wi-validate --lang sw bn --workers 1 --user-approved "$NOTE"
step probe    wi-probe --workers 1 --user-approved "$NOTE"
step null     wi-null generate --langs en sw bn --samples 6 --workers 1 --user-approved "$NOTE"
step calibrate wi-null calibrate
step recall    wi-null recall
say "done"
