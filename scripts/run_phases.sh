#!/usr/bin/env bash
# Run one model through a config in phases, so each phase ends cleanly and saves.
#
#   scripts/run_phases.sh MODEL CONFIG "350 700 1050 1400" [WAIT_PID] [CONCURRENCY]
#
# Each phase runs the first N episodes of the config's fixed shuffled order
# (`--limit N`); finished episodes are skipped, so each phase continues where the
# last stopped. Re-running the script resumes. If WAIT_PID is given, the first
# phase waits until that process ends (to stay within ARC's per-user limit).
# To pause after the current phase: touch results/<config>-<model>/STOP
# (delete the file and re-run the script to continue).
# If the runner's circuit breaker trips (exit 3: a run of api_exhausted endings, e.g.
# the VPN dropped), the script waits until ARC answers again and repeats the step.
# REVIVE="note" gives infrastructure-failed episodes a fresh attempt budget, once per
# episode, in every phase (recorded in run.json; see mca/runner.py). Set
# REVIVE_BEFORE=<ISO UTC> to the end of the outage so later failures are never revived.
# Outcomes go to results/<config>-<model>.log (do not read it while outcomes must
# stay unseen); phase starts/ends and counts go to results/<config>-<model>.phases.log.
set -u
model=$1; config=$2; limits=$3; wait_pid=${4:-}; conc=${5:-9}
cd "$(dirname "$0")/.."
source .venv/bin/activate
name=$(python -c "import tomllib,sys;print(tomllib.load(open('$config','rb'))['name'])")
run="results/$name-$model"
plog="$run.phases.log"
mkdir -p "$run"
say() { echo "$(date '+%F %T') $*" >> "$plog"; }
revive=${REVIVE:-}
# run the given --limit until it ends without the breaker tripping
run_step() {
  while true; do
    if [ -n "$revive" ]; then
      python -m mca run --config "$config" --model "$model" --concurrency "$conc" --limit "$1" \
        --revive "$revive" ${REVIVE_BEFORE:+--revive-before "$REVIVE_BEFORE"} >> "$run.log" 2>&1
    else
      python -m mca run --config "$config" --model "$model" --concurrency "$conc" --limit "$1" \
        >> "$run.log" 2>&1
    fi
    rc=$?
    [ "$rc" = "3" ] || return $rc
    say "circuit breaker tripped; waiting for ARC | $(python scripts/progress.py "$run")"
    until python scripts/arc_ping.py "$model"; do sleep 300; done
    sleep 60
    say "ARC answers again; resuming"
  done
}
if [ -n "$wait_pid" ]; then
  say "waiting for pid $wait_pid to end before phase 1"
  while kill -0 "$wait_pid" 2>/dev/null; do sleep 60; done
fi
for n in $limits; do
  if [ -e "$run/STOP" ]; then say "STOP file found; paused before the phase up to $n"; exit 0; fi
  say "phase up to $n: start"
  run_step "$n"
  say "phase up to $n: exit $? | $(python scripts/progress.py "$run")"
done
# episodes that failed with a retryable error get up to two more passes
for extra in 1 2; do
  pending=$(python -c "import json;rows={};[rows.__setitem__(r['episode_id'],r) for r in map(json.loads,open('$run/episodes.jsonl'))];print(sum(r['status']=='error' for r in rows.values()))")
  [ "$pending" = "0" ] && break
  say "retry pass $extra for $pending episodes: start"
  run_step "$n"
  say "retry pass $extra: exit $? | $(python scripts/progress.py "$run")"
done
say "all phases done"
