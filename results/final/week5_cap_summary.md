# Batch cap in the simulator (Dec 2)

Newer design (Sarathi), live word pace, random arrivals, 8,000 requests per run, 3 runs per point, middle 60% scored.
`edf_reject_cap`: EDF + turn away, and at most `batch_cap` batch requests running at once (the scheduler's limit is
128); new batch requests beyond that wait, still in deadline order. Plain EDF + turn away at 70-120% is from
`w4_arrivals.jsonl` (random arrivals), at 150% from this grid. Results: `w5_cap.jsonl`, `w5_cap_table.csv`. 36 runs, 0 errors;
runs vary by at most 1.5 points.

| load | policy | chats on time | chats fully on time (first word + word speed) | batch on time | chats turned away |
|---|---|---|---|---|---|
| 100% | EDF + turn away | 0.92 | 0.31 | 1.00 | 0.03 |
| 100% | + cap 64 | 0.92 | 0.31 | 1.00 | 0.03 |
| 100% | + cap 32 | 0.94 | 0.79 | 1.00 | 0.02 |
| 100% | + cap 16 | 0.97 | 0.95 | 0.81 | 0.01 |
| 120% | EDF + turn away | 0.89 | 0.03 | 0.81 | 0.04 |
| 120% | + cap 64 | 0.89 | 0.03 | 0.81 | 0.04 |
| 120% | + cap 32 | 0.91 | 0.41 | 0.77 | 0.03 |
| 120% | + cap 16 | 0.94 | 0.82 | 0.67 | 0.02 |
| 150% | EDF + turn away | 0.87 | 0.03 | 0.43 | 0.05 |
| 150% | + cap 32 | 0.87 | 0.06 | 0.43 | 0.05 |
| 150% | + cap 16 | 0.88 | 0.36 | 0.41 | 0.04 |

Below capacity (70%, 85%) cap 32 changes nothing (0.99 / 0.97 chats on time, all batch on time).

## What this says

1. **The cap also helps in the simulator, but mostly in a different way.** The first word barely moves (+1-2 points at
   cap 32), because in the simulator turn-away already keeps first words on time. The big change is word speed: with
   fewer long batch answers running at once, each step is faster, so many more chats are fully on time (31% to 79% at
   full load with cap 32).
2. **It is a dial between chats and batch.** Cap 16 gives chats the most (95% fully on time at full load) but costs batch
   (100% to 81% on time). Cap 32 keeps batch almost unchanged up to full load. Cap 64 is never reached, so it does nothing.
3. **Far above capacity (150%) the cap can't help much**: there is simply too much work.
4. **On the real GPU the cap mainly helped the first word** (seats full; 62% to 73% chats on time at 120%), in the simulator
   mainly word speed. Both point the same way: limiting how many batch jobs run at once gives chats room, and batch jobs,
   with minutes to spare, can afford to wait.

## Limits

- Cap sizes 16, 32, 64 only; the best cap depends on the GPU, the model and the traffic mix.
- 3 runs per point; one design (newer vLLM) and random arrivals only.
