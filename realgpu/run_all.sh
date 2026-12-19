#!/usr/bin/env bash
# Run the whole real-GPU plan. Safe to stop and start again: finished runs are skipped.
# Usage: bash run_all.sh            (main runs: 4 policies x 4 loads x 3 seeds, random arrivals)
#        EXTRA=1 bash run_all.sh    (also real arrival times for class and edf_reject at 85% and 100%)
# Overrides (for a dry run): MODEL, N, SEEDS, LOADS, POLICIES, URL
set -euo pipefail
cd "$(dirname "$0")"
URL=${URL:-http://127.0.0.1:8000}
ulimit -n 65535 2>/dev/null || ulimit -n "$(ulimit -Hn)"   # one open connection per waiting request; default 1024 is too few
MODEL=${MODEL:-meta-llama/Meta-Llama-3-8B}
N=${N:-2500}
SEEDS=${SEEDS:-"1 2 3"}
LOADS=${LOADS:-"0.7 0.85 1.0 1.2"}
POLICIES=${POLICIES:-"fcfs class edf edf_reject"}
mkdir -p results/runs
until curl -sf "$URL/v1/models" >/dev/null 2>&1; do echo "waiting for server..."; sleep 10; done
[ -f results/calib.json ] || python3 calibrate.py --url "$URL" --model "$MODEL"
[ -f results/capacity.json ] || python3 capacity.py --url "$URL" --model "$MODEL" --n "$(( N < 1500 ? N : 1500 ))"
CAP=$(python3 -c "import json;print(json.load(open('results/capacity.json'))['cap'])")
echo "capacity: $CAP requests/s"
run() {  # policy load seed arrivals
  out="results/runs/${4}_${1}_L${2}_s${3}.jsonl"
  [ -f "$out" ] && return 0
  echo "$(date +%T) run $out"
  python3 loadgen.py --url "$URL" --model "$MODEL" --policy "$1" --load "$2" --cap "$CAP" --seed "$3" \
    --arrivals "$4" --n "$N" --out "$out.tmp" && mv "$out.tmp" "$out"
}
for seed in $SEEDS; do for load in $LOADS; do for pol in $POLICIES; do
  run "$pol" "$load" "$seed" poisson
done; done; done
if [ "${EXTRA:-0}" = 1 ]; then
  for seed in $SEEDS; do for load in 0.85 1.0; do for pol in class edf_reject; do run "$pol" "$load" "$seed" trace_conv; done; done; done
fi
python3 score.py results/runs/*.jsonl
