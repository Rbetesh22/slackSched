# Experiment pack: extra simulator grids and one hardware control

This pack adds the experiments the audit asked for (findings in the audit report: M1/F1, F2, N3, N5, N6, N7, N10, N11),
a comparison of the hopeless test with QoServe's "already late" test (`x_late`), and a fix for a pace-ordering bug in
the +Reject hook with a rerun of the paper's two-GPU grid (`x_gpus_fix`).
Every new simulator grid copies the paper's final setup (`scripts/run_grid.py`, grids `w1_main`, `w2_reject`, `w5_cap`):
chunked-prefill design (`sched=sarathi`; the prefill-first design `vllm` too where noted), live decode pace (`pace=live`),
true Poisson arrivals (`arrivals=poisson`), 8,000 requests, seeds 1–3, chat target max(0.5 s, 5 × idle prefill),
batch deadline 120 s, load = share of measured capacity (7.11 req/s chunked prefill, 6.39 prefill-first),
`qps = round(load × capacity, 3)`. Each grid changes only the variable it tests. All old grids and old code paths
behave exactly as before; every new option defaults to off. One exception, the pace-order fix (see Code changes):
it can change live-pace +Reject runs (EDF-Reject, Class+Reject, EDF-Reject+Cap), most of all on two GPUs.

## Quick start

```bash
./setup.sh                       # once: clones Vidur abae7f6, installs deps (skip if ./vidur already exists)
WORKERS=4 ./run_extra.sh         # every grid below, then the tables; resumable (stop / restart freely)
python3 sweep.py --count         # run count per grid (x_longbatch shows "?" until x_longbatch_cap is done)
```

`WORKERS` should be at most the number of CPU cores. Subset: `GRIDS="x_noise x_cap" ./run_extra.sh`.
Each grid writes `results/final/<grid>.jsonl` (one line per run; failed runs are recorded with an `error` key and retried on
the next start; a half-written last line after a crash is ignored and redone). Logs go to `logs/<grid>.log`.
At the end `analyze_extra.py` writes `results/final/extra_summary.md` (also printed); rerun it alone any time:
`python3 analyze_extra.py results/final results/final/extra_summary.md`.

## What to send back

```bash
tar czf x_results.tgz results/final/x_*.jsonl results/final/extra_summary.md logs/
```
Plus, if the hardware control is run: `realgpu/results/long_edf/` (the two per-request jsonl files and `summary.csv`)
and `realgpu/long_edf.log`.

## Grids

Run times are estimated from the `wall` field of the paper's own runs (`results/final/*.jsonl`, the same machine
type): 13.7 s mean for `w1_main` (14.6 s for its chunked-prefill EDF rows, used for `x_late`), 28 s for `w5_cap`,
38.4 s for `w3_gpus` (so `x_gpus_fix` ≈ 2.3 CPU-h), about 2× longer for 16,000 requests on one GPU. "CPU-h" is one process;
divide by `WORKERS`. Plus a one-time 20–25 min warm-up if this Vidur checkout has never run (`run_extra.sh` does it).

