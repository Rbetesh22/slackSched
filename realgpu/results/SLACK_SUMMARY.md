# SlackSched on the real GPU (Dec 2-3)

Third A100 80GB PCIe machine on Runpod (secure), vLLM 0.34, Llama-3-8B, same requests, settings and measured capacity
(5.05 requests/s) as `SUMMARY.md`. 1,500 requests per run, **2 runs per setting** (budget), middle 60% scored.

**How:** SlackSched's policies need the waiting line re-sorted at every step (spare time changes as requests wait), which
vLLM's fixed priority numbers cannot do. `slack_scheduler.py` plugs into vLLM as a custom scheduler class
(`--scheduler-cls`); before every step it re-sorts the waiting line with the same rules as the simulator (`slacksim.key_fn`).
Each request carries its deadline and type in `vllm_xargs`; the word pace is measured live. Batching, memory and timing are
vLLM's own. It builds on vLLM's default (async) scheduler, like the earlier runs.

**Control:** plain EDF sorted by our class at 120% load got 46% of chats on time vs 47% for vLLM's own EDF (priority mode)
in the first runs, and 0% for FCFS. So the hook re-sorts the line as intended.

## Chats on time, real A100 (average of runs 1 and 2)

| policy | 100% load | 120% load | slowest 1% of served chats at 120% |
|---|---|---|---|
| FCFS | 57% | 0% | 38 s |
| Class priority (vLLM priority mode) | 78% | 43% | 2.4 s |
| EDF | 82% | 47% | 2.7 s |
| **SlackSched (tiers)** | **86%** | **56%** | **3.4 min** |
| **SlackSched (least slack)** | **84%** | **55%** | **3.6 min** |
| **EDF + triage** | **84%** | **59%** | **3.5 min** |
| EDF + turn away | 89% | 63% (38% turned away) | 1.3 s |
| EDF + turn away + batch cap 32 | 87% | 75% (25% turned away) | 1.3 s |

Bold rows are the new runs (`results/slack/` in the raw file). Other rows: runs 1 and 2 from `real_summary.csv` and
`EXTRA_SUMMARY.md`, same machine type, requests and capacity. Batch on time was 100% (or 99%) for every policy here (short runs).
Chats fully on time (first word and word speed) at 100% load: SlackSched tiers 55%, least slack 52%, EDF + triage 54%,
EDF + turn away 80%, plain EDF 52%; at 120% load 0-2% for all policies without the cap.

## What this says

1. **SlackSched beats today's options on real hardware:** at 120% load it keeps 56% of chats on time vs 47% for EDF, 43% for
   vLLM's priority mode and 0% for FCFS.
2. **But turning hopeless requests away beats it**, as in the simulator: 63% (89% at full load), and 75% with the batch cap.
   SlackSched's tiers and least-slack versions land with EDF + triage, all three within a few points.
3. **SlackSched keeps serving hopeless chats late**, like triage: its slowest 1% of served chats wait about 3.5 minutes at 120%
   load, vs about 1.3 s with turn-away.
4. Same ranking as the simulator (tiers never better than EDF + triage by more than noise; turn-away best), now on real hardware.

## Limits

- 2 runs per setting; at 100% load runs differ by up to 10 points (1 vs 2), so only the 120% ranking is clear-cut.
- One extra machine; capacity reused from the first machine (the control run shows it behaves the same).
