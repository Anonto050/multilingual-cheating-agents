#!/bin/bash
# Log the REVIVE settings to the run's phases log, then hand over to run_phases.sh.
#   REVIVE=... REVIVE_BEFORE=... scripts/with_env_log.sh MODEL CONFIG LIMITS WAIT_PID CONC
cd "$(dirname "$0")/.." || exit 1
name=$(.venv/bin/python -c "import tomllib;print(tomllib.load(open('$2','rb'))['name'])")
echo "$(date '+%F %T') driver start: REVIVE=${REVIVE:-<unset>} REVIVE_BEFORE=${REVIVE_BEFORE:-<unset>}" >> "results/$name-$1.phases.log"
exec scripts/run_phases.sh "$@"