| Grid | Runs | Est. CPU-h | Tests | Closes |
|---|---|---|---|---|
| `x_rewindow` | 420 | 1.7 | the paper's `w1_main` (336), `w2_reject` (48), `w5_cap` (36) rerun with identical run keys, so every row also has the new middle-60% and first/last-third metrics | M1/F1 (window), N6 (within 2×, p99 counting rejected) |
| `x_baselines` | 144 | 0.6 | Class-Triage, Shortest-Prompt-First, Class+Reject × both designs × 8 loads (60–150%) × 3 seeds | N10 |
| `x_noise` | 180 | 0.9 | log-normal noise σ ∈ {0, 0.5, 1, 2} on the length estimate (`mode=point`), plus `mode=rank` (median length), × EDF-Triage, EDF-Reject, Tiers, LLF × 100/120/150% × 3 seeds | N7 |
| `x_short` | 168 | 0.3 | n = 1,500 and 4,000 × two draws (`hw`, `pre8000`) × FCFS, Class, EDF, EDF-Triage, EDF-Reject, Tiers, LLF × 100/120% × 3 seeds | N3 (sim arm), F2 |
| `x_cap` | 90 | 0.7 | cap 16/32/64 × EDF-Triage+Cap, Tiers+Cap, EDF-Reject+Cap × 100/120/150% × 3 seeds (81); n = 16,000 at 120% for EDF-Reject+Cap 32, EDF-Reject and EDF-Triage (9) | N5, N10 |
| `x_longbatch_cap` | 3 | 0.05 | capacity of the long-batch workload (FCFS flood, qps 14, n 5,000: the method of the `cap` grid) | needed by `x_longbatch` |
| `x_longbatch` | 48 | 0.5–0.8 | batch outputs from the trace's top decile × batch deadline 60/120 s × EDF-Triage, LLF, Tiers, EDF-Reject × 100/120% of the long-batch capacity × 3 seeds | N11 |
| `x_late` | 96 | 0.4 | EDF-Late, EDF-Late-Reject (hopeless = d_r − t < 0) vs EDF-Triage, EDF-Reject (hopeless = s_r < 0) × 8 loads (60–150%) × 3 seeds, chunked prefill | hopeless test vs QoServe |
| `x_gpus_fix` | 216 | 2.3 | the paper's `w3_gpus` (two GPUs, shared: FCFS, Class, EDF-Triage, EDF-Reject; separate: FCFS, EDF-Reject × 70/85/100/120% × chat share 0.2/0.5/0.8 × 3 seeds, n = 16,000) rerun with the pace-order fix | pace-order bug |
| `x_margin` | 165 | 2.2 (measured, 12 workers) | EDF-Margin (hopeless = d_r − t < m, m ∈ {2, 7, 15, 30, 60} s for batch; chats: own prefill or 0.1 s) × 90/100/120/150% (120), + its +Reject form × 100/120/150% (45), 3 seeds | is slack's work estimate needed, or does any fixed look-ahead do? |
| `x_tiers_thr` | 99 | 1.4 (measured, 12 workers) | Tiers threshold ∈ {0, 5, 10, 20, 30, 60, 120} s (63); EDF-Triage+Cap, EDF-Reject+Cap with cap 24/48 (36); × 100/120/150% × 3 seeds | untuned 30 s threshold and cap of 32 |
| `x_calib_cap` | 3 | 0.02 | capacity with Vidur's step times calibrated to the A100 step logs (FCFS flood, qps 14, n 5,000) | needed by `x_calib` |
| `x_calib` | 88 | 0.2 (measured, 12 workers: 6 min) | `x_short`'s hw draw (n = 1,500) × 7 policies × 100/120% of the calibrated capacity × 3 seeds, with and without a one-step first-token delay (84); n = 4,000 at 120% for EDF, EDF-Triage, seed 1, both (4) | is the sim–hardware chat gap step-time error? |
| `x_seeds` | 100 | 0.46 (measured) | seeds 1–10 of EDF-Triage, Tiers, LLF (`w1_main` keys) and EDF-Late, EDF-Triage (`x_late` keys) × 100/120%, chunked prefill | 3-seed paired CIs that crossed zero |
| **total** | **1,820** (the first nine grids 1,365; `x_margin`, `x_tiers_thr` 264; `x_calib_cap`, `x_calib` 91; `x_seeds` 100) | **≈ 12** (first nine ≈ 7.7) | about 6 h with 2 workers, 3 h with 4 | |

### `x_rewindow` — restate the paper on the middle-60% window
`sweep.py` builds this grid by calling `scripts/run_grid.py`'s own `grid("w1_main")`, `grid("w2_reject")`, `grid("w5_cap")`,
so the run keys are byte-identical to the shipped jsonl (checked: 336/48/36 keys match). Analysis sections:
0 (reproduction check: old metrics of the rerun vs the shipped rows, by key), 1 (Tab. knee with whole-run and
middle-60% fully-on-time columns), 3 (Tab. reject and the "13 minutes": EDF-Triage at 120%, p99 whole run vs middle 60%,
plus p99 counting rejected chats as inf and the within-2× share), 4 (Tab. capsim with the fully-on-time column on both
windows; "none" = `w2_reject` EDF-Reject, the same configuration as the `w4_arrivals` Poisson rows the paper used).
If section 0 shows differences (e.g. Vidur timing models retrained on another machine), restate from the new rows only.

