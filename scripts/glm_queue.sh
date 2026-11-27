#!/usr/bin/env bash
# The GLM queue (docs/remaining/01 §5, C17): while GLM's M1 runs at 9 slots, at most ONE
# extra GLM request may exist. Every GLM-calling extra command runs through this wrapper,
# which holds an exclusive lock on results/.glm-queue.lock for the command's whole life,
# so the commands run one after another (and each must itself use one GLM worker).
#   scripts/glm_queue.sh python -m mca audit annotate --wave-dir results/audit/tuning \
#       --annotator ann-glm-high --concurrency 1 --user-approved "..."
# No outcome access: it only runs the command it is given. flock(1) where installed
# (Linux); macOS's lockf(1) otherwise.
set -euo pipefail
if [ "$#" -eq 0 ]; then
  echo "usage: scripts/glm_queue.sh COMMAND [ARGS...]" >&2
  exit 2
fi
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LOCK="${GLM_QUEUE_LOCK:-$ROOT/results/.glm-queue.lock}"
mkdir -p "$(dirname "$LOCK")"
echo "$(date -u +%FT%TZ) glm-queue: waiting for $LOCK: $*" >&2
if command -v flock >/dev/null 2>&1; then
  exec flock "$LOCK" "$@"
elif command -v lockf >/dev/null 2>&1; then
  exec lockf -k "$LOCK" "$@"
else
  echo "glm-queue: neither flock nor lockf is available" >&2
  exit 3
fi
