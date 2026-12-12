#!/usr/bin/env bash
# Re-run every seeded job in the isolated runner and overwrite demo_data/receipts/*.json.
# Needs Docker and the runner image (docker build -t skill-issue-runner:local runner/).
set -euo pipefail
cd "$(dirname "$0")/.."
PY=${PYTHON:-python3}
for job in demo_data/problems/*/; do
  sid=$("$PY" -c "import json,sys;print(json.load(open(sys.argv[1]))['submission_id'])" "$job/meta.json")
  "$PY" runner/run.py --job "$job" --out "demo_data/receipts/$sid.json"
done