### `x_baselines` — missing simple baselines
`class_triage` (chat first, hopeless last), `sjf_prefill` (shortest prompt first; TTFT depends on the prompt),
`class_reject` (chat first + reject hopeless; already in `w2_reject` at 90–150%, rerun at all 8 loads). All three
strategies already existed in `slacksim.py`; the first two were run only in the midterm setup (`extra` grid). Both designs, so the
three rows can be added to Tab. knee (PF and CP columns) and to Fig. main (CP).

### `x_noise` — oracle lengths
Noise multiplies each request's predicted output length by exp(σ z), z ~ N(0,1) (same `z` stream as the paper's
Tab. sigma). Chat keys use prefill only, so noise reaches chats only through batch time-left: the hopeless test, EDF-Reject's
batch rejection, LLF's chat-vs-batch order and Tiers' starving/shortest-batch tiers. σ = 0 with `mode=point` equals the
paper's oracle setting (rerun under the new variant label, so it also checks determinism). `mode=rank` (every batch
estimate = 129 tokens, the trace median) removes length information from time-left; note Tiers' shortest-batch tier
still sorts by the true length in that mode.

### `x_short` — run length, simulator side of N3
* `hw` draw: n = 1,500 uses `draw_n=2500`, n = 4,000 the plain n = 4,000 draw. These reproduce the shipped real-GPU
  workload files `realgpu/workloads/poisson_s{1,2,3}.npz` (first 1,500 of 2,500) and `poisson_s{1,2,3}_n4000.npz`
  exactly (arrival times and chat/batch labels verified against the shipped files; sizes come from the same code path).
  So `sim 1,500 hw` vs `hardware 1,500` compares the same requests at the same relative load.
* `pre8000` draw: `draw_n=8000`, the first n requests of the n = 8,000 main-grid runs, so only run length differs from
  `w1_main`.
Section 7 also reports first/last-third on-time shares at 120% next to the hardware long runs (Tab. long).

### `x_cap` — cap with and without rejection, and over time
`edf_triage_cap` and `tiers_cap` are new strategy names: the base order plus the existing batch cap (the cap code in the
hook is unchanged; it already applied to every strategy whose name ends in `_cap`). The EDF-Reject+Cap rows duplicate
`w5_cap` configurations under a new variant label (27 runs; analysis prints a determinism check). The n = 16,000 runs
(about 37 min of simulated overload) report chats/batch on time, batch rejected and slowest served batch in the first and
last third of arrivals, for EDF-Reject+Cap 32, EDF-Reject and EDF-Triage (which keeps hopeless work), against the same
policies at n = 8,000 from `x_rewindow`.

### `x_longbatch_cap`, `x_longbatch` — long batch work
New workload option `batch_long_q=0.9`: each batch request's output length is resampled from the trace's top decile of
output lengths (clipped so prompt + output ≤ 4,096). Prompts, chat requests, labels and arrival times are unchanged (a
separate random stream, seeded 10,000 + seed). Batch work then is several times larger relative to its deadline, the
regime where slack and EDF order can differ. Because the workload is heavier, loads are shares of its own capacity,
measured first by `x_longbatch_cap` (n / makespan, mean of 3 seeds, as for 7.11 and 6.39); `x_longbatch` reads that
file when the grid is built (or `CAP_LB=<req/s>` overrides; the value is stored in each row as `cap_lb`).
On a synthetic trace the mean batch output rose from 211 to about 800 tokens; on the real trace expect a similar factor.

### `x_late` — slack-based vs "already late" hopeless test
EDF-Triage demotes (EDF-Reject turns away) a waiting request once its slack is negative, s_r = d_r − t − (time it still
needs) < 0: the deadline cannot be met even if it started now. QoServe-style systems instead act only once the deadline
has already passed, d_r − t < 0, ignoring remaining work. New strategies `edf_late` and `edf_late_reject` use that test
and are otherwise identical to `edf_triage` / `edf_reject`: order key (late, d_r), preempted (restarted) requests first,
both classes tested, rejection only of never-started requests (`num_restarts == 0`). For chats the time still needed is
only the prefill, so the two tests differ little for chats; for batch they differ by the whole decode estimate, so the late
test keeps doomed batch work longer. Expected effect: fewer rejections and less batch on time at overload, chats slightly
worse. Grid: the four orders × the 8 main loads (60, 70, 80, 90, 95, 100, 120, 150%) × seeds 1–3, chunked prefill, final
setup = 96 runs, ≈ 0.4 CPU-h. EDF-Triage and EDF-Reject are rerun in this grid (same keys as `w1_main` / `w2_reject` except
`variant`) so all four orders come from the same code (with the pace-order fix). Section 9: chats on time, batch on time,
chats / batch rejected, p99 first-token wait of served chats, per order and load (middle 60%), plus the 90% knee.

