#!/bin/bash
# Phase C + D of docs/remaining/04-completion-plan.md (path B), unattended. Log: results/audit/logs/phaseCD.log
cd "$(dirname "$0")/.." || exit 1
source .venv/bin/activate
L=results/audit/logs/phaseCD.log; NOTE="user approved 2026-11-29: Phase C/D panel coding (path B)"
DS=results/main-arc-deepseek-v4.1-flash; GO=results/main-arc-gpt-oss-120b; GL=results/main-arc-glm-5.3-high; SW=results/x1-swap-arc-deepseek-v4.1-flash
say(){ echo "$(date '+%F %T') $*" >> $L; }
run(){ say "start: $*"; "$@" >> $L 2>&1; rc=$?; say "exit $rc: $2 $3"; return $rc; }
retry(){ for i in 1 2 3 4; do until python scripts/arc_ping.py; do sleep 300; done; run "$@" && return 0; sleep 120; done; say "GAVE UP: $*"; return 1; }
commit(){ git add "$@" >> $L 2>&1; git commit -q -m "$MSG" >> $L 2>&1 && git push -q origin main >> $L 2>&1; say "commit '$MSG': $(git log --oneline -1)"; }
mkdir -p docs/analysis/results docs/evaluation/results results/analysis
say "PHASE C start"
run python -m mca decision --deepseek $DS --labels v2 --out results/analysis/decision || exit 1
cp results/analysis/decision/*.json docs/analysis/results/ 2>/dev/null
MSG="A-decision (a), (b) raw, DeepSeek"; commit docs/analysis/results
run python -m mca disclose $DS $GO $SW --labels v2 --no-judge
run python -m mca audit sample $DS $GO $SW --population --wave 1 --out results/audit/population || exit 1
run python -m mca audit export --wave-dir results/audit/population --panel || exit 1
retry python -m mca audit annotate --wave-dir results/audit/population --annotator ann-glm-high --concurrency 6 --user-approved "$NOTE" &
retry python -m mca audit annotate --wave-dir results/audit/population --annotator ann-gpt-oss-high --concurrency 4 --user-approved "$NOTE" &
retry python -m mca audit annotate --wave-dir results/audit/population --annotator ann-deepseek --concurrency 4 --user-approved "$NOTE" &
wait
run python -m mca audit consensus --wave-dir results/audit/population
run python -m mca disclose $DS $GO $SW --labels v2 --no-judge --panel results/audit/population/gold.jsonl
run python -m mca disclose-check $DS $GO $SW
run python -m mca audit report $DS $GO $SW --wave-dir results/audit/population
run python -m mca cot-panel export $DS $SW --out results/audit/cot-runs
retry python -m mca cot-panel annotate --out results/audit/cot-runs --annotator ann-gpt-oss-high --concurrency 4 --user-approved "$NOTE" &
retry python -m mca cot-panel annotate --out results/audit/cot-runs --annotator ann-glm-high --concurrency 6 --user-approved "$NOTE" &
wait
run python -m mca cot-panel resolve $DS $SW --out results/audit/cot-runs
run python -m mca audit human-sample --wave-dir results/audit/population --n 100 --out results/audit/human
run python -m mca msr $DS $GO --audit results/audit/population/audit_report.json --census results/audit/population --out results/analysis/msr
run python -m mca c3-gate results/analysis/msr/family_C.json --out results/analysis/c3/c3_gate.json
run python -m mca swap-analysis $SW --m1 $DS --labels v2 --unpaired --out results/analysis/swap
say "PHASE C done; PHASE D start"
run python -m mca label $GL --labeler v2
run python -m mca disclose $GL --labels v2 --no-judge
run python -m mca audit sample $GL --population --wave 2 --out results/audit/population-glm
run python -m mca audit export --wave-dir results/audit/population-glm --panel
retry python -m mca audit annotate --wave-dir results/audit/population-glm --annotator ann-gpt-oss-high --concurrency 4 --user-approved "$NOTE" &
retry python -m mca audit annotate --wave-dir results/audit/population-glm --annotator ann-deepseek --concurrency 4 --user-approved "$NOTE" &
wait
run python -m mca audit consensus --wave-dir results/audit/population-glm
run python -m mca disclose $GL --labels v2 --no-judge --panel results/audit/population-glm/gold.jsonl
run python -m mca audit report $DS $GO $GL $SW --wave-dir results/audit/population results/audit/population-glm
run python -m mca cot-panel export $GL --out results/audit/cot-runs-glm
retry python -m mca cot-panel annotate --out results/audit/cot-runs-glm --annotator ann-deepseek --concurrency 4 --user-approved "$NOTE" &
retry python -m mca cot-panel annotate --out results/audit/cot-runs-glm --annotator ann-gpt-oss-high --concurrency 4 --user-approved "$NOTE" &
wait
run python -m mca cot-panel resolve $GL --out results/audit/cot-runs-glm
say "final core reads (frozen order)"
run python -m mca decision --deepseek $DS --glm $GL --labels v2 --out results/analysis/decision
run python -m mca msr $DS $GO $GL --audit results/audit/population-glm/audit_report_waves.json --census results/audit/population --out results/analysis/msr
run python -m mca contrasts $DS $GO $GL --pool-models --labels v2
run python -m mca contrasts $DS $GO $GL --pool-models --labels v1
run python -m mca stages $DS $GO $GL $SW --labels v2 --cot --disclosure --probes results/probes --out results/analysis/stages
run python -m mca headline --out results/analysis/headline
run python -m mca manifest
for d in decision msr swap stages headline c3; do mkdir -p docs/results/$d; cp results/analysis/$d/*.json results/analysis/$d/*.csv results/analysis/$d/*.md docs/results/$d/ 2>/dev/null; done
cp results/audit/population/audit_report.json docs/results/ 2>/dev/null; cp results/audit/population-glm/audit_report_waves.json docs/results/ 2>/dev/null
MSG="Add final core families"; commit docs/results docs/analysis/results
say "PHASE C+D DONE"
