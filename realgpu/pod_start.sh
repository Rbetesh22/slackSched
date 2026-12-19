#!/usr/bin/env bash
# Everything a rented GPU machine needs to do, start to finish, with nobody logged in.
#
# Set as the pod's start command (Runpod "Container Start Command"):
#   bash -c 'git clone https://github.com/Rbetesh22/slackSched.git /workspace/slackSched && bash /workspace/slackSched/realgpu/pod_start.sh'
#
# Secrets / environment variables set on the pod (never in the repo or the chat):
#   GITHUB_TOKEN  optional; fine-grained token with "Contents: read and write" on Rbetesh22/slackSched only
#   HF_TOKEN      optional; without it the public copy NousResearch/Meta-Llama-3-8B is used
# Optional:
#   DRYRUN=1      small free model, 300 requests per run, 2 policies x 2 loads x 1 seed (~15 min, checks the setup)
#   EXTRA=1       also the real-arrival-time runs
#   AUTOSTOP=0    leave the machine running at the end (default: stop it)
#
# Progress and results are pushed every PUSH_EVERY seconds to the branch realgpu-results (realgpu-dryrun
# for a dry run), so they can be read from GitHub while the runs go on. A file DONE (or FAILED) marks the end.
set -uo pipefail
REPO_DIR=$(cd "$(dirname "$0")/.." && pwd)
cd "$REPO_DIR/realgpu"
PUSH_EVERY=${PUSH_EVERY:-600}
if [ "${DRYRUN:-0}" = 1 ]; then
  BRANCH=realgpu-dryrun
  export MODEL=${MODEL:-Qwen/Qwen2.5-0.5B} N=${N:-300} SEEDS=${SEEDS:-1} LOADS=${LOADS:-"0.85 1.2"} POLICIES=${POLICIES:-"fcfs edf_reject"}
else
  BRANCH=realgpu-results
  export MODEL=${MODEL:-meta-llama/Meta-Llama-3-8B}
  # no Hugging Face token: use the public copy of the same Llama-3-8B weights
  [ -n "${HF_TOKEN:-}" ] || export WEIGHTS=${WEIGHTS:-NousResearch/Meta-Llama-3-8B}
fi
mkdir -p results logs
# Runpod images point these caches at /workspace, which may be a small volume: keep big downloads on the container disk
export HF_HOME=${POD_CACHE:-/root/.cache}/huggingface PIP_CACHE_DIR=${POD_CACHE:-/root/.cache}/pip UV_CACHE_DIR=${POD_CACHE:-/root/.cache}/uv

git config user.name "SlackSched GPU runner"
git config user.email "sc5811@columbia.edu"
git checkout -B "$BRANCH" >/dev/null 2>&1
if git ls-remote --exit-code --heads origin "$BRANCH" >/dev/null 2>&1; then   # resume after a restart
  git fetch -q origin "$BRANCH" && git checkout -q "origin/$BRANCH" -- results 2>/dev/null || true
fi

push() {  # $1 = message (skipped without GITHUB_TOKEN; results stay on the machine)
  [ -n "${GITHUB_TOKEN:-}" ] || return 0
  tail -n 200 logs/vllm.log > results/vllm_log_tail.txt 2>/dev/null || true
  cp logs/run.log results/run_log.txt 2>/dev/null || true
  git add -f results >/dev/null 2>&1
  git commit -q -m "$1" >/dev/null 2>&1 || true
  for i in 1 2 3; do git push -q -f origin "HEAD:$BRANCH" && return 0; sleep 20; done
}

finish() {  # $1 = DONE or FAILED
  date > "results/$1"
  push "real-GPU runs: $1"
  if [ "${AUTOSTOP:-1}" = 1 ] && command -v runpodctl >/dev/null && [ -n "${RUNPOD_POD_ID:-}" ]; then
    runpodctl stop pod "$RUNPOD_POD_ID"
  fi
  exit 0
}

{ echo "started $(date -u)"; nvidia-smi; python3 --version; } > results/env.txt 2>&1
echo "setting up" > results/STATUS; push "real-GPU runs: setting up"

[ "${SKIP_INSTALL:-0}" = 1 ] || python3 -c "import vllm" 2>/dev/null || pip install -q vllm >> logs/pip.log 2>&1 || { echo "pip install vllm failed" > results/STATUS; finish FAILED; }
pip install -q aiohttp pandas requests >> logs/pip.log 2>&1
python3 -c "import vllm; print('vllm', vllm.__version__)" >> results/env.txt 2>&1 || true

${SERVE_CMD:-bash serve.sh} > logs/vllm.log 2>&1 &
SERVER=$!
for i in $(seq 1 120); do   # up to 20 min for the model download and start-up
  curl -sf http://127.0.0.1:8000/v1/models >/dev/null && break
  kill -0 $SERVER 2>/dev/null || { echo "vLLM server exited during start-up (see vllm_log_tail.txt)" > results/STATUS; finish FAILED; }
  sleep 10
done
curl -sf http://127.0.0.1:8000/v1/models >/dev/null || { echo "vLLM server did not start in 20 min" > results/STATUS; finish FAILED; }

echo "running" > results/STATUS; push "real-GPU runs: server up"
( while true; do sleep "$PUSH_EVERY"; push "real-GPU runs: progress $(ls results/runs/*.jsonl 2>/dev/null | wc -l) runs"; done ) &
PUSHER=$!

bash ${RUN_SCRIPT:-run_all.sh} > logs/run.log 2>&1
RC=$?
kill $PUSHER 2>/dev/null
python3 score.py results/runs/*.jsonl results/extra/*.jsonl results/slack/*.jsonl > results/score.txt 2>&1 || true
if [ $RC -eq 0 ]; then echo "finished" > results/STATUS; finish DONE
else echo "run_all.sh failed with code $RC (see run_log.txt)" > results/STATUS; finish FAILED; fi