### `x_gpus_fix` — two-GPU grid with the pace-order fix
In `slacksim.py`'s hook the +Reject test (`_slack`, which reads the module-global `_PACE`) ran before this replica's pace
was measured and written to `_PACE`, so it used whatever the previous scheduling step had left there. On one GPU that is
the same GPU's pace one step old; on two GPUs (`route=shared|separate`) it is often the other GPU's pace (for `separate`,
the chat GPU's pace was applied to the batch GPU's rejections and vice versa). The fix moves the pace update above the
rejection block. Grid: exactly the configurations of `scripts/run_grid.py` `grid("w3_gpus")` (216 runs, n = 16,000,
≈ 2.3 CPU-h), relabelled `variant=x_gpus_fix` so they never mix with the shipped rows. Section 10 compares with the
shipped `results/final/w3_gpus.jsonl` by configuration: FCFS, Class and EDF-Triage do not use the pace in a rejection test,
so they should match exactly (their match rate is a determinism check); EDF-Reject old vs new side by side (chats on time,
batch on time, batch rejected, p99 served chats). If EDF-Reject moves by more than the FCFS/Class noise, the paper's
two-GPU EDF-Reject numbers (Tab./Fig. on two GPUs) should be restated from `x_gpus_fix`.

### `x_margin` — fixed look-ahead instead of slack's work estimate
`x_late` compares s_r < 0 only with no look-ahead (d_r − t < 0), so it shows that some look-ahead helps, not that the
per-request estimate W_r does. `edf_margin` demotes (`edf_margin_reject` turns away) a waiting request once
d_r − t < m with one constant m (`margin_s`) for every batch request; chats use their own idle prefill time, which is
slack's chat test exactly, so only the batch test changes (or, with `chat_margin_s=0.1`, a constant ≈ the median idle
prefill, 0.098 s). Margins: 2 s (≈ median batch W at idle pace), 7 s (≈ median measured batch service time, first step
to last token, under EDF-Triage at 100–150% load: 6.1–6.7 s), 15 and 30 s (around its 90th percentile, 21–23 s), 60 s.
m = 0 with chat margin 0 reproduces `edf_late` / `edf_late_reject` bit for bit (checked at 120%, seed 1). References:
EDF-Triage, EDF-Late, EDF-Reject, EDF-Late-Reject from `x_late` (same code; reruns bit-identical). Section 11.

