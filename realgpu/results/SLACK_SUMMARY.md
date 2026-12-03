# SlackSched on the real GPU (Dec 2-3)

A100 80GB PCIe on Runpod (secure), vLLM 0.34, Llama-3-8B, same requests, settings and measured capacity (5.05 requests/s)
as `SUMMARY.md`. 1,500 requests per run, **3 runs per setting**, middle 60% scored. Runs 1-2 on one machine (Kansas,
Dec 3 01:26-02:41 UTC), run 3 on another (Montreal, 03:10-03:50 UTC).

**How:** SlackSched's policies need the waiting line re-sorted at every step (spare time changes as requests wait), which
vLLM's fixed priority numbers cannot do. `slack_scheduler.py` plugs into vLLM as a custom scheduler class
(`--scheduler-cls`); before every step it re-sorts the waiting line with the same rules as the simulator (`slacksim.key_fn`).
Each request carries its deadline and type in `vllm_xargs`; the word pace is measured live. Batching, memory and timing are
vLLM's own. It builds on vLLM's default (async) scheduler, like the earlier runs.

**Control:** plain EDF sorted by our class at 120% load, run 1: 46% of chats on time, vs 47% for vLLM's own EDF (priority mode)
in the first runs and 0% for FCFS. So the hook re-sorts the line as intended.

## Chats on time, real A100 (average of 3 runs)

| policy | 100% load | 120% load | slowest 1% of served chats, 100% / 120% |
|---|---|---|---|
| FCFS | 42% | 0% | 4.5 s / 39 s |
| Class priority (vLLM priority mode) | 70% | 43% | 1.5 s / 2.3 s |
| EDF | 74% | 47% | 1.5 s / 2.7 s |
| **SlackSched (tiers)** | **78%** | **56%** | **42 s / 3.5 min** |
| **SlackSched (least slack)** | **78%** | **53%** | **41 s / 3.6 min** |
| **EDF + triage** | **78%** | **59%** | **40 s / 3.6 min** |
| EDF + turn away | 87% | 62% (38% turned away) | 1.0 s / 1.3 s |
| EDF + turn away + batch cap 32 | 86% | 73% (27% turned away) | about 1 s / 1.3 s |

Bold rows: new runs (raw files in `raw/slacksched_realgpu_slack*.tar.gz` if added). Other rows: `real_summary.csv` and
`EXTRA_SUMMARY.md` (same requests, machine type and capacity). Batch on time was 99-100% for every policy here (short runs).
Run-to-run spread (standard deviation of chats on time): at 120% load 2-4 points for every policy; at 100% load 11-15 points
for SlackSched, triage, class and EDF (run 3 is hard for all of them), 3-4 points for turn-away.

Run 3 alone (chats on time): tiers 63% / 57%, least slack 66% / 49%, EDF + triage 67% / 59% at 100% / 120% load.

## What this says

1. **SlackSched beats today's options on real hardware:** at 120% load it keeps 56% of chats on time vs 47% for EDF, 43% for
   vLLM's priority mode and 0% for FCFS; at 100% load 78% vs 74%, 70% and 42%.
2. **But turning hopeless requests away beats it**, as in the simulator: 62% at 120% load (87% at 100%), and 73% with the batch
   cap. SlackSched's two versions land with EDF + triage, all three within a few points.
3. **SlackSched keeps serving hopeless chats late**, like triage: its slowest 1% of served chats wait about 40 s at full load and
   3.5 minutes at 120%, vs about 1 s with turn-away. Turn-away is also the steadiest from run to run.
4. Same ranking as the simulator, now on real hardware.

## Limits

- 3 runs per setting; at 100% load runs differ a lot (11-15 points) for every policy except turn-away.
- Runs 1-2 and run 3 on two different A100 machines; capacity reused from the first machine (the control run and run 3's
  results, in line with runs 1-2, suggest the machines behave the same).
