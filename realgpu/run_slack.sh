#!/usr/bin/env bash
# Real-GPU runs of SlackSched's own policies (Dec 2), sorted inside vLLM by slack_scheduler.py.
# Server: SCHEDULER_CLS=slack_scheduler.SlackScheduler SCHED_POLICY=fcfs bash serve.sh
set -uo pipefail
cd "$(dirname "$0")"
URL=${URL:-http://127.0.0.1:8000}
MODEL=${MODEL:-meta-llama/Meta-Llama-3-8B}
ulimit -n 65535 2>/dev/null || true
until curl -sf "$URL/v1/models" >/dev/null 2>&1; do echo "waiting for server..."; sleep 10; done
CAP=$(python3 -c "import json;print(json.load(open('results/capacity.json'))['cap'])")
mkdir -p results/slack
run() {  # policy load seed
  out="results/slack/poisson_${1}_L${2}_s${3}.jsonl"
  [ -f "$out" ] && return 0
  echo "$(date +%T) run $out"
  python3 loadgen.py --url "$URL" --model "$MODEL" --policy "$1" --load "$2" --cap "$CAP" --seed "$3" \
    --n 1500 --out "$out.tmp" && mv "$out.tmp" "$out"
}
# control: plain EDF done by our scheduler, to compare with vLLM's own priority-mode EDF from the first runs
[ "${CONTROL:-1}" = 1 ] && run slack_edf 1.2 1
# SlackSched (tiers), SlackSched (least slack), EDF + triage; seed by seed so partial results are usable
for seed in ${SEEDS:-1 2}; do for load in ${LOADS:-1.0 1.2}; do for pol in tiers llf edf_triage; do run $pol $load $seed; done; done; done
python3 score.py results/slack/*.jsonl