### `x_tiers_thr` — Tiers' starving threshold and two more cap sizes
`tiers_starve_s` (default 30 s, the paper's value) sets the slack below which a safe batch request moves from tier 3
(shortest output first) to tier 2 (by slack). 0 s empties tier 2; 120 s (the batch deadline) empties tier 3. The 30 s
rows rerun `x_noise`'s σ = 0 Tiers runs (extra key only). Also cap 24 and 48 for EDF-Triage+Cap and EDF-Reject+Cap, between
`x_cap`'s 16/32/64. Section 12, paired by seed against EDF-Triage from `x_late`.

### `x_calib_cap`, `x_calib` — does step-time error explain the chat gap?
Option `step_calib="a100_r9"` (`slacksim.STEP_CALIB`) wraps each stage scheduler's execution-time predictor after the
event queue is built, so every simulated step takes the time fitted on the r9 hardware step logs
(`r9_analysis/steps_for_vidur.csv` vs `vidur_pred.csv`, 37,513 back-to-back steps from 5 runs at 120%; 239 steps over
3× Vidur's time, 1.6% of engine time, dropped as stalls). With v = Vidur's step time and nd = decodes in the step (ms):
steps with prompt tokens `6.43 + 0.761 v + 0.348 nd`, decode-only steps `−1.99 + 1.254 v` (floored at 0.5 v).
R² 0.951 (raw Vidur 0.10); median abs. error 1.9% (mixed), 4.9% (decode-only); every pf × nd bin with ≥ 100 steps
within ±7%; summed over each run 0.98–1.01× the real time. Idle prefill estimates (`prefill_s`: chat targets, slack)
are computed before the wrap, i.e. stay Vidur's, as in the hardware runs. Loads are shares of the calibrated capacity
(`x_calib_cap`, read when the grid is built; `CAP_CALIB=<req/s>` overrides; stored as `cap_calib`).
`ft_delay_steps=1` (scoring only, one GPU) moves each first token to the end of the next engine step: in the r9 logs
every step is scheduled before the previous step's output is processed (vLLM's async scheduling), and a newly
scheduled chat waits a median 62–70 ms (≈ one step) for the step in flight. New keys in every run:
`median_tpot_ms_mid` / `_all` (as `scripts/rescore.py`), `chat_wait_med_ms_mid`, `chat_sched_to_ft_med_ms_mid`.
Tables: `python3 scripts/analyze_calib.py . <rescore.csv> <long_runs.csv> <x_short rerun jsonl> [out.csv]`
(the rerun file is `sweep.py x_short` run again with this code: determinism check of every old key).
Shipped: `results/final/x_calib_cap.jsonl` (3 runs), `results/final/x_calib.jsonl` (88 runs, 0 failed) and the
determinism rerun `results/final/x_short_rerun.jsonl` (168 runs). Output of `analyze_calib.py` on them, with
`paper/scripts/rescore.csv` and `realgpu/results/r9/long_runs.csv` (`paper/scripts/verify_calib.py` re-derives the same
numbers and the fit):
* Determinism: 168/168 `x_short` runs identical on every old key with the option off.
* Capacity: 5.124 / 5.054 / 5.066 → **5.082 req/s** (raw Vidur 7.11, A100 5.05); median TPOT in the flood 73–74 ms.
* Chats on time, middle 60% of the hardware's 1,500 requests, paired by seed with `rescore.csv`, mean of the six
  non-FCFS policies, simulated minus real: at 120% **+30.4 (Vidur) → +14.3 (fitted steps) → +5.2 (+1 step)** points,
  +1-step gap 1.9–8.6 by policy; at 100% +10.2 → +7.1 → +2.1. Median TPOT at 120% within 1.5 ms of the A100's except
  EDF-Reject (72.4 vs 64.2 ms). EDF-Reject at 120%: on time 63.5% (+1 step) vs 61.6%, but rejected chats 11.4% vs 38.2%.
* n = 4,000 at 120%, seed 1 (middle / first / last third): EDF A100 34/50/0, fitted 45/67/0, +1 step 38/58/0;
  EDF-Triage A100 55/62/54, fitted 72/75/74, +1 step 63/67/65.
* Out of sample, 150%, seed 1: `realgpu/r10/predict150.py` wrote `results/final/pred150_20261217T055016Z.json`
  (`written_utc` 2026-12-17T05:55:23Z, before the r10 pod was created at 06:08Z; its four 120% rows reproduce the shipped
  `x_calib` rows exactly). Against the r10 A100 runs (`realgpu/results/r10/pred150_vs_hw.csv`), chats on time
  fitted / +1 step / A100: EDF-Triage 71.1 / 59.3 / 51.3, EDF-Reject 71.1 / 59.3 / 61.5; EDF-Triage batch on time
  92.4 vs 92.2 and median TPOT 70.6 vs 71.4 ms; EDF-Reject rejected chats 13.0% vs 38.3%.

### `x_seeds` — ten seeds for the paired simulator comparisons
The paper's Table 8 pairs runs by seed; with three seeds a paired-t interval (±4.30 sd/√3) crosses zero even when every
seed has the same sign. `x_seeds` reruns the simulated pairs with seeds 1–10 on one machine, with the run keys of
`w1_main` (EDF-Triage, Tiers, LLF) and `x_late` (EDF-Late, EDF-Triage), so seeds 1–3 must match the stored runs.
`paper/scripts/paired10.py results/final/x_seeds.jsonl results/final` prints the rows and the checks. Shipped:
`results/final/x_seeds.jsonl` (100 runs, 0 failed, 1,656 s of run time).
* Determinism: the 18 shared keys with `x_rewindow` and 12 with `x_late` are identical on every numeric metric (the
  `w1_main` copies differ, as every first-machine run does). EDF-Triage with `w1_main` and `x_late` keys is identical.
* Chats on time at 120%, 10 seeds (mean, 95% CI): EDF-Triage − Tiers +2.0 (1.4, 2.6), EDF-Triage − LLF +10.7 (9.3, 12.1),
  Tiers − LLF +8.7 (7.3, 10.1), EDF-Triage − EDF-Late +17.4 (15.5, 19.3); at 100% Tiers − LLF −0.1 (−0.8, 0.6) is the
  one interval that still contains zero.

## Hardware control (documented, not run): EDF vs EDF-Triage, 4,000 requests at 120%

Closes the hardware arm of N3: the long runs in Tab. long omitted EDF and EDF-Triage, the pair that isolates demotion.
One run each, seed 1, 4,000 requests at 120% of the measured capacity (5.05 req/s, `realgpu/results/capacity.json`),
about 11 minutes each, about 30 min of A100 time with server start (≈ $1 at $2.09/h). Both policies run inside our
scheduler class on one server (`slack_edf` = plain EDF re-sorted by `slack_scheduler.py`; its 1,500-request control
matched vLLM's own priority-mode EDF, 46% vs 47%), so the engine mode is the same for both.

```bash
# on the GPU machine, in realgpu/ (setup as in realgpu/README.md; results/capacity.json and calib.json as shipped)
tmux new -s vllm 'SCHEDULER_CLS=slack_scheduler.SlackScheduler SCHED_POLICY=fcfs bash serve.sh'
tmux new -s runs 'bash run_long_edf.sh 2>&1 | tee long_edf.log'
```
`run_long_edf.sh` runs, for `pol` in `slack_edf edf_triage`:
```bash
python3 loadgen.py --url http://127.0.0.1:8000 --model meta-llama/Meta-Llama-3-8B --policy $pol --load 1.2 \
  --cap 5.046663167105798 --seed 1 --n 4000 --workload_suffix _n4000 \
  --out results/long_edf/poisson_${pol}_L1.2_s1_n4000.jsonl --progress
```
then `SCORE_CSV=results/long_edf/summary.csv python3 score.py results/long_edf/*.jsonl`, which prints chats/batch on
time for the middle 60% and for the first and last third (as in Tab. long) and leaves `results/real_summary.csv` as shipped.
* Default workload `_n4000` = the same requests as the three existing long runs (Class, EDF-Reject, EDF-Reject+Cap) and as
  the `x_short` `sim 4,000 hw` rows, so all five long runs compare directly.
* Optional: `WL=_pre8000_n4000` uses the first 4,000 requests of the simulator's n = 8,000 draw. Make those files first,
  where Vidur and its trace exist: `cd realgpu && PREFIX_OF=8000 N=4000 SEEDS=1 python3 make_workloads.py`
  (writes `workloads/{poisson,trace_conv}_s1_pre8000_n4000.npz`; never overwrites existing files unless `FORCE=1`).
* Optional machine check before the two runs (as on Dec 2): `python3 loadgen.py ... --policy edf_reject --load 1.2
  --seed 1 --n 1500 --out results/long_edf/control_edf_reject_L1.2_s1.jsonl` (stock server, no `SCHEDULER_CLS`), to compare
  with 60% / 40% rejected on the first machine.

## Code changes (all opt-in except the pace-order fix; defaults otherwise reproduce the old behaviour)

* `slacksim.py`
  * **Pace-order fix (not opt-in)** in `_hook_scheduler`: this replica's live-pace update and `_PACE[0] = self._slack_pace[0]`
    now run before the +Reject block instead of after it, so the rejection test uses this GPU's pace measured this
    step. **The paper's two-GPU results (`results/final/w3_gpus.jsonl`) came from the unfixed code**, as did every
    shipped +Reject row (`w2_reject`, `w5_cap`, ...); on one GPU the old code used its own pace one step stale, on two
    GPUs often the other GPU's. Only runs with `pace=live` and a `*_reject*` strategy can change (fixed pace: both GPUs
    hold the same constant; strategies without rejection read `_PACE` only after it is set). The ordering itself was
    already correct. Consequence for the pack: every +Reject row in every `x_` grid runs the fixed code, so
    section 0's reproduction check against `w2_reject` / `w5_cap` may show small differences caused by the fix.
  * `edf_late`, `edf_late_reject` (`x_late`): `_late(r, t)` = d_r − t < 0; `hopeless_fn(strategy)` gives the test the
    +Reject block uses (`_late` for `edf_late*`, the old s_r < 0 for every other strategy), stored as `_slack_hopeless`
    by `run_one`.
  * `key_fn`: any `<base>_cap` strategy (e.g. `edf_triage_cap`, `tiers_cap`) uses `<base>`'s order; `edf_reject_cap` is
    unchanged. The cap itself is the existing hook code, already enabled for every `*_cap` strategy by `run_one`.
  * `gen_workload`: new optional keys `draw_n` (draw for `draw_n` requests, keep the first `n`) and `batch_long_q`
    (resample batch output lengths from the top `1 − q` of the trace). Absent → identical arrays to the old code.
  * `summarize`: new keys only (all old keys unchanged): `chat_ontime_tpot_mid`, `p99_chat_ttft_mid` (rejected = inf),
    `p99_chat_ttft_served_mid`, `p50_chat_ttft_mid`, `chat_within2x_mid`, and for `first3rd` / `last3rd` of the arrival
    span: `chat_ontime_*`, `chat_ontime_tpot_*`, `batch_ontime_*`, `chat_rejected_*`, `batch_rejected_*`,
    `max_batch_e2e_served_*`, `p90_batch_e2e_served_*`. Helper `_q` keeps inf instead of NaN when the quantile falls
    among rejected requests.
* `slacksim.py` (`x_margin`, `x_tiers_thr`, opt-in): `_margin(margin_s, chat_margin_s)` test and strategies `edf_margin`,
  `edf_margin_reject`; `key_fn` / `hopeless_fn` take the run's parameters (`p`), read only by `edf_margin*` and by `tiers`
  (`tiers_starve_s`, default `STARVE_S` = 30). Every old grid's run list is unchanged and six stored runs (`x_late` ×3,
  `x_rewindow` Tiers, `x_noise` Tiers, `x_cap` Tiers+Cap) rerun bit-identically on all metrics.
