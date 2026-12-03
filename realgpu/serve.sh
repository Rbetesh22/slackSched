#!/usr/bin/env bash
# Start vLLM with settings that match the simulator's "newer design" (Vidur Sarathi scheduler):
# 512 tokens per step (chunked prefill), at most 128 requests at once, prompt+answer up to 4096 tokens.
# Priority scheduling is on for every policy (FCFS = everyone priority 0). Prefix caching is off because
# the simulator doesn't model it (and our prompts are random token ids anyway).
# Meta's own repo needs HF_TOKEN with the license accepted; WEIGHTS=NousResearch/Meta-Llama-3-8B is a public copy of the same weights.
set -euo pipefail
MODEL=${MODEL:-meta-llama/Meta-Llama-3-8B}     # name the scripts use
WEIGHTS=${WEIGHTS:-$MODEL}                       # where the weights come from (e.g. an ungated copy)
# SlackSched policies inside vLLM: SCHEDULER_CLS=slack_scheduler.SlackScheduler (needs SCHED_POLICY=fcfs:
# requests then carry their deadline in vllm_xargs instead of a priority number)
HERE=$(cd "$(dirname "$0")" && pwd)
EXTRA=()
if [ -n "${SCHEDULER_CLS:-}" ]; then
  export PYTHONPATH="$HERE${PYTHONPATH:+:$PYTHONPATH}" SLACK_CALIB=${SLACK_CALIB:-$HERE/results/calib.json}
  EXTRA=(--scheduler-cls "$SCHEDULER_CLS")
fi
exec vllm serve "$WEIGHTS" --served-model-name "$MODEL" "${EXTRA[@]}" \
  --dtype bfloat16 \
  --max-model-len 4096 \
  --max-num-seqs 128 \
  --max-num-batched-tokens 512 \
  --enable-chunked-prefill \
  --scheduling-policy ${SCHED_POLICY:-priority} \
  --no-enable-prefix-caching \
  --gpu-memory-utilization 0.90 \
  --port 8000 "$@"
