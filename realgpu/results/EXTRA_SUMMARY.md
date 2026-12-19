# Real-GPU extra runs (Dec 2): batch cap and long overload runs

Second A100 80GB PCIe on Runpod (secure, Romania), same vLLM 0.34, Llama-3-8B, same settings and the same
measured capacity (5.05 requests/s) as the first runs, so loads mean the same thing. 10 runs, 0 errors.

**Control:** EDF + turn away at 120% load, run 1, repeated on this machine: 58% of chats on time and 42% turned away,
vs 60% and 40% on the first machine. The two machines agree, so these runs compare directly with `SUMMARY.md`.

**Why a batch cap.** The first runs showed that at 120% load the 128 places vLLM runs at once are full (about 140
chats and 50 batch jobs in flight). vLLM's priority only orders the waiting line; it never takes a place back from a
running batch job. So chats with half a second to spare wait for a free place and are turned away, while batch jobs
with two minutes to spare keep their places. The cap: the load sender keeps at most 32 batch jobs running and holds
the rest, earliest deadline first (`--policy edf_reject_cap --batch_cap 32`). Held batch jobs can be turned away too.

## Batch cap vs plain turn-away (1,500 requests per run, 3 runs)

| load | policy | chats on time | chats turned away | batch on time | chats fully on time (with word speed) |
|---|---|---|---|---|---|
| 100% | EDF + turn away | 0.87 | 0.13 | 1.00 | 0.75 |
| 100% | + batch cap 32 | 0.86 | 0.14 | 1.00 | 0.72 |
| 120% | EDF + turn away | 0.62 | 0.38 | 1.00 | 0.02 |
| 120% | + batch cap 32 | 0.73 | 0.27 | 1.00 | 0.24 |

(100% cap runs: 0.85, 0.89, 0.83; 120% cap runs: 0.73, 0.77, 0.68.)
Batch jobs held by the cap at 120%: median wait 11-17 s, longest 27-37 s; slowest batch job finished in 55-74 s
(deadline 120 s). At 100% load the cap almost never kicks in (fewer than 32 batch jobs in flight), so no change.

## Long runs: 4,000 requests at 120% load (about 11 minutes of overload, 1 run each)

| policy | chats on time | chats turned away | batch on time | batch on time, first third / last third | chats on time, first / last third |
|---|---|---|---|---|---|
| class priority | 0.41 | 0 | 0.23 | 0.94 / 0.00 | 0.47 / 0.42 |
| EDF + turn away | 0.66 | 0.34 | 1.00 | 1.00 / 1.00 | 0.61 / 0.68 |
| EDF + turn away + cap 32 | 0.77 | 0.23 | 1.00 | 1.00 / 1.00 | 0.76 / 0.77 |

With the cap, held batch jobs waited 33 s at the median and 56 s at most; the slowest batch job finished in 94 s.

## What this says

1. **The cap fixes most of the real-GPU gap at 120% load:** 11 more points of chats on time and 11 fewer points turned away,
   and still every batch job on time. Word speed also improves (median 50 ms per word vs 65), because chats are not
   squeezed by as many long batch answers. At 100% load it changes nothing.
2. **Under a long overload, class priority (vLLM's own priority mode) breaks batch:** batch on time falls from 94% in the
   first third of the run to 0% in the last third, and chats still only reach 41%. This matches the simulator (class: 12%
   batch on time at 120%) and confirms it on real hardware.
3. **EDF + turn away keeps everything steady over a long overload** (first and last thirds alike), with or without the cap.
4. The cap is a simple rule a real service could apply at its front door; it uses the batch jobs' spare time instead of
   letting them hold places chats need. The right cap size depends on the GPU and the traffic; 32 was not tuned.

## Limits

- 3 runs per point (1 for the long runs); cap size 32 only.
- Turn-away and the cap live in the load sender, not inside vLLM.
- Raw per-request files: downloadable from the machine for 25 minutes after the runs (see chat); otherwise only these
  summaries are kept.
