#!/usr/bin/env bash
# Run the whole real-GPU plan. Safe to stop and start again: finished runs are skipped.
# Usage: bash run_all.sh            (main runs: 4 policies x 4 loads x 3 seeds, random arrivals)
#        EXTRA=1 bash run_all.sh    (also real arrival times for class and edf_reject at 85% and 100%)
set -euo pipefail
cd "$(dirname "$0")"
URL=${URL:-http://localhost:8000}
N=${N:-2500}
mkdir -p results/runs
until curl -sf "$URL/health" >/dev/null 2>&1 || curl -sf "$URL/v1/models" >/dev/null 2>&1; do echo "waiting for server..."; sleep 10; done
[ -f results/calib.json ] || python3 calibrate.py --url "$URL"
[ -f results/capacity.json ] || python3 capacity.py --url "$URL"
CAP=$(python3 -c "import json;print(json.load(open('results/capacity.json'))['cap'])")
echo "capacity: $CAP requests/s"
run() {  # policy load seed arrivals
  out="results/runs/${4}_${1}_L${2}_s${3}.jsonl"
  [ -f "$out" ] && return 0
  python3 loadgen.py --url "$URL" --policy "$1" --load "$2" --cap "$CAP" --seed "$3" --arrivals "$4" --n "$N" --out "$out.tmp" && mv "$out.tmp" "$out"
}
for seed in 1 2 3; do for load in 0.7 0.85 1.0 1.2; do for pol in fcfs class edf edf_reject; do
  run $pol $load $seed poisson
done; done; done
if [ "${EXTRA:-0}" = 1 ]; then
  for seed in 1 2 3; do for load in 0.85 1.0; do for pol in class edf_reject; do run $pol $load $seed trace_conv; done; done; done
fi
python3 score.py results/runs/*.jsonl
