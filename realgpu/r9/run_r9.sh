#!/usr/bin/env bash
# SlackSched r9: one-shot A100 run kit. One command, about 1.6 hours on an A100 80GB.
#
#   bash run_r9.sh 2>&1 | tee -a r9.log
#
# Safe to stop (Ctrl-C, lost SSH) and start again: finished runs are kept and skipped, a half-finished run
# is redone. Results go to r9_results/; r9_results.tgz is rebuilt after every experiment and at the end.
# Experiments, most important first (ONLY="1 2" runs a subset):
#   1  step-time diagnosis: EDF-Reject and Class-Priority at 120%, seed 1, with the engine step log
#   2  matched-load control: EDF-Reject (no cap) at the load the cap let through, seeds 1-3, plus one
#      EDF-Reject+Cap 120% seed-1 run on this machine
#   3  EDF-Late at 120%, seeds 1-3 (our scheduler class)
#   4  long runs, 4,000 requests at 120%: plain EDF and EDF-Triage (our scheduler class), with the step log
#   5  EDF-Triage at 120%, seed 1, with the step log
# Two server modes: P = vLLM priority mode (1, 2), F = FCFS mode with our class sorting (3-5). Our class is
# loaded in both so the step log is available; with policy "none" it leaves vLLM's own order untouched.
set -uo pipefail
KIT=$(cd "$(dirname "$0")" && pwd)
RG=$KIT/realgpu
OUT=${OUT:-$KIT/r9_results}
PY=${PY:-python3}
PORT=${PORT:-8000}
URL=${URL:-http://127.0.0.1:$PORT}
export MODEL=${MODEL:-meta-llama/Meta-Llama-3-8B}
[ -n "${HF_TOKEN:-}" ] || export WEIGHTS=${WEIGHTS:-NousResearch/Meta-Llama-3-8B}   # public copy, same weights as the paper's runs
N=${N:-1500}
NLONG=${NLONG:-4000}
WL_LONG=${WL_LONG:-_n4000}               # same workload files as the earlier long runs
ONLY=${ONLY:-"1 2 3 4 5"}
STEP_CTL=${STEP_CTL:-/tmp/slack_steplog_ctl}
export SLACK_POLICY_FILE=${SLACK_POLICY_FILE:-/tmp/slack_policy}   # written by loadgen.py, read by slack_scheduler.py
POLICY_FILE=$SLACK_POLICY_FILE
STEPLOG_LONG=${STEPLOG_LONG:-1}          # step log also on the two long runs (overhead at long queues)
VLLM_VERSION=${VLLM_VERSION:-0.34.0}
SERVER_WAIT_S=${SERVER_WAIT_S:-1800}
# EDF-Reject without the cap at the load the cap delivered: 1.2 x the share of offered tokens the cap sent
# to the engine inside the scored window, per seed, from the first cap runs (0.932, 0.940, 0.910).
MATCH_LOADS=${MATCH_LOADS:-"1:1.118 2:1.128 3:1.092"}
SERVE_P=${SERVE_P:-"SCHEDULER_CLS=slack_scheduler.SlackScheduler SCHED_POLICY=priority SLACK_STEP_LOG=$STEP_CTL bash serve.sh --port $PORT"}
SERVE_F=${SERVE_F:-"SCHEDULER_CLS=slack_scheduler.SlackScheduler SCHED_POLICY=fcfs SLACK_STEP_LOG=$STEP_CTL bash serve.sh --port $PORT"}

mkdir -p "$OUT/logs" "$OUT/metrics"
cd "$RG"
ulimit -n 65535 2>/dev/null || ulimit -n "$(ulimit -Hn)" 2>/dev/null || true
CAP=$($PY -c "import json;print(json.load(open('results/capacity.json'))['cap'])")   # first A100's 5.05 req/s, so loads mean what they meant
T_START=$(date +%s)

log() { echo "$(date +%H:%M:%S) [$(( ($(date +%s) - T_START) / 60 )) min] $*" | tee -a "$OUT/progress.log"; }
status() { echo "$*" > "$OUT/STATUS"; }

make_tar() {
  : > "$STEP_CTL" 2>/dev/null
  [ -d "$OUT" ] || return 0
  [ -f "$KIT/r9.log" ] && cp "$KIT/r9.log" "$OUT/logs/r9.log" 2>/dev/null
  (cd "$KIT" && tar czf r9_results.tgz.part "$(basename "$OUT")" && mv r9_results.tgz.part r9_results.tgz) \
    && log "tarball: $KIT/r9_results.tgz ($(du -h "$KIT/r9_results.tgz" | cut -f1))"
}

on_exit() {
  [ -n "${GPUMON:-}" ] && kill "$GPUMON" 2>/dev/null
  make_tar
}
trap on_exit EXIT
trap 'log "interrupted; rerun the same command to resume"; exit 130' INT TERM

server_up() { curl -sf "$URL/v1/models" >/dev/null 2>&1; }

gpu_free() {   # wait (up to 90 s) until no process holds GPU memory
  command -v nvidia-smi >/dev/null || return 0
  for _ in $(seq 1 45); do
    [ -z "$(nvidia-smi --query-compute-apps=pid --format=csv,noheader 2>/dev/null)" ] && return 0
    sleep 2
  done
  log "warning: GPU memory still in use after 90 s"
}

stop_server() {
  local pid
  pid=$(cat "$OUT/.server_pid" 2>/dev/null || true)
  # after a pod restart the saved pid may belong to something else
  if [ -n "$pid" ] && ! ps -p "$pid" -o command= 2>/dev/null | grep -q -E "serve|fake_"; then pid=""; fi
  if [ -n "$pid" ]; then kill -TERM -- "-$pid" 2>/dev/null || kill -TERM "$pid" 2>/dev/null; fi
  for _ in $(seq 1 30); do server_up || break; sleep 2; done
  if server_up; then   # a server we did not start (or that ignored TERM)
    pkill -f "vllm serve" 2>/dev/null; pkill -f "fake_server.py" 2>/dev/null; sleep 5
    server_up && pkill -9 -f "vllm serve" 2>/dev/null
  fi
  [ -n "$pid" ] && kill -9 -- "-$pid" 2>/dev/null
  rm -f "$OUT/.server_pid" "$OUT/.server_mode"
  gpu_free
}

start_server() {  # $1 = P or F
  local mode=$1 cmd
  if [ "$(cat "$OUT/.server_mode" 2>/dev/null)" = "$mode" ] && server_up; then return 0; fi
  server_up && log "a server is running in another mode; stopping it"
  stop_server
  [ "$mode" = P ] && cmd=$SERVE_P || cmd=$SERVE_F
  status "starting server mode $mode"
  log "starting server mode $mode: $cmd"
  local t0
  t0=$(date +%s)
  set -m                                 # own process group, so a restart also stops vLLM's engine process
  bash -c "exec env $cmd" >> "$OUT/logs/vllm_$mode.log" 2>&1 &
  local pid=$!
  set +m
  echo "$pid" > "$OUT/.server_pid"
  until server_up; do
    if ! kill -0 "$pid" 2>/dev/null; then
      log "server exited during start-up; last lines of logs/vllm_$mode.log:"; tail -n 30 "$OUT/logs/vllm_$mode.log"
      status "FAILED: server mode $mode did not start"; exit 1
    fi
    if [ $(( $(date +%s) - t0 )) -gt "$SERVER_WAIT_S" ]; then
      status "FAILED: server mode $mode not up after $SERVER_WAIT_S s"; log "server not up in time"; exit 1
    fi
    sleep 5
  done
  echo "$mode" > "$OUT/.server_mode"
  log "server mode $mode up after $(( $(date +%s) - t0 )) s"
}

scrape() { curl -sf "$URL/metrics" > "$OUT/metrics/$1.prom" 2>/dev/null || rm -f "$OUT/metrics/$1.prom"; }

est_s() {  # n load -> rough seconds for one run (arrivals + drain + overhead)
  $PY -c "n,l=$1,$2; print(int(n/(l*$CAP) + (150 if n > 2000 else 45) + 10))"
}

FAILS=0
run() {  # dir policy load seed n workload_suffix steplog(0|1) [extra loadgen args]
  local dir=$1 pol=$2 load=$3 seed=$4 n=$5 wl=$6 step=$7; shift 7
  local name="poisson_${pol}_L${load}_s${seed}_n${n}"
  local out="$OUT/$dir/$name.jsonl" steps="$OUT/$dir/$name.steps.jsonl"
  if [ -f "$out" ]; then log "skip $dir/$name (already done)"; return 0; fi
  mkdir -p "$OUT/$dir"
  rm -f "$out.tmp" "$steps"
  local extra=()
  if [ "$step" = 1 ]; then echo "$steps" > "$STEP_CTL"; extra=(--tag_rid); else : > "$STEP_CTL"; fi
  status "running $dir/$name"
  log "start $dir/$name (about $(( $(est_s "$n" "$load") / 60 + 1 )) min)"
  scrape "$dir.$name.before"
  local t0 rc
  t0=$(date +%s)
  $PY loadgen.py --url "$URL" --model "$MODEL" --policy "$pol" --load "$load" --cap "$CAP" --seed "$seed" \
    --n "$n" --workload_suffix "$wl" --policy_file "$POLICY_FILE" --out "$out.tmp" --progress ${extra[@]+"${extra[@]}"} "$@" 2>> "$OUT/logs/loadgen.log"
  rc=$?
  : > "$STEP_CTL"
  scrape "$dir.$name.after"
  if [ $rc -eq 0 ] && [ -s "$out.tmp" ]; then
    mv "$out.tmp" "$out"
    log "done  $dir/$name in $(( $(date +%s) - t0 )) s: $(tail -n 1 "$OUT/logs/loadgen.log")"
    $PY - "$out" <<'EOF' | tee -a "$OUT/progress.log"
import sys, score
s = score.score(sys.argv[1])
print(f"      chat on time {s['chat_ontime_mid']:.3f}, batch on time {s['batch_ontime_mid']:.3f}, "
      f"chat rejected {s['chat_rejected_mid']:.3f}, median TPOT {s['median_tpot_ms']:.0f} ms, errors {s['errors']}")
EOF
    [ "$step" = 1 ] && log "      step log: $(grep -c '"k":"s"' "$steps" 2>/dev/null || echo 0) steps, $(grep -c '"k":"r"' "$steps" 2>/dev/null || echo 0) first tokens"
  else
    FAILS=$((FAILS + 1))
    log "FAILED $dir/$name (loadgen exit $rc); see logs/loadgen.log. Continuing with the next run."
    server_up || { log "server is down; restarting it"; rm -f "$OUT/.server_mode"; }
  fi
}

want() { case " $ONLY " in *" $1 "*) return 0;; *) return 1;; esac; }

