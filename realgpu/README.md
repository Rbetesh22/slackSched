# Real-GPU check (item 8)

Goal: check that the simulator's main result also shows on real hardware. Same model and GPU type as the
simulator (Llama-3-8B on one A100 80GB), same requests (exported from the simulator), same deadlines and scoring.

## What runs

| Policy | How it's done on real vLLM |
|---|---|
| `fcfs` | every request priority 0 (first come, first served) |
| `class` | chat priority 0, batch 1: vLLM's own priority mode |
| `edf` | priority = the request's deadline (ms): earliest deadline first |
| `edf_reject` | `edf` + the load sender cancels a request that hasn't shown its first word and can no longer make its deadline |

Main plan: 4 policies x loads 70/85/100/120% of measured capacity x 3 seeds = 48 runs of 2,500 requests
(about 5-6 min each, about 4.5 hours). `EXTRA=1` adds real arrival times (12 more runs).

## GPU day, step by step

1. Rent one **A100 80GB** with a PyTorch/CUDA image (RunPod or gpu.ai). Open ports are not needed; everything runs on the machine.
2. On Hugging Face, accept the Llama-3-8B license once (https://huggingface.co/meta-llama/Meta-Llama-3-8B) and make a read token.
3. On the GPU machine:
   ```bash
   git clone https://github.com/Rbetesh22/slackSched.git && cd slackSched/realgpu
   pip install vllm aiohttp pandas requests
   export HF_TOKEN=hf_...            # your own token; never commit it
   tmux new -s vllm 'bash serve.sh'  # starts the server (first start downloads ~16 GB)
   tmux new -s runs 'bash run_all.sh 2>&1 | tee run.log'
   ```
   `run_all.sh` waits for the server, measures prompt-reading speed (`calibrate.py`) and capacity (`capacity.py`),
   then does all runs. Stop and restart it any time: finished runs are skipped.
4. When done: `python3 score.py results/runs/*.jsonl`, then copy back `results/` (or commit it) and **stop the machine**.

Tip: test everything first on a cheap GPU (L4) with a small model:
`MODEL=Qwen/Qwen2.5-0.5B bash serve.sh` and `MODEL` passed to the scripts with `--model`.

## Files

- `make_workloads.py`: exports the simulator's requests (already done: `workloads/*.npz`, 2,500 requests, seeds 1-5, random and real-conv timing).
- `loadgen.py`: sends one run's requests at their planned times and records first word / finish time per request.
- `calibrate.py`: prompt-reading time on an idle server (sets chat deadlines, like the simulator) -> `results/calib.json`.
- `capacity.py`: requests finished per second when flooded -> `results/capacity.json`.
- `score.py`: same scoring as the simulator (middle 60%, chat first word on time, word speed <= 50 ms, batch within 120 s; turned-away = missed).
- `serve.sh`: vLLM settings matching the simulator's newer design (512-token steps, 128 requests at once, priority scheduling, no prefix caching).
- `fake_server.py`: a stand-in server used only to test these scripts without a GPU. Not for results.

## Known differences from the simulator

- Turn-away is done by the load sender, which can only see "no first word yet". A request whose prompt is half read can still be cancelled; in the simulator only requests still in the waiting line are.
- The prompt is random token ids of the right length, not real text. Speed depends on length, not content, so this is fine.
- vLLM's priority mode can kick out a running lower-priority request when memory runs short; the simulator's kick-out rule is "latest arrival". With 80 GB this should rarely happen.
