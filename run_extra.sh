#!/usr/bin/env bash
# Experiment pack: run every new simulator grid (see EXPERIMENTS.md), then build the tables.
# Resumable: each grid skips runs already in its results file (failed runs are retried), so stop and
# restart freely.   Usage:  WORKERS=4 ./run_extra.sh        (GRIDS="x_noise x_cap" to run a subset)
set -euo pipefail
cd "$(dirname "$0")"
WORKERS="${WORKERS:-2}"
GRIDS="${GRIDS:-x_rewindow x_baselines x_noise x_short x_cap x_longbatch_cap x_longbatch x_late x_gpus_fix}"
export VIDUR_DIR="${VIDUR_DIR:-$PWD/vidur}"
[ -d "$VIDUR_DIR" ] || { echo "no Vidur at $VIDUR_DIR: run ./setup.sh first (or set VIDUR_DIR)"; exit 1; }
mkdir -p results/final logs

# Warm-up, one process: the first simulation trains Vidur's timing models (~20-25 min, once). Doing it
# before the parallel workers start keeps them from all training at the same time.
if [ ! -f results/final/.x_warm ]; then
  echo "$(date +%T) warm-up (trains Vidur's timing models on first use)"
  python3 slacksim.py '{"strategy": "fcfs", "qps": 2, "n": 50, "seed": 1, "sched": "sarathi"}' >/dev/null
  python3 slacksim.py '{"strategy": "fcfs", "qps": 2, "n": 50, "seed": 1}' >/dev/null
  touch results/final/.x_warm
fi

for g in $GRIDS; do
  echo "$(date +%T) grid $g"
  python3 sweep.py "$g" "results/final/$g.jsonl" "$WORKERS" 2>&1 | tee -a "logs/$g.log"
done

python3 - <<'PY'
import json, glob
for f in sorted(glob.glob("results/final/x_*.jsonl")):
    rows = [l for l in open(f) if l.strip()]
    bad = sum('"error"' in l for l in rows)
    if bad:
        print(f"WARNING {f}: {bad} failed runs recorded; rerun ./run_extra.sh to retry them (see logs/)")
PY
python3 analyze_extra.py results/final results/final/extra_summary.md > /dev/null
echo "$(date +%T) done. Send back: results/final/x_*.jsonl and results/final/extra_summary.md"
echo "  e.g.  tar czf x_results.tgz results/final/x_*.jsonl results/final/extra_summary.md logs/"