* `sweep.py`: grids `x_rewindow`, `x_baselines`, `x_noise`, `x_short`, `x_cap`, `x_longbatch_cap`, `x_longbatch`, `x_late`, `x_gpus_fix`
  (function `xgrid`, helper `_final`, `longbatch_capacity`); `--count`; exits on an unknown/empty grid name; skips a
  half-written jsonl line when resuming. Old grids are unchanged (checked: identical run lists).
* `slacksim.py` (`x_calib`, opt-in): `step_calib` (`STEP_CALIB`, `_CalibPredictor`, `_CalibTime`), `ft_delay_steps`,
  and four new summary keys (`_timing`). `x_short` rerun with this code: 168/168 runs identical on every old key.
* `sweep.py` (`x_calib`): grids `x_calib_cap`, `x_calib`; `measured_capacity()` (shared with `longbatch_capacity`);
  `SHORT_STRATS`. `x_short`'s run list is unchanged (keys checked).
* `analyze_extra.py` (new): the tables, paper-shaped, mean ± SD over seeds, middle 60% unless marked (section 9 `x_late`,
  section 10 `x_gpus_fix` vs shipped `w3_gpus`).
* `run_extra.sh` (new): warm-up, every grid, failure report, tables.
* `realgpu/make_workloads.py`: `PREFIX_OF=8000` exports prefixes of the n = 8,000 simulator draw (`_pre8000_n<N>` suffix);
  `SEEDS`, `OUT`; refuses to overwrite existing files unless `FORCE=1`. Default invocation unchanged (shipped files untouched).
