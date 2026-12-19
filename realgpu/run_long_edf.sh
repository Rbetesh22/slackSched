#!/usr/bin/env bash
# OPTIONAL hardware control (audit N3): one 4,000-request (about 11 min) run each of EDF and EDF-Triage at
# 120% load, same workload file, load, capacity and scoring as the existing long runs (run_extra.sh, step 2).
# Both policies run inside our scheduler class on ONE server, so engine mode and machine are the same for both.
#
#   tmux new -s vllm 'SCHEDULER_CLS=slack_scheduler.SlackScheduler SCHED_POLICY=fcfs bash serve.sh'
#   tmux new -s runs 'bash run_long_edf.sh 2>&1 | tee long_edf.log'
#
# results/capacity.json must be the capacity measured on the first A100 (5.05 req/s, shipped) so 120% means
# the same as before; results/calib.json likewise. Set WL=_pre8000_n4000 to use workloads exported with
# PREFIX_OF=8000 (exact simulator requests) instead of the shipped _n4000 files the earlier long runs used.
set -uo pipefail
cd "$(dirname "$0")"
URL=${URL:-http://127.0.0.1:8000}
MODEL=${MODEL:-meta-llama/Meta-Llama-3-8B}
WL=${WL:-_n4000}
ulimit -n 65535 2>/dev/null || true
until curl -sf "$URL/v1/models" >/dev/null 2>&1; do echo "waiting for server..."; sleep 10; done
CAP=$(python3 -c "import json;print(json.load(open('results/capacity.json'))['cap'])")
mkdir -p results/long_edf
for pol in ${POLICIES:-slack_edf edf_triage}; do   # slack_edf = plain EDF done by our scheduler class
  out="results/long_edf/poisson_${pol}_L1.2_s1${WL}.jsonl"
  [ -f "$out" ] && continue
  echo "$(date +%T) run $out"
  python3 loadgen.py --url "$URL" --model "$MODEL" --policy "$pol" --load 1.2 --cap "$CAP" --seed 1 \
    --n 4000 --workload_suffix "$WL" --out "$out.tmp" --progress && mv "$out.tmp" "$out"
done
SCORE_CSV=results/long_edf/summary.csv python3 score.py results/long_edf/*.jsonl   # keeps results/real_summary.csv as shipped
