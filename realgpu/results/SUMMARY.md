# Real-GPU check (item 8): results

**Setup:** Runpod, one A100 80GB PCIe (secure, $2.09/hr), vLLM 0.34.0, Llama-3-8B (public copy NousResearch/Meta-Llama-3-8B),
settings matching the simulator's newer design (512-token steps, 128 requests at once, priority mode, no prefix caching).
Same requests as the simulator (exported), 1,500 per run, 3 runs per point, middle 60% scored, random arrivals.
Measured capacity: **5.05 requests/s** (5.02, 5.07), vs **7.11** in the simulator for the same GPU and model (about 29% lower).
Idle prompt-reading time 0.03 s (32 tokens) to 0.37 s (4,000 tokens); one word every 11 ms when alone.
Total GPU spend for the whole check (dry run + A100): about $12.40.

Later real-GPU runs: `EXTRA_SUMMARY.md` (batch cap, long runs) and `SLACK_SUMMARY.md` (SlackSched itself, sorted inside vLLM).

Files: `real_summary.csv` (one line per run), `real_vs_sim.csv` (averages next to the simulator).
Raw per-request files (25 MB) stay on the stopped Runpod machine.

## Chats on time (first word), real vs simulator

| policy | 70% real | 70% sim | 85% real | 85% sim | 100% real | 100% sim | 120% real | 120% sim |
|---|---|---|---|---|---|---|---|---|
| FCFS | 0.94 | 0.91 | 0.86 | 0.71 | 0.42 | 0.14 | 0.00 | 0.00 |
| class priority | 0.97 | 0.97 | 0.93 | 0.92 | 0.70 | 0.79 | 0.43 | 0.71 |
| EDF | 0.98 | 0.99 | 0.94 | n/a | 0.74 | 0.89 | 0.47 | 0.33 |
| EDF + turn away | 0.96 | 0.99 | 0.93 | 0.97 | 0.87 | 0.92 | 0.62 | 0.89 |

Chats turned away by EDF + turn away: real 4% / 7% / 13% / 38%; simulator 0.2% / 0.8% / 3% / 4%.
Highest tested load with 9 in 10 chats on time (real): FCFS 70%; class, EDF and EDF + turn away 85%.
Run-to-run spread of chat on time at 100% load (std over 3 runs): FCFS 0.29, class 0.15, EDF 0.15, EDF + turn away 0.04.

## What this says

1. **The order of the policies is the same as in the simulator at and above capacity:** EDF + turn away > EDF ~ class > FCFS.
   FCFS collapses at full load on real hardware too (42% at 100%, 0% at 120%).
2. **Below capacity, real and simulated numbers match closely** for class priority (97/97% at 70%, 93/92% at 85%). FCFS does a
   bit better on the real GPU than in the simulator at 85% (86% vs 71%).
3. **The real GPU is about 29% slower than the simulator predicts** (5.05 vs 7.11 requests/s). Loads are set from each one's own
   capacity, so the comparison is fair, but absolute speed from the simulator is too optimistic.
4. **Turning away costs much more on the real GPU:** 13% of chats at full load and 38% at 120%, vs 3-4% in the simulator. So at
   120% EDF + turn away gets 62% of chats on time vs 89% in the simulator. It is still the best policy at 100-120%, and it is the
   only one whose results stay steady between runs (spread 0.04 vs 0.15-0.29). Likely reasons (not yet tested): our sender can
   only cancel a request that has shown no word yet, so it also cancels requests whose prompt is half read; and it estimates time
   left from idle-GPU prompt times, which are optimistic under load.
5. **Word speed breaks down at full load for every order** (median 36-72 ms per word at 100-120% vs the 50 ms target), as in the
   simulator. Turn-away helps word speed the most (75% of chats fully on time at 100% load vs 31-37% for the others), because it
   keeps the GPU less crowded.
6. **Batch:** nearly all batch jobs finished on time in every real run. With only 1,500 requests per run (4-7 minutes), the queue
   never grows long enough to threaten a 120 s deadline, so these runs say little about batch under overload.

## Limits

- 3 runs per point and 1,500 requests per run (budget); at 100% load results swing a lot between runs for FCFS, class and EDF.
- Turn-away is done by the load sender, not inside vLLM (see point 4).
- One GPU type and one model. Triage (move to the back) was not tested on real hardware (needs a vLLM patch).
