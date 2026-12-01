# Item 5: two GPUs, separate vs shared

Setup: 2 simulated A100s, newer design (Sarathi, chunk 512), live decode pace, 16,000 requests per run,
3 seeds, loads 70/85/100/120% of two GPUs' capacity (one GPU = 7.11 req/s, re-checked in cap2.jsonl).
Chat share of traffic: 20%, 50%, 80%.

- **shared**: both GPUs take both kinds; each new request goes to the GPU with the fewest waiting/running
  requests (Vidur's "lor" router). Policies: fcfs, class, edf_triage, edf_reject.
- **separate**: GPU 0 takes only chat, GPU 1 only batch. Policies: fcfs, edf_reject.

Numbers are the middle 60% of each run, averaged over 3 seeds. Full table: `w3_gpus_table.csv` (mean and spread).

## Chats on time (first word within deadline)

| chat share | setup | 70% | 85% | 100% | 120% |
|---|---|---|---|---|---|
| 20% | separate / edf_reject | 1.00 | 1.00 | 1.00 | 1.00 |
| 20% | shared / edf_reject | 0.98 | 0.97 | 0.93 | 0.92 |
| 50% | separate / edf_reject | 0.98 | 0.96 | 0.89 | 0.78 |
| 50% | shared / edf_reject | 0.98 | 0.97 | 0.93 | 0.90 |
| 80% | separate / edf_reject | 0.83 | 0.69 | 0.58 | 0.48 |
| 80% | shared / edf_reject | 0.98 | 0.96 | 0.91 | 0.83 |
| any | shared / fcfs | 0.95 | 0.86 | 0.22 | 0.00 |

## All requests on time (chat and batch together)

| chat share | separate / edf_reject | shared / edf_reject | (load 100%) |
|---|---|---|---|
| 20% | 0.75 | 0.99 | |
| 50% | 0.94 | 0.96 | |
| 80% | 0.66 | 0.93 | |

## Highest tested load with 9 in 10 chats on time

| setup | 20% chat | 50% chat | 80% chat |
|---|---|---|---|
| separate / fcfs | 120% | 70% | never |
| separate / edf_reject | 120% | 85% | never |
| shared / fcfs | 70% | 70% | 70% |
| shared / class | 100% | 85% | 85% |
| shared / edf_triage | 120% | 100% | 85% |
| shared / edf_reject | 120% | 100% | 100% |

## What this says

1. Sharing with a good ordering beats splitting. Shared + EDF (triage or turn-away) holds 9/10 chats on time
   up to full load at every mix tested; separate GPUs do so only when chat is a small share.
2. Splitting only helps chat when the chat GPU is lightly used (20% chat): chat is ~100% on time, but the
   batch GPU then carries 80% of the work and batch on time falls to 0.68 (edf_reject) or 0.00 (fcfs) at 100% load.
3. Splitting breaks when the mix does not match the split. At 80% chat the chat GPU is overloaded even at
   70% total load: fcfs gets 0% chats on time, edf_reject 83% at 70% load and 48% at 120%, with 8–30% of chats turned away.
4. Even at an even 50/50 mix, where the split is "fair", sharing is a bit better (chat 0.93 vs 0.89 at 100% load,
   seed spread about ±0.01): one GPU's quiet moments can absorb the other's bursts.
5. Plain FCFS on shared GPUs is the worst of the shared setups (chat 0.22 at 100% load), so the gain comes from
   ordering, not from sharing alone. FCFS results do not change with the mix, because chat and batch requests
   here are drawn from the same size distribution and differ only in deadline.
6. Turn-away again keeps the slowest served chat short under overload: p99 served chat first word 1.1–1.8 s with
   edf_reject vs 60–840 s with edf_triage at 100–120% load.

## Limits

- Chat and batch requests have the same sizes in this workload (class is a random label), so separate GPUs get no
  benefit from keeping long batch jobs away from chat. A workload where batch requests are much longer could favor splitting more.
- Separate always splits 1 GPU + 1 GPU; it is not resized to the mix (with only 2 GPUs there is no other split).
- 3 seeds per point; the final report runs will use 5.