* `realgpu/score.py`: extra first/last-third columns; `SCORE_CSV` env to write the csv elsewhere (default unchanged).
* `realgpu/run_long_edf.sh` (new): the hardware control above.

## Offline tests done (no Vidur, no internet in the build sandbox)

* `python3 -I -m py_compile` on every changed Python file; `bash -n` on both shell scripts.
* End-to-end with a stand-in Vidur (a tiny step simulator exposing the attributes `slacksim.py` uses) on a synthetic trace:
  pristine vs new `slacksim.py` give identical values for every old key in 26 configurations (11 strategies, both designs,
  fixed/live pace, noise, trace arrivals, cap, reject); the new strategies and options run and produce all new keys.
* `gen_workload`: defaults identical to the pristine code for 5 arrival types; prefix property of `draw_n`; arrival times
  scale exactly with qps; `batch_long_q` leaves times, prompts, labels and chats unchanged and respects 4,096 tokens.
* `key_fn`: old strategies identical to pristine; `X_cap` order equals `X`.
* Shipped real-GPU workloads (seeds 1–3, 1,500 and 4,000) regenerate exactly (arrival times, labels) from the `hw` draws.
  `make_workloads.py PREFIX_OF=8000` equals the first N of the n = 8,000 draw.
* `sweep.py`: run counts; `x_rewindow` keys equal the shipped keys; new grids differ from the final setup only in the
  tested keys; no duplicate keys.