# ---------------------------------------------------------------- setup
status "setting up"
log "r9 kit: $KIT, results in $OUT, capacity $CAP req/s, experiments: $ONLY"
if [ "${SKIP_INSTALL:-0}" != 1 ]; then
  if ! $PY -c "import vllm, sys; sys.exit(vllm.__version__ != '$VLLM_VERSION')" 2>/dev/null; then
    log "installing vllm==$VLLM_VERSION (5-10 min)"
    $PY -m pip install -q "vllm==$VLLM_VERSION" >> "$OUT/logs/pip.log" 2>&1 || { status "FAILED: pip install vllm"; log "pip install failed; see logs/pip.log"; exit 1; }
  fi
  $PY -m pip install -q aiohttp pandas requests >> "$OUT/logs/pip.log" 2>&1
fi
export HF_HOME=${HF_HOME:-/root/.cache/huggingface}
if [ ! -f "$OUT/env.txt" ]; then
  { echo "started $(date -u)"; nvidia-smi 2>&1; $PY --version; $PY -c "import vllm; print('vllm', vllm.__version__)" 2>&1
    $PY -c "import torch; print('torch', torch.__version__, torch.version.cuda)" 2>&1
    $PY -m pip freeze 2>/dev/null | grep -i -E "^(vllm|torch|flashinfer|transformers)" ; nproc 2>/dev/null; free -g 2>/dev/null
    echo "MODEL=$MODEL WEIGHTS=${WEIGHTS:-$MODEL} CAP=$CAP"; (cd "$KIT" && shasum -a 256 run_r9.sh realgpu/*.py realgpu/*.sh 2>/dev/null || sha256sum run_r9.sh realgpu/*.py realgpu/*.sh)
  } > "$OUT/env.txt" 2>&1
fi
if command -v nvidia-smi >/dev/null; then
  nvidia-smi --query-gpu=timestamp,utilization.gpu,memory.used,clocks.sm,clocks.mem,power.draw,temperature.gpu,clocks_throttle_reasons.active \
    --format=csv -l 5 >> "$OUT/gpu.csv" 2>/dev/null &
  GPUMON=$!
fi
EST_TOTAL=0
for e in $ONLY; do case $e in 1) EST_TOTAL=$((EST_TOTAL+11));; 2) EST_TOTAL=$((EST_TOTAL+20));; 3) EST_TOTAL=$((EST_TOTAL+20));; 4) EST_TOTAL=$((EST_TOTAL+27));; 5) EST_TOTAL=$((EST_TOTAL+6));; esac; done
log "planned: about $EST_TOTAL min of runs plus about 10 min of install and server start-up"

# ---------------------------------------------------------------- mode P: vLLM priority mode
if want 1 || want 2; then
  start_server P
  [ -f "$OUT/calib_r9.json" ] || { log "calibration on this machine (warm-up; not used for deadlines)"; $PY calibrate.py --url "$URL" --model "$MODEL" --out "$OUT/calib_r9.json" > "$OUT/logs/calib_P.log" 2>&1 || log "calibration failed (non-fatal)"; }
fi
if want 1; then
  log "== experiment 1: step-time diagnosis =="
  start_server P; run diag edf_reject 1.2 1 "$N" "" 1
  start_server P; run diag class 1.2 1 "$N" "" 1
  make_tar
fi
if want 2; then
  log "== experiment 2: matched-load control for the batch cap =="
  for pair in $MATCH_LOADS; do
    seed=${pair%%:*}; load=${pair#*:}
    start_server P; run matched edf_reject "$load" "$seed" "$N" "" 0
    if [ "$seed" = 1 ]; then start_server P; run matched edf_reject_cap 1.2 1 "$N" "" 0 --batch_cap 32; fi
  done
  make_tar
fi

# ---------------------------------------------------------------- mode F: our scheduler class sorts
if want 3 || want 4 || want 5; then
  start_server F
  [ -f "$OUT/calib_r9_F.json" ] || $PY calibrate.py --url "$URL" --model "$MODEL" --reps 1 --out "$OUT/calib_r9_F.json" > "$OUT/logs/calib_F.log" 2>&1 || true
fi
if want 3; then
  log "== experiment 3: EDF-Late on hardware =="
  for seed in 1 2 3; do start_server F; run late edf_late 1.2 "$seed" "$N" "" 0; done
  make_tar
fi
if want 4; then
  log "== experiment 4: long runs ($NLONG requests at 120%) =="
  for pol in slack_edf edf_triage; do start_server F; run long "$pol" 1.2 1 "$NLONG" "$WL_LONG" "$STEPLOG_LONG"; done
  make_tar
fi
if want 5; then
  log "== experiment 5: EDF-Triage with the step log =="
  start_server F; run diag edf_triage 1.2 1 "$N" "" 1
fi

# ---------------------------------------------------------------- wrap up
status "scoring"
files=$(find "$OUT" -name "poisson_*.jsonl" ! -name "*.steps.jsonl" | sort)
if [ -n "$files" ]; then
  # shellcheck disable=SC2086
  SCORE_CSV="$OUT/summary.csv" $PY score.py $files > "$OUT/score.txt" 2>&1 || true
  cat "$OUT/score.txt"
fi
if [ "$FAILS" -eq 0 ]; then status "DONE"; date -u > "$OUT/DONE"; else status "DONE with $FAILS failed runs"; date -u > "$OUT/DONE"; fi
log "all done ($FAILS failed runs); total $(( ($(date +%s) - T_START) / 60 )) min"
make_tar
trap - EXIT
[ -n "${GPUMON:-}" ] && kill "$GPUMON" 2>/dev/null
if [ "${STOP_SERVER_AT_END:-1}" = 1 ]; then stop_server; fi
echo
echo "Send back: $KIT/r9_results.tgz"
if [ "${AUTOSTOP:-0}" = 1 ] && command -v runpodctl >/dev/null && [ -n "${RUNPOD_POD_ID:-}" ]; then
  log "AUTOSTOP=1: stopping this pod"; runpodctl stop pod "$RUNPOD_POD_ID"
fi
