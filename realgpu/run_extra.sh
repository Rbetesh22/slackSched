#!/usr/bin/env bash
# Extra real-GPU runs (Dec 2): batch cap, and long runs to stress batch deadlines.
set -uo pipefail
cd "$(dirname "$0")"
URL=${URL:-http://127.0.0.1:8000}
MODEL=${MODEL:-meta-llama/Meta-Llama-3-8B}
ulimit -n 65535 2>/dev/null || true
until curl -sf "$URL/v1/models" >/dev/null 2>&1; do echo "waiting for server..."; sleep 10; done
CAP=$(python3 -c "import json;print(json.load(open('results/capacity.json'))['cap'])")
mkdir -p results/extra
run() {  # policy load seed n suffix
  out="results/extra/poisson_${1}_L${2}_s${3}_n${4}.jsonl"
  [ -f "$out" ] && return 0
  echo "$(date +%T) run $out"
  python3 loadgen.py --url "$URL" --model "$MODEL" --policy "$1" --load "$2" --cap "$CAP" --seed "$3" \
    --n "$4" --workload_suffix "$5" --batch_cap "${BATCH_CAP:-32}" --out "$out.tmp" && mv "$out.tmp" "$out"
}
# 0. control: repeat one earlier run on this machine to check it matches the first A100
run edf_reject 1.2 1 1500 ""
# 1. batch cap vs plain turn-away (plain turn-away runs already exist in results/runs)
for seed in 1 2 3; do for load in 1.0 1.2; do run edf_reject_cap $load $seed 1500 ""; done; done
# 2. long overload runs: 4,000 requests at 120% load
for pol in edf_reject_cap edf_reject class; do run $pol 1.2 1 4000 _n4000; done
python3 score.py results/extra/*.jsonl