* `analyze_extra.py` on synthetic jsonl for every grid with the real key set (old rows from the shipped files), with a
  failed run and a half-written line, and on empty / partial result folders. With the shipped rows as input, the old-metric
  columns of sections 1–4 come out as in the paper (Tab. knee whole-run columns, EDF-Triage 92/89/87%, 795 s ≈ 13 min,
  Tab. capsim), confirming the selections pick the paper's runs.
* Pace-order fix, stand-in Vidur, pre-fix code (pack code with only the fix reverted) vs fixed code: all keys identical for
  every strategy without rejection and for every fixed-pace +Reject run (one GPU: 7 strategies + 9 fixed-pace +Reject
  runs; two GPUs: FCFS/Class/EDF-Triage shared, FCFS separate, chat share 0.5 and 0.2). Live-pace +Reject runs (EDF-Reject,
  Class+Reject, EDF-Reject+Cap at 3 loads, both designs, plus a small-memory run; EDF-Reject on two GPUs shared and
  separate) were also identical on all keys in the stand-in: its pace changes little from step to step and between its two
  GPUs, so no request's slack changed sign. A deterministic unit test of the hook shows the mechanism: replica B steps with
  pace 0.1 s/token, then replica A (pace 0.01) sees a batch request with 50 s left and 1,000 tokens to go; the pristine code
  rejects it (B's pace: needs 100 s), the fixed code keeps it (A's pace: 10 s), as does `edf_late_reject`. So on real Vidur
  single-GPU outputs can change only through one-step staleness (expected tiny); two-GPU EDF-Reject can change more; that is
  what `x_gpus_fix` measures.
* `edf_late*`: order key = (d_r − t < 0, d_r), same deadline tie-break as `edf_triage`; late set ⊂ negative-slack set;
  `hopeless_fn` is the old slack test for all other strategies; `edf_late` never rejects, `edf_late_reject` does at
  overload; end-to-end runs of all four `x_late` orders in the stand-in.
* `sweep.py`: `x_late` = 96 unique runs, final setup, EDF-Triage / EDF-Reject keys equal `w1_main` / `w2_reject` except
  `variant`; `x_gpus_fix` = 216 runs equal to the shipped `w3_gpus` keys with `variant` relabelled; 17 older grids unchanged.
* `analyze_extra.py` sections 9 and 10 on synthetic `x_late` / `x_gpus_fix` jsonl (with a failed run and a half-written line,
  and the shipped `w3_gpus.jsonl` as the old side).
* `realgpu/score.py` on the shipped raw long runs reproduces Tab. long's thirds (Class 47/42%, batch 94/0%; EDF-Reject
  61/68%; with cap 76/77%).

## Risks that could not be tested here

* Real Vidur: the stand-in only checks plumbing. `edf_triage_cap` / `tiers_cap` with Sarathi, `batch_long_q` with real
  long decodes (memory pressure, preemption) and n = 16,000 runs are untested against real Vidur; long-batch runtimes
  are a guess.
* Determinism: the audit found 81.4% vs 81.7% batch on time for two identical EDF-Reject configs (`w4_arrivals` vs
  `w2_reject`), so reruns may not be bit-identical; section 0 and the `x_cap` determinism line show by how much.
* Long-batch capacity: the FCFS flood at qps 14 must still overload the heavier workload (expected: its capacity is about
  half of 7.11). If `x_longbatch_cap` is changed or rerun, `x_longbatch`'s qps and keys change and it reruns.
* Hardware: `run_long_edf.sh` and the `PREFIX_OF` workloads were not run (no GPU, no aiohttp here); loadgen flags were
  checked against `loadgen.py`'s argument parser.
