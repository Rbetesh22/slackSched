# SlackSched

Code and results for **"SlackSched: Who Should Miss When Chat and Batch LLM Requests Overload a GPU?"**, our COMS E6998 (Fall 2026) project. Sai Dinesh Chintaginjala and Ralph Betesh, Columbia University.

One LLM server is shared by chat requests (the first token should come within about half a second) and batch requests (the whole answer within 120 s). When the GPU is overloaded somebody has to miss. We compare seven orders for the waiting queue (FCFS, chat-first class priority, SJF, EDF, EDF with hopeless requests moved to the back, and two slack-based SlackSched orders) plus two controls: rejecting requests that can no longer make their deadline, and capping outstanding batch requests. We run them in the Vidur simulator (Llama-3-8B on a simulated A100) and on real A100s with vLLM 0.34 (seven rented machines). Short version: what matters most is not serving hopeless requests first; sorting by slack adds nothing over deadline order in our workload; and the real GPU misses many more chat targets above capacity than the simulator says. Its full engine steps are about 1.4× slower than Vidur's; fitting the simulator's step times to the A100's step logs and adding vLLM's one-step scheduling delay shrinks the chat gap from 30 to 5 points. A client-side batch cap helps chats mostly by holding batch work back.

## What's where

| Path | What |
|---|---|
| `slacksim.py` | Simulator hooks on Vidur. Re-sorts the waiting queue before every step (`key_fn`), does rejection, the batch cap and the preemption-victim rule, and scores a run (`summarize`). |
| `scripts/run_grid.py` | The main grids behind the paper (`cap`, `cap2`, `w1_*` to `w5_*`). |
| `sweep.py` | The parallel runner `run_grid.py` uses (`sweep.work`), the second-machine `x_*` grids (see below), and the older midterm-era grids. |
| `scripts/analyze_calib.py` | The calibrated-simulator tables (`x_calib` against `x_short` and the hardware). |
| `run_extra.sh`, `EXPERIMENTS.md` | Runs every `x_*` grid and then `analyze_extra.py`; `EXPERIMENTS.md` defines each `x_*` grid and the code changes they needed. |
| `results/final/` | One JSON line per simulator run for every paper grid (main and `x_*`), plus markdown summaries; also `x_short_rerun.jsonl` (the determinism rerun `analyze_calib.py` reads) and `pred150_20261217T055016Z.json` (the calibrated simulator's 150% predictions, written before the sixth machine's runs). |
| `analyze_final.py`, `analyze_week2.py` | Turn `results/final/` into `week1_summary.md` and `week2_summary.md`. |
| `analyze_extra.py` | Turns the `x_*` files into `results/final/extra_summary.md` (sections 0–12). |
| `realgpu/` | Real-GPU side: vLLM launch script, load generator, our vLLM scheduler class, scoring, workloads, results. |
| `realgpu/r9/` | The kit for the fifth machine (Dec 16): `run_r9.sh` (all of that session's runs), `CHECKLIST.md` (how it was run), `analyze_r9.py` (turns its tarball into `realgpu/results/r9/`), `vidur_hook.py` (Vidur's predicted time for each logged engine step), `tests/` (scheduler-class tests against a stand-in for vLLM). |
| `realgpu/r10/` | The kit for the sixth machine (Dec 17): `run_r10.sh` (all of that session's runs), `analyze_r10.py` (turns its tarball into `realgpu/results/r10/`), `predict150.py` (the timestamped 150% predictions). |
| `realgpu/r11/` | The kit for the seventh machine (Dec 17): `run_r11.sh` (its four long runs) and `analyze_r11.py` (turns its tarball into `realgpu/results/r11/`). |
| `realgpu/results/raw/` | Every request of every real-GPU run, as seven tarballs (md5 sums in `README.txt` there). |
| `realgpu/results/r9/` | Small outputs of `analyze_r9.py` for the fifth machine: per-run scores, step time by batch shape, real vs Vidur step time, scheduler overhead, the paired matched-load and EDF-Late comparisons, the long runs. |
| `realgpu/results/r10/` | Outputs of `analyze_r10.py` for the sixth machine: per-run scores (`r10_runs.csv`), the five-seed EDF-Triage vs EDF-Late and cap vs matched-load comparisons and the 150% check (`r10_summary.txt`), predictions vs hardware at 150% (`pred150_vs_hw.csv`). |
| `realgpu/results/r11/` | Outputs of `analyze_r11.py` for the seventh machine: the long runs of Class-Priority and EDF-Triage, seeds 2–3, next to their seed-1 runs (`r11_long_runs.csv`, `r11_summary.txt`). |
| `docs/review.md` | The audit of the midterm deck (see History). |
| `results/*.jsonl`, `analyze.py`, `extra_analysis.py`, `figs/` | Midterm-era runs and plots (see History). The final paper does not use them. |
| `slides/` | Charts from our Dec 2 slides. Not the paper's figures. |
| `paper/plot/`, `paper/scripts/` | The paper's figure scripts, the real-GPU re-scoring script with its output `rescore.csv`, the table scripts, the two scripts that check the fifth machine's numbers (`verify.py`, `verify_steps.py`), the two that re-score the sixth machine (`myscore.py`, `extra.py`), `verify_calib.py` (the calibrated simulator's numbers and step-time fit), and `paired10.py` (Table 8's simulated rows from `x_seeds`). |

The paper's figure scripts are in `paper/plot/` (`fig_*.py`) and the script that re-scores the real-GPU runs of the first four machines is `paper/scripts/rescore.py`. Tables 5, 8 and 18 use ad hoc scripts in `paper/scripts/` (`runlen_tab.py`, `paired.py`, `late_paired.py`, `verify.py`, `myscore.py`, `extra.py`, `verify_calib.py`, `longbatch_stats.py`, `paired10.py`). `late_paired.py` and `longbatch_stats.py` run from the repo root as they are (optional arguments: the results folder, and for `longbatch_stats.py` the folder holding `slacksim.py` first; it imports `slacksim` and so needs `./vidur` from `setup.sh`). `verify.py`, `verify_steps.py`, `myscore.py` and `extra.py` take their input folders as arguments (defaults under `/tmp/ss/`, see Reproducing; `myscore.py` reads the prediction file from `results/final/` by default). `verify_calib.py` runs from the repo root as it is, given the fifth machine's `analyze_r9.py` output folder (default `/tmp/ss/r9_analysis`). `paired.py` and `runlen_tab.py` still expect the paper's working folder as their first argument (they read `<dir>/pack/slackSched-main/results/final/`, `<dir>/work/rescore.csv`, and for `runlen_tab.py` also `<dir>/work/rescore_all.csv`). The table below says which is which.

## The final experiments

### Simulator

Vidur at commit `abae7f6` with its bundled A100 profiles for `meta-llama/Meta-Llama-3-8B`. Every paper run uses this setup unless the table below says otherwise:

- `sched=sarathi`: Vidur's chunked-prefill (Sarathi) scheduler, 512-token step budget, at most 128 running requests (`--sarathi_scheduler_config_chunk_size 512`, `--sarathi_scheduler_config_batch_size_cap 128`). This is the paper's "chunked-prefill design". Table 3 also uses `sched=vllm`, Vidur's vLLM prefill-first scheduler (the "prefill-first design").
- `pace=live`: the per-token pace in a batch request's work estimate is re-measured before every step: for running requests that were never preempted and have written at least 8 tokens, time since first token divided by tokens written, median. Only the "fixed" column of Table 15 uses `pace=fixed` (15 ms per token, what the midterm used).
- `arrivals=poisson`: plain exponential gaps. Figure 6 and Table 13 also use `trace_conv` and `trace_code` (real Splitwise inter-arrival gaps, rescaled to the target rate, same requests).
- `n=8000` requests per run (16,000 for two GPUs), seeds 1, 2, 3. Exceptions: Table 5 (`x_short`, 1,500 and 4,000 requests) and the 16,000-request one-GPU cap run (`x_cap`).
- Load is a share of measured capacity: `qps = round(load × capacity, 3)`, with capacity 7.11 req/s for chunked prefill and 6.39 req/s for prefill-first. Capacity is finished requests per second when FCFS is offered 14 req/s (`cap` grid, mean of 3 seeds; `cap2` re-checks it after retraining Vidur's timing models and gets the same numbers).
- Request sizes come from Vidur's bundled Splitwise conversation trace (`splitwise_conv.csv`), clipped to 4,096 tokens. Each request is chat or batch with probability 0.5.
- Chat target: first token within max(0.5 s, 5 × its idle prefill time). Batch: done within 120 s. The scheduler knows true output lengths (`sigma=0`), except in the σ and "none" columns of Table 15 (`x_noise`).
- Scoring: requests that arrived in the middle 60% of the run, except p99 latency of served chats and preemption counts, which are whole-run. Rejected requests count as missed. "Fully on time" (first token on time and TPOT ≤ 50 ms) is also middle 60% in the paper (`chat_ontime_tpot_mid`); that key exists only in the `x_*` rows, so every simulated fully-on-time number comes from them. The main grids only have the whole-run `chat_ontime_tpot`.

Policy names in the code:

| Paper | `strategy` | Rule (lower key served first) |
|---|---|---|
| FCFS | `fcfs` | arrival time |
| Class-Priority | `class` | chats first, then arrival time |
| SJF | `sjf` | output length (true length) |
| EDF | `edf` | deadline |
| EDF-Triage | `edf_triage` | hopeless (slack < 0) last, then deadline |
| SlackSched-LLF | `llf` | hopeless last, then least slack |
| SlackSched-Tiers | `tiers` | chats by slack; batch with < 30 s slack (`tiers_starve_s`) by slack; other batch shortest first; hopeless last |
| EDF-Reject | `edf_reject` | EDF-Triage order, and hopeless waiting requests are removed |
| Class-Priority+Reject | `class_reject` | Class-Priority order, hopeless waiting requests removed |
| EDF-Reject+Cap | `edf_reject_cap` + `batch_cap` | EDF-Reject, and at most `batch_cap` (default 32) batch requests running |
| Class-Triage | `class_triage` | hopeless last, then chats first, then arrival time (`x_baselines`, Table 3) |
| Shortest-Prompt-First | `sjf_prefill` | prompt length (`x_baselines`, Table 3) |
| EDF-Late | `edf_late` | past deadline (d − t < 0) last, then deadline (`x_late`, Table 11 and Table 8; on hardware `realgpu/slack_scheduler.py`) |
| EDF-Late-Reject | `edf_late_reject` | EDF-Late order, and past-deadline waiting requests removed (`x_late`, Table 11 caption) |
| EDF-Triage with d − t < m | `edf_margin`, `edf_margin_reject` + `margin_s` (+ `chat_margin_s`) | batch hopeless once d − t < m, chats keep slack < 0 (or d − t < 0.1 s) (`x_margin`, Table 11 left) |
| EDF-Triage+Cap, SlackSched-Tiers+Cap | `edf_triage_cap`, `tiers_cap` + `batch_cap` | base order plus the batch cap, no rejection (`x_cap`, Table 9) |

Other run keys used by the paper: `chat_slo_s`, `batch_ddl` (Tables 16 and 18), `num_blocks` and `victim` = `latest` | `batch_first` | `cheapest` (Figure 4, Table 17), `route` = `shared` | `separate` and `chat_frac` (Figure 5, Table 12), `sigma` and `mode` = `point` | `rank` (Table 15), `draw_n` (Table 5), `batch_long_q` and `cap_lb` (Table 18), `margin_s`, `chat_margin_s` and `tiers_starve_s` (Table 11), `step_calib`, `cap_calib` and `ft_delay_steps` (Table 5, Fit and +1 columns). The `x_*` rows also carry `variant` = the grid name. Preempted requests always go ahead of other waiting requests, sorted among themselves by the policy's key, as in Vidur's vLLM model.

Grids in `scripts/run_grid.py` (all run counts match the shipped files, 0 failed runs):

| Grid | Runs | What |
|---|---|---|
| `cap`, `cap2` | 6 + 6 | capacity of both designs (FCFS at 14 req/s, 5,000 requests) |
| `w1_main` | 336 | both designs × 7 orders × loads 60/70/80/90/95/100/120/150% × 3 seeds |
| `w1_targets` | 360 | chunked prefill; chat floor 0.25/1/2 s or batch deadline 60/300/600 s × 5 orders × 85/100/120/150% |
| `w1_pace` | 54 | fixed 15 ms pace for EDF-Triage, Tiers, LLF × 90/120/150%, both designs (Table 15, "fixed") |
| `w2_reject` | 48 | `class_reject`, `edf_reject` × 90/100/120/150%, both designs |
| `w2_memory` | 288 | 2,048 or 4,096 KV blocks × 3 victim rules × Class, EDF-Triage × 70/85/100/120%, both designs |
| `w3_gpus` | 216 | two GPUs, shared (4 orders) or separate (2), chat share 20/50/80%, 70–120% |
| `w4_arrivals` | 180 | Poisson / conversation-trace / code-trace arrivals × 5 policies × 70/85/100/120% |
| `w5_cap` | 36 | `edf_reject_cap` with cap 16/32/64, plus plain `edf_reject` at 150% |

### Simulator, second machine (`x_*` grids)

After the main grids we ran a second set of grids, defined in `sweep.py` (`python3 sweep.py --count` lists them) and described in `EXPERIMENTS.md`. They ran on a second machine with the same Vidur commit (`abae7f6`) and the same final setup, changing only the variable each grid tests. On that machine, reruns of the main grids (`x_rewindow`) agree with the shipped rows within 1.3 points in any 3-seed mean, and by at most 3 points in a single run (`extra_summary.md`, section 0). All `x_*` runs use the pace-order fix described under Reproducing; on one GPU it moved the +Reject means by at most 1.1 points. 1,720 runs in all, 0 failed:

| Grid | Runs | What | Used in the paper for |
|---|---|---|---|
| `x_rewindow` | 420 | `w1_main`, `w2_reject`, `w5_cap` rerun with identical run keys, so the rows also have middle-60% fully-on-time and first/last-third metrics | Table 3 fully-on-time columns, Table 6 fully-on-time column, the rerun check in Methodology |
| `x_baselines` | 144 | `class_triage`, `sjf_prefill`, `class_reject` × both designs × 8 loads × 3 seeds | Table 3, last two rows; the Class-Triage and Shortest-Prompt-First numbers in the text |
| `x_noise` | 180 | `sigma` 0/0.5/1/2 (`mode=point`) and `mode=rank` (every batch estimate = 129 tokens) × EDF-Triage, EDF-Reject, Tiers, LLF × 100/120/150% | Table 15 (all columns but "fixed") and the Output lengths paragraph |
| `x_short` | 168 | 1,500 and 4,000 requests × two draws (`hw` = the hardware's exact requests, `pre8000` = first n of the 8,000 draw) × 7 policies × 100/120% | Table 5 and the simulated last-third numbers in "Long overload" |
| `x_cap` | 90 | cap 16/32/64 × `edf_triage_cap`, `tiers_cap`, `edf_reject_cap` × 100/120/150%; plus 16,000 requests at 120% for EDF-Reject+Cap 32, EDF-Reject, EDF-Triage | Table 9; the 16,000-request cap run in "The cap in simulation" |
| `x_longbatch_cap` | 3 | capacity of the long-batch workload (FCFS at 14 req/s, 5,000 requests): 6.18 req/s | load scale of Table 18 |
| `x_longbatch` | 48 | batch outputs from the trace's top decile (`batch_long_q=0.9`) × deadline 60/120 s × EDF-Triage, LLF, Tiers, EDF-Reject × 100/120% | Table 18 and the appendix paragraph "Longer batch work" |
| `x_late` | 96 | `edf_late`, `edf_late_reject`, `edf_triage`, `edf_reject` × 8 loads, chunked prefill | Table 11 (the d − t < 0 and s < 0 rows, and the caption), the Late rows of Table 8, "Slack's hopeless test" |
| `x_gpus_fix` | 216 | `w3_gpus` rerun with the pace-order fix | the rerun statement in Table 12's caption (the table itself shows `w3_gpus`) |
| `x_margin` | 165 | EDF-Triage with batch hopeless once d − t < m, m = 2/7/15/30/60 s, chats by slack or a 0.1 s margin × 90/100/120/150%; the +Reject form × 100/120/150% | Table 11, left (m = 2–60 s rows) and the 0.1 s chat-margin remark in its caption |
| `x_tiers_thr` | 99 | Tiers' 30 s threshold changed to 0/5/10/20/30/60/120 s × 100/120/150%; EDF-Triage+Cap and EDF-Reject+Cap with cap 24/48 | Table 11, right (the threshold rows) |
| `x_calib_cap` | 3 | capacity with step times fitted to the fifth machine's step logs (`step_calib=a100_r9`; FCFS at 14 req/s, 5,000 requests): 5.082 req/s | load scale of `x_calib`; the 5.08 req/s in "A calibrated simulator" |
| `x_calib` | 88 | `x_short`'s hardware draw (1,500 requests) × 7 policies × 100/120% of 5.082 req/s × 3 seeds, with and without a one-step first-token delay (`ft_delay_steps=1`); 4,000 requests at 120% for EDF, EDF-Triage, seed 1 | Table 5, Fit and +1 columns and mean-gap row; "A calibrated simulator" |
| `x_seeds` | 100 | seeds 1–10 of EDF-Triage, Tiers, LLF (`w1_main` keys) and EDF-Late, EDF-Triage (`x_late` keys) × 100/120% | Table 8's simulated rows |

### Real GPU

- One A100 80GB PCIe at a time (rented on RunPod), vLLM 0.34.0 (V1 engine), Llama-3-8B in bf16 (the public copy `NousResearch/Meta-Llama-3-8B`, served under the name `meta-llama/Meta-Llama-3-8B`).
- `realgpu/serve.sh` matches the chunked-prefill design: `--max-num-seqs 128 --max-num-batched-tokens 512 --enable-chunked-prefill --no-enable-prefix-caching --max-model-len 4096 --gpu-memory-utilization 0.90`, `--scheduling-policy priority` for the stock-priority policies.
- Requests: `realgpu/workloads/poisson_s{1,2,3}.npz`, exported from the simulator's workload code by `make_workloads.py` (2,500 requests per file; the runs use the first 1,500). The long runs use `*_n4000.npz`. Sizes match the simulator's draw for the same seed; arrival times and chat/batch labels are separate draws from the same distributions (see the note in `make_workloads.py`).
- `realgpu/loadgen.py` replays one run open loop over the OpenAI-compatible streaming API (random token ids of the right length, `min_tokens = max_tokens = ` true output length, `ignore_eos`). It records first-token and finish times per request. Rejection runs in the load generator: every 50 ms it cancels requests that have no first token yet and negative slack. The batch cap also runs there: every 20 ms it sends held batch requests in deadline order while fewer than 32 are outstanding.
- Policies `fcfs`, `class`, `edf`, `edf_reject`, `edf_reject_cap` use vLLM's stock priority mode (priority number = 0, class, or deadline in ms). `edf_triage`, `llf`, `tiers`, `edf_late` and the plain-EDF runs `slack_edf` use `realgpu/slack_scheduler.py`, a subclass of vLLM's `AsyncScheduler` loaded with `--scheduler-cls`. It re-sorts the waiting queue before every step with the same keys as `slacksim.key_fn`. Each request's time budget and class go in `vllm_xargs`. The paper's "96-line" class is the version that ran on machines 3 and 4 (`git show main:realgpu/slack_scheduler.py`); the shipped file is the fifth machine's version, which adds the `edf_late` key and an engine step log that is off unless `SLACK_STEP_LOG` is set (with it off, and policy `none`, scheduling is exactly vLLM's own). `loadgen.py` likewise gained the `edf_late` policy name, an opt-in `--tag_rid` and a `t0_unix` field in the run header; `calibrate.py` gained `--out` (default unchanged). The sha256 of every kit file in `env.txt` of the fifth tarball matches the shipped `realgpu/*.py`, `realgpu/*.sh` and `realgpu/r9/run_r9.sh`, in the sixth tarball the shipped `realgpu/*.py`, `realgpu/*.sh` and `realgpu/r10/run_r10.sh`, and in the seventh the same files and `realgpu/r11/run_r11.sh`.
- `calibrate.py` measures idle prefill time and decode pace (`results/calib.json`; a quadratic prefill fit sets chat targets and work estimates). `capacity.py` floods the server at 40 req/s: 5.05 req/s (`results/capacity.json`). Real loads are shares of 5.05, on every machine (the fifth and sixth machines reuse both files; their own calibrations are saved separately for comparison only).
- Runs: 1,500 requests, 3 workload seeds per point (seeds 1–5, adding `poisson_s4.npz` and `poisson_s5.npz`, for the sixth machine's five-seed pairs), middle 60% scored with the same rules as the simulator. The long runs have 4,000 requests at 120% load: one each for five policies, plus seeds 2–3 of Class-Priority and EDF-Triage on the seventh machine.

The seven machines (dates UTC, from `env.txt`, the run logs and the vLLM log in each tarball):

| Machine | Date | Runs | Tarball |
|---|---|---|---|
| 1 | Dec 1–2 (21:18 Dec 1 to 02:04 Dec 2) | calibration, capacity, FCFS / Class / EDF / EDF-Reject × 70/85/100/120% × 3 seeds (48 runs) | `slacksched_realgpu_results.tar.gz` |
| 2 | Dec 2 (about 06:26–07:35) | EDF-Reject+Cap × 100/120% × 3 seeds, a repeat of EDF-Reject 120% seed 1, long runs of Class, EDF-Reject, EDF-Reject+Cap (10 runs) | `slacksched_realgpu_extra.tar.gz` |
| 3 | Dec 3 (about 01:30–02:37) | EDF-Triage, LLF, Tiers × 100/120%, seeds 1–2, plus one plain-EDF check run (`slack_edf`) with our class | `slacksched_realgpu_slack.tar.gz` |
| 4 | Dec 3 (about 03:17–03:48) | the same, seed 3 | `slacksched_realgpu_slack_run3.tar.gz` |
| 5 ("new machine") | Dec 16 (21:24–22:53, 79 min) | `realgpu/r9/run_r9.sh`: step-logged EDF-Reject, Class-Priority and EDF-Triage at 120% seed 1; matched-load EDF-Reject at 109.2/111.8/112.8% plus one EDF-Reject+Cap 120% seed 1; EDF-Late × 3 seeds at 120%; long runs (4,000 requests, 120%) of plain EDF and EDF-Triage with the step log (12 runs) | `slacksched_realgpu_r9.tar.gz` |
| 6 ("sixth machine") | Dec 17 (06:10–08:03, 112 min; pod created 06:08) | `realgpu/r10/run_r10.sh`: EDF-Triage and EDF-Late at 120% × seeds 1–5; the out-of-sample check at 150% seed 1, EDF-Triage and EDF-Reject with the step log; EDF-Reject+Cap at 120% × seeds 1–5, each followed by EDF-Reject without the cap at the matched load (109.0/111.6/112.5/113.1/117.6%) (22 runs) | `slacksched_realgpu_r10.tar.gz` |
| 7 ("seventh machine") | Dec 17 (17:03–18:07 run log, 63 min) | `realgpu/r11/run_r11.sh`: long runs (4,000 requests, 120%) of EDF-Triage and Class-Priority, seeds 2–3, with our scheduler class (4 runs). Same datacenter as the sixth but a new pod, and `nvidia-smi` shows a different PCI bus id, so we count it as another machine | `slacksched_realgpu_r11.tar.gz` |

## Where each figure and table comes from

Numbers are as in the compiled paper. `rescore.csv` is `paper/scripts/rescore.csv`, the per-run real-GPU table that `paper/scripts/rescore.py` builds from the first four tarballs (see Reproducing). `r9/` is `realgpu/results/r9/`, the output of `realgpu/r9/analyze_r9.py` on the fifth tarball; `r10/` is `realgpu/results/r10/`, the output of `realgpu/r10/analyze_r10.py` on the sixth.

| # | Label | Shows | Data | Made by |
|---|---|---|---|---|
| Fig. 1 | `fig:system` | real-GPU setup diagram | none | TikZ in the paper's `main.tex` |
| Fig. 2 | `fig:main` | chats / batch on time vs load, 7 orders | `results/final/w1_main.jsonl` (sarathi) | `paper/plot/fig_main.py` |
| Fig. 3 | `fig:reject` | rejection: chats on time, p99 of served chats | `w1_main.jsonl` (Class, EDF-Triage), `w2_reject.jsonl` (+Reject) | `paper/plot/fig_reject.py` |
| Fig. 4 | `fig:memory` | small KV cache vs full cache | `w2_memory.jsonl` (2,048 blocks, victim `latest`), `w1_main.jsonl` | `paper/plot/fig_memory.py` |
| Fig. 5 | `fig:gpus` | two GPUs at 100%, separate vs shared | `w3_gpus.jsonl` (`edf_reject`, load 1.0) | `paper/plot/fig_gpus.py` |
| Fig. 6 | `fig:arrivals` | arrival timing at 85% | `w4_arrivals.jsonl` | `paper/plot/fig_arrivals.py` |
| Fig. 7 | `fig:real` | real A100 vs simulator | `rescore.csv` (`chat_on`); `w1_main`, `w2_reject`, `w4_arrivals` (sarathi, Poisson) | `paper/scripts/rescore.py`, then `paper/plot/fig_real.py` |
| Fig. 8 | `fig:cap` | batch cap on the real A100 (a); chats on time by third in the 4,000-request runs (b) | `rescore.csv`; raw 4,000-request runs of EDF-Reject and EDF-Reject+Cap in `slacksched_realgpu_extra.tar.gz`, of EDF (`slack_edf`) and EDF-Triage in `slacksched_realgpu_r9.tar.gz` (`long/`) | `paper/scripts/rescore.py`, then `paper/plot/fig_cap.py` |
| Tab. 1 | `tab:findings` | key findings (intro) | none (each cell is copied from a table or the text it cites) | written by hand; checked against the cited tables |
| Tab. 2 | `tab:policies` | the orders and controls | none (definitions; code in `slacksim.key_fn`, `realgpu/loadgen.py`, `realgpu/slack_scheduler.py`) | written by hand |
| Tab. 3 | `tab:knee` | highest load with ≥ 90% of chats on time, both designs; first token and fully on time | first-token columns, first seven rows: `w1_main.jsonl`; fully-on-time columns (`chat_ontime_tpot_mid`): `x_rewindow.jsonl`; last two rows (Class-Triage, Shortest-Prompt-First): `x_baselines.jsonl` | first-token columns: repo `analyze_final.py` → `week1_summary.md` ("Highest load with 9 in 10 chats on time"); the rest: repo `analyze_extra.py` → `extra_summary.md` section 1 ("Fully (mid 60%)" columns) |
| Tab. 4 | `tab:real` | real A100, all policies | `rescore.csv` (`chat_on`, `chat_rej`, `chat_le2x`, `p99`) | `paper/scripts/rescore.py` prints the means; the sd column is the per-run std of `chat_on`, computed by hand |
| Tab. 5 | `tab:runlen` | same requests, sim vs real: 100% / 120% (middle 60% of 1,500 requests), the calibrated simulator at 120% (Fit, +1, mean gap), and first / last third of 4,000 requests at 120% | sim: `x_short.jsonl`, the hardware's requests (`n=1500, draw_n=2500`, and `n=4000` without `draw_n`), `chat_ontime_mid`, `chat_ontime_first3rd` / `_last3rd`; Fit / +1: `x_calib.jsonl` (`n=1500`, without / with `ft_delay_steps`); real 1,500: `rescore.csv` (`chat_on`); real 4,000: Table 7 (EDF and EDF-Triage from `r9/long_runs.csv`) | `paper/scripts/runlen_tab.py` (sim columns and the real 1,500-request columns); Fit, +1 and the mean gaps (+30 / +14 / +5): `paper/scripts/verify_calib.py` and `scripts/analyze_calib.py`; real 4,000 columns copied from Table 7 |
| Tab. 6 | `tab:capsim` | batch cap in simulation | chats and batch on time: `w5_cap.jsonl`, "none" rows = Poisson `edf_reject` rows of `w4_arrivals.jsonl`; fully on time: `x_rewindow.jsonl` (`chat_ontime_tpot_mid`) | chats / batch: summary in `results/final/week5_cap_summary.md` and `w5_cap_table.csv` (the script that wrote them is not in the repo); fully on time: repo `analyze_extra.py` section 4, "Fully on time (mid 60%)" column; seed spread from the same rows |
| Tab. 7 | `tab:long` | long real runs (4,000 requests, 120%), five policies (seed 1) | Class, EDF-Reject, EDF-Reject+Cap: raw `*_n4000.jsonl` in `slacksched_realgpu_extra.tar.gz`; EDF (`slack_edf`) and EDF-Triage: `long/*_n4000.jsonl` in `slacksched_realgpu_r9.tar.gz`; seeds 2–3 in the text: `long/*_n4000.jsonl` in `slacksched_realgpu_r11.tar.gz` | repo `realgpu/score.py` (on time, rejected, batch, first / last third); all five rows are also in `r9/long_runs.csv` and `paper/scripts/verify.py` section 5; held-batch waits with the cap are in `realgpu/results/EXTRA_SUMMARY.md`, from an ad hoc analysis |
| Tab. 8 | `tab:paired` | paired per-seed differences | sim: `x_seeds.jsonl` (seeds 1–10 of EDF-Triage, Tiers, LLF with `w1_main` keys and EDF-Late, EDF-Triage with `x_late` keys; seeds 1–3 are bit-identical to `x_rewindow` / `x_late`); real, first four machines: `rescore.csv` (`chat_on`, `chat_full_mid`); real, starred rows ("Cap − matched" in both blocks, "EDF-Tri. − Late" and its last-third row): the sixth tarball; "Matched − no cap": the sixth machine's matched-load runs (seeds 1–3) minus `rescore.csv`'s first-machine EDF-Reject | `paper/scripts/paired10.py` (sim rows, with the determinism checks), `paper/scripts/paired.py` (real rows from `rescore.csv`; its 3-seed sim rows are the earlier version), `paper/scripts/myscore.py` (starred chats-on-time rows; also `r10/r10_summary.txt` sections 1–2), `paper/scripts/extra.py` (starred fully-on-time row, the last-third row, "Matched − no cap") |
| Tab. 9 | `tab:capall` | batch cap without rejection | `x_cap.jsonl`; "none" rows from `x_rewindow.jsonl` | repo `analyze_extra.py` section 5 |
| Tab. 10 | `tab:realx` | real A100 fully on time, median TPOT | `rescore.csv` (`chat_full_mid`, `tpot_med_all`) | `paper/scripts/rescore.py` |
| Tab. 11 | `tab:margin` | hopeless test with a fixed look-ahead; Tiers threshold | left: m = 2–60 s rows from `x_margin.jsonl`, the d − t < 0 (EDF-Late) and s < 0 (EDF-Triage) rows and the caption's 60–150% numbers from `x_late.jsonl`; right: `x_tiers_thr.jsonl` | repo `analyze_extra.py` → `extra_summary.md` sections 11 (left), 12 (right) and 9 (the `x_late` rows and caption) |
| Tab. 12 | `tab:gpus` | two GPUs by load and chat share | `w3_gpus.jsonl`; the caption's rerun with the pace fix is `x_gpus_fix.jsonl` | table: summary in `week3_summary.md` and `w3_gpus_table.csv` (script not in the repo); rerun comparison: repo `analyze_extra.py` section 10 |
| Tab. 13 | `tab:arrivals` | chats on time by arrival timing | `w4_arrivals.jsonl` | summary in `week4_summary.md`; script not in the repo |
| Tab. 14 | `tab:reject` | rejection in simulation | `w2_reject.jsonl` | repo `analyze_week2.py` → `week2_summary.md` |
| Tab. 15 | `tab:sigma` | noisy length estimates and a fixed pace | σ = 0/0.5/1/2 and "none": `x_noise.jsonl`; "fixed": `w1_pace.jsonl` (sarathi) | σ and none: repo `analyze_extra.py` → `extra_summary.md` section 6; fixed: repo `analyze_final.py` → `week1_summary.md` ("Fixed 15 ms pace vs live pace") |
| Tab. 16 | `tab:targets` | target sweep | `w1_targets.jsonl` + default rows from `w1_main.jsonl` | repo `analyze_final.py` → `week1_summary.md` ("Targets and deadlines") |
| Tab. 17 | `tab:victim` | preemption victim rule | `w2_memory.jsonl` (sarathi, 2,048 blocks, 100%) | repo `analyze_week2.py` → `week2_summary.md` |
| Tab. 18 | `tab:longbatch` | long batch outputs | `x_longbatch.jsonl`; load scale 6.18 req/s from `x_longbatch_cap.jsonl` | repo `analyze_extra.py` section 8; the 455-token mean batch output was computed from `slacksim.gen_workload` by `paper/scripts/longbatch_stats.py` |

Other numbers in the text that come from the `x_*` grids:

- Methodology: the rerun agreement (1.3 points in any 3-seed mean, 3 in a single run) and the +Reject shift from the pace fix (1.1 points in any mean): `x_rewindow.jsonl` against the shipped `w1_main`, `w2_reject`, `w5_cap` rows by run key. `extra_summary.md` section 0 prints the per-run differences; the per-mean maxima were computed ad hoc.
- "The cap in simulation": the 16,000-request run (91% of chats and 77% of batch on time): `x_cap.jsonl`, `n=16000`; `extra_summary.md` section 5, "Does the cap hold over time?".
- "Slack's hopeless test" (EDF-Late at 120%, 85% / 61% of chats among the first / last 1,000 requests, rejection barely changing on-time counts): `x_late.jsonl`, `extra_summary.md` section 9 and `late_paired.py`; "no fixed margin matches the slack test's batch result": section 11.
- The Output lengths paragraph (chats move ≤ 1.3 points, batch drops): `x_noise.jsonl`, section 6.
- "Where the simulator disagrees" and "Long overload": simulated EDF keeps 65% of chats in the last third for seed 1 (4–6% for seeds 2–3): `x_short.jsonl` (`n=4000`, no `draw_n`), printed per seed by `paper/scripts/runlen_tab.py`.

Numbers in the text from the fifth machine (`slacksched_realgpu_r9.tar.gz`):

- "Slower steps" (the step-time diagnosis): small decode-only steps 1.02–1.04× Vidur, full 512-token steps with 65–96 decodes 68–75 ms vs 50–52 ms (1.35–1.43×): `r9/real_vs_vidur.csv` and `verify_steps.py`; summed over a run 1.27–1.42× (1.38–1.42× without rejection): `r9/r9_summary.txt` section B ("real total ... vs Vidur") and `verify_steps.py`; engine vs client first-token timing (up to 5.4 points of served chats) and sort cost (4–5 µs per waiting request, under 2% of total step time): `r9/r9_summary.txt` section B, `r9/sched_overhead_by_queue.csv` and `verify_steps.py`; the step-time fit: `r9/step_time_fit.csv`, `r9/step_time_by_shape.csv`. Vidur's per-step predictions come from `realgpu/r9/vidur_hook.py`. The step logs are the `*.steps.jsonl` files in the tarball (five runs: `diag/` × 3, `long/` × 2).
- "Long overload": EDF 50% / 0% of chats and batch 96% → 1% by third, EDF-Triage 62% / 54% and batch 100% / 94%: `r9/long_runs.csv`, `verify.py` section 5.
- "A calibrated simulator": the step-time fit (`6.4 + 0.76 v` ms plus 0.35 ms per decode for steps with prompt tokens, `1.25 v − 2.0` ms decode-only; R² 0.95 vs 0.10 for Vidur alone) on the fifth machine's 37,513 logged steps: `paper/scripts/verify_calib.py` (refits it from `steps_for_vidur.csv` and `vidur_pred.csv`) and `EXPERIMENTS.md` (`x_calib`); its use in the simulator is `slacksim.STEP_CALIB`. Capacity 5.08 req/s: `x_calib_cap.jsonl`. TPOT within 1.5 ms except EDF-Reject, the gap +30 → +14 → +5 at 120% (2–9 by policy with the extra step) and +10 → +7 → +2 at 100%, EDF-Reject 64% vs 62% on time and 11% vs 38% rejected: `x_calib.jsonl` against `rescore.csv`, printed by `verify_calib.py` and `scripts/analyze_calib.py`.
- Limitations, "Few runs, several machines": the repeated EDF-Reject 120% seed-1 run (60%, 58%, 59% on the first, second and fifth machines) and the four repeats on the fifth machine (0.9–2.6 points): `verify.py` section 1. Machine 5's 79 minutes: `logs/r9.log` and `progress.log` in the tarball.

Numbers in the text from the sixth machine (`slacksched_realgpu_r10.tar.gz`):

- "Slack's hopeless test on hardware": EDF-Triage 60% vs EDF-Late 56% at 120%, five seeds, EDF-Triage ahead in every seed by 3.4 points (0.6 to 6.2), batch within 0.2 points; Table 8's last-third row 1.8 (−4.5 to +8.1): `paper/scripts/myscore.py`, `paper/scripts/extra.py`, `r10/r10_summary.txt` section 1.
- "Matched-load control": cap at 120% vs EDF-Reject at the load the cap let through (109–118%, `matched/match_loads.txt` in the tarball), same token rate within 0.05%, cap minus matched +2.4 (−0.6 to +5.4), fully on time +6.6 (1.5 to 11.7): `myscore.py` (chats, token ratio), `extra.py` (fully on time), `r10/r10_summary.txt` section 2. The matched loads are 1.2 × the share of offered tokens each cap run sent the engine, computed during the run by `run_r10.sh` with `analyze_r9.received_share`.
- "A calibrated simulator", out of sample: the 150% predictions in `results/final/pred150_20261217T055016Z.json` (`written_utc` 05:55 UTC, before the pod was created at 06:08), written by `realgpu/r10/predict150.py`; against the two 150% runs: `r10/pred150_vs_hw.csv`, `r10/r10_summary.txt` section 3, `myscore.py`.
- Limitations, "Few runs, several machines": the sixth machine's seed-1 EDF-Triage and EDF-Reject+Cap runs within 1.3 and 0.7 points of the fifth machine's (`r10/r10_runs.csv` against `r9/new_runs.csv`, compared by hand). Machine 6's 112 minutes: `logs/r10.log` and `progress.log` in the tarball.

Numbers in the text from the seventh machine (`slacksched_realgpu_r11.tar.gz`):

- "Long overload": in all three seeds EDF-Triage kept 55–63% of chats on time and Class-Priority 41–47%, and in the last third 87–94% of batch requests on time against 0%: `r11/r11_summary.txt` (seeds 2–3 next to the seed-1 runs of the second and fifth machines), `realgpu/r11/analyze_r11.py`. Machine 7's 63 minutes: `logs/r11.log` and `progress.log` in the tarball.

A few numbers in the text came from ad hoc looks at the raw files. Most are now printed, each next to the paper's value, by `python3 paper/scripts/adhoc_numbers.py /tmp/ss/raw /tmp/ss/r9 /tmp/ss/r10 /tmp/ss/r11 [--vidur-pred /tmp/ss/r9_analysis/vidur_pred.csv]` (the unpacked tarballs, see Re-scoring the real-GPU runs; run from the repo root): the cap's batch arrival and service rates and share of offered tokens (extra tarball, via `analyze_r9.received_share`), its held-batch waits and slowest batch request, KV cache and running-slot use while requests arrived and during the drain (the vLLM logs of the Dec 3 and later tarballs, sampled every 10 s, and the fifth machine's step logs), the sort cost per waiting request and its share of step time, and the mixed-step ratios to Vidur at 17–32 and 97–128 decodes (pooled over steps with `--vidur-pred`; without it, step-weighted per-run medians from `r9/real_vs_vidur.csv`, 1.106× instead of 1.098× at 17–32). The long-run extrapolation for the cap was not recorded; the script reconstructs it as a linear trend of the slowest batch request per arrival minute in the 4,000-request cap run (18.6–22.2 min to the 120 s deadline, depending on where the fit starts), so it is an estimate. The slot counts in the text (at most 106 while requests arrived, a median of 62–81, up to 123 in the drain) match the fifth machine's step logs; the later vLLM logs reach 127 in the drain (seventh machine) and a median of 48 with the cap, and the KV cache limits (26% / 31%) hold for the Dec 3 runs they name but reach 30% / 37% in the later logs. The script also prints, from the load generator's per-request records, the most requests outstanding (sent, not yet finished) in the EDF-Reject runs of the first and extra tarballs (112; rejected chats' cancel time is not logged, so the script brackets it between the reject condition and the next 50 ms poll, and both ends give 112) and the send lag, scheduled against actual send time (p99 at most 12.7 ms in any run, 99.2% or more within 13 ms; held batch requests of the cap runs left out; main.tex states no send-lag number). From the fifth machine's step logs it prints the median wait of a chat from being scheduled into a step to that step beginning, taken as the previous step's output coming back (61.8–70.1 ms over the five 120% runs), and the 0.5 s floor in steps: 6.8 real steps (median 73.1 ms over steps with prompt tokens) against 9.7 at Vidur's predicted time for the same steps (51.5 ms, step-weighted from `r9/real_vs_vidur.csv`, or pooled with `--vidur-pred`); it is Vidur's time for the real batch shapes, not the simulator's own steps. None of these ad hoc numbers is still computed by hand.

## Reproducing

### Simulator

```bash
./setup.sh      # clones Vidur at abae7f6 into ./vidur, pip-installs requirements.txt
python3 slacksim.py '{"strategy": "fcfs", "qps": 2, "n": 50, "seed": 1}'   # first run trains Vidur's timing models (~20-25 min, once)

# one run in the final setup: EDF-Triage at 120% of chunked-prefill capacity
python3 slacksim.py '{"strategy": "edf_triage", "qps": 8.532, "load": 1.2, "n": 8000, "seed": 1,
                      "sched": "sarathi", "pace": "live", "arrivals": "poisson"}'

# a whole paper grid: python3 scripts/run_grid.py <grid> <out.jsonl> [workers]
mkdir -p rerun
for g in cap w1_main w1_pace w1_targets w2_reject w2_memory w3_gpus w4_arrivals w5_cap; do
  python3 scripts/run_grid.py $g rerun/$g.jsonl 4
done
```

The runner skips run keys that are already in the output file, so writing into `results/final/` does nothing; use a new folder. A `w1_main` run takes about 14 s, a two-GPU run about 40 s (one CPU each). Set `VIDUR_DIR` to use an existing Vidur clone.

Summaries (Tables 3, 15 "fixed", 14, 16, 17):

```bash
python3 analyze_final.py results/final results/final/week1_summary.md
python3 analyze_week2.py results/final results/final/week2_summary.md
```

The second-machine grids (Tables 9, 11 and 18 and parts of 3, 5, 6, 8, 12 and 15; 1,820 runs; `EXPERIMENTS.md` estimates the CPU time per grid):

```bash
./setup.sh                       # once, if ./vidur is not there yet (same Vidur commit abae7f6)
WORKERS=4 ./run_extra.sh         # every x_* grid, then analyze_extra.py; resumable
GRIDS="x_margin x_tiers_thr" ./run_extra.sh                               # a subset
python3 analyze_extra.py results/final results/final/extra_summary.md     # tables only
```

`WORKERS` should be at most the number of CPU cores. Each grid writes `results/final/<grid>.jsonl` and `logs/<grid>.log`; like `run_grid.py`, it skips runs already in the file, so point it at a copy of the repo (or move the shipped `x_*.jsonl` away) to rerun. `x_longbatch` reads the capacity measured by `x_longbatch_cap`, so run that first (`run_extra.sh` does). This top-level `run_extra.sh` is not `realgpu/run_extra.sh` (real-GPU runs, below).

Two things to know when rerunning:

- Vidur is not bit-reproducible here: reruns of the same seed differ by up to about 1.4 points. On a different machine with the same Vidur commit, our reruns of the main grids agreed within 1.3 points in any 3-seed mean and 3 points in a single run.
- `slacksim.py` now has a fix that was made after the main grids were run: the live pace is updated before the +Reject test instead of after it, so rejection uses this GPU's pace from this step. Every shipped +Reject row in the main grids (`w2_reject`, `w5_cap`, the reject rows of `w4_arrivals` and `w3_gpus`) came from the old order; every `x_*` row uses the fixed code. On one GPU the old code used a pace one step old; on two GPUs it could use the other GPU's pace (the paper says so under Table 12, and `x_gpus_fix` is the rerun). Rerun +Reject rows can come out slightly different. `EXPERIMENTS.md` has the details.

### Real GPU, machines 1–4

See `realgpu/README.md` and `realgpu/RUNPOD_SETUP.md` for renting the machine. `realgpu/pod_start.sh` does everything unattended on RunPod. By hand, on the GPU machine:

```bash
cd realgpu
pip install vllm==0.34.0 aiohttp pandas requests
export WEIGHTS=NousResearch/Meta-Llama-3-8B          # or HF_TOKEN=... for Meta's own repo

# stock priority mode: calibration, capacity, FCFS / Class / EDF / EDF-Reject x 70-120% x 3 seeds
tmux new -s vllm 'bash serve.sh'
N=1500 bash run_all.sh                                # -> results/runs/
bash run_extra.sh                                     # EDF-Reject+Cap, a control run, the 4,000-request runs -> results/extra/

# our scheduler class: EDF-Triage, SlackSched-LLF, SlackSched-Tiers (+ plain-EDF check run)
tmux new -s vllm 'SCHEDULER_CLS=slack_scheduler.SlackScheduler SCHED_POLICY=fcfs bash serve.sh'
SEEDS="1 2 3" bash run_slack.sh                       # -> results/slack/
```

`run_all.sh` defaults to 2,500 requests per run; the paper's runs used 1,500, hence `N=1500`. If `results/calib.json` and `results/capacity.json` exist (they are shipped), `run_all.sh` reuses them; delete them to re-measure on a new machine. We ran the scheduler-class runs in two sessions (seeds 1–2 with the check run, then seed 3), which is why there are two `slack` tarballs.

### Real GPU, machine 5 (`realgpu/r9/`)

`run_r9.sh` is the exact script that ran (its sha256 is in `env.txt` in the tarball). It expects `realgpu/` next to it, as in the kit we copied to the pod, so rebuild that layout first:

```bash
mkdir -p /tmp/gpukit && cp realgpu/r9/run_r9.sh /tmp/gpukit/ && cp -r realgpu /tmp/gpukit/realgpu
cd /tmp/gpukit && nohup bash run_r9.sh > r9.log 2>&1 &     # about 80 min on an A100 80GB; ONLY="1 2" runs a subset
```

`realgpu/r9/CHECKLIST.md` has the pod settings and what each experiment does. The results land in `r9_results/` and `r9_results.tgz`.

### Real GPU, machine 6 (`realgpu/r10/`)

`run_r10.sh` is the exact script that ran (its sha256 is in `env.txt` in the tarball). It expects `realgpu/` and `analyze_r9.py` next to it (it calls `analyze_r9.received_share` to set the matched loads); the kit's `analyze_r9.py` was `realgpu/r9/analyze_r9.py` with its two paths changed to that layout, so `cp` it and point those paths at `realgpu/`:

```bash
mkdir -p /tmp/gpukit && cp realgpu/r10/run_r10.sh realgpu/r9/analyze_r9.py /tmp/gpukit/ && cp -r realgpu /tmp/gpukit/realgpu
sed -i 's#os.path.join(HERE, "..")#os.path.join(HERE, "realgpu")#; s#os.path.join(HERE, "..", "results"#os.path.join(HERE, "realgpu", "results"#' /tmp/gpukit/analyze_r9.py
cd /tmp/gpukit && nohup bash run_r10.sh > r10.log 2>&1 &     # about 2 h on an A100 80GB; ONLY="1 3" runs a subset
```

Same pod settings as `realgpu/r9/CHECKLIST.md`. Experiment 3 (the 150% check) needs no prediction file on the pod: the predictions were written beforehand on the simulator side, with Vidur (`python3 realgpu/r10/predict150.py . <out.json>` from the repo root).

### Re-scoring the real-GPU runs

The raw runs are in `realgpu/results/raw/` (md5 sums in `README.txt` there). `paper/scripts/rescore.py` takes the source name from the folder after `/raw/` and globs every `poisson_*.jsonl` below it, so unpack the first four tarballs into their own folders under a directory called `raw`, and the fifth and sixth somewhere else (their step logs are also called `poisson_*.jsonl`):

```bash
mkdir -p /tmp/ss/raw /tmp/ss/r9 /tmp/ss/r10
for t in results extra slack slack_run3; do
  f=realgpu/results/raw/slacksched_realgpu_$t.tar.gz
  d=/tmp/ss/raw/$(basename "$f" .tar.gz); mkdir -p "$d"; tar xzf "$f" -C "$d"
done
tar xzf realgpu/results/raw/slacksched_realgpu_r9.tar.gz -C /tmp/ss/r9
tar xzf realgpu/results/raw/slacksched_realgpu_r10.tar.gz -C /tmp/ss/r10
mkdir -p /tmp/ss/r11 && tar xzf realgpu/results/raw/slacksched_realgpu_r11.tar.gz -C /tmp/ss/r11
python3 paper/scripts/rescore.py /tmp/ss/raw /tmp/ss/rescore.csv
```

This writes `rescore.csv` (73 runs of 1,500 requests; it drops the repeated EDF-Reject 120% seed-1 control run from the extra tarball) and `rescore_all.csv` (all 77 runs, including the 4,000-request ones), and prints means per policy and load. It reproduces the shipped `paper/scripts/rescore.csv` exactly. `realgpu/score.py` in this repo scores the same way per run (`python3 realgpu/score.py <files>`; it overwrites `realgpu/results/real_summary.csv` unless `SCORE_CSV` is set).

The fifth machine (needs numpy and pandas):

```bash
python3 realgpu/r9/analyze_r9.py realgpu/results/raw/slacksched_realgpu_r9.tar.gz --old /tmp/ss/raw --out /tmp/ss/r9_analysis
# Vidur's prediction for every logged step (needs ./vidur from setup.sh), then rerun with it:
python3 realgpu/r9/vidur_hook.py /tmp/ss/r9_analysis/steps_for_vidur.csv /tmp/ss/r9_analysis/vidur_pred.csv --repo .
python3 realgpu/r9/analyze_r9.py realgpu/results/raw/slacksched_realgpu_r9.tar.gz --old /tmp/ss/raw --out /tmp/ss/r9_analysis \
    --vidur-pred /tmp/ss/r9_analysis/vidur_pred.csv
python3 paper/scripts/verify.py /tmp/ss/r9/r9_results /tmp/ss/raw     # independent re-scoring; sections 1, 3, 4, 5
python3 paper/scripts/verify_steps.py /tmp/ss/r9_analysis             # step time vs Vidur, engine vs client, sort cost
python3 realgpu/r9/tests/test_slack_scheduler.py .                    # scheduler class vs slacksim keys, step log
```

`analyze_r9.py` writes the small files shipped in `realgpu/results/r9/` (the same apart from the `path` column of `new_runs.csv` and the first line of `r9_summary.txt`, which name the local folders) and two large ones that are not shipped: `steps_for_vidur.csv` (every logged step's shape, about 4 MB) and `ttft_engine_vs_client.csv` (about 4 MB). `verify_steps.py` reads both plus `vidur_pred.csv`. `realgpu/results/r9/real_vs_vidur.csv` was made with Vidur's predictions from `vidur_hook.py`; Vidur's step time is not bit-reproducible, so a rerun can differ slightly.

The sixth machine and the calibrated simulator (scipy for the last three paper scripts; from the repo root, after the block above):

```bash
python3 realgpu/r10/analyze_r10.py realgpu/r9 /tmp/ss/r10/r10_results results/final/pred150_20261217T055016Z.json /tmp/ss/r10_analysis
python3 paper/scripts/myscore.py             # /tmp/ss/r10/r10_results: EDF-Triage vs EDF-Late, cap vs matched, 150% check
python3 paper/scripts/extra.py               # + /tmp/ss/rescore_all.csv: fully on time, thirds, matched vs the first machine's no-cap runs
python3 paper/scripts/verify_calib.py        # . and /tmp/ss/r9_analysis: calibrated capacity, Table 5 Fit / +1 gaps, the step-time fit
python3 scripts/analyze_calib.py . paper/scripts/rescore.csv realgpu/results/r9/long_runs.csv results/final/x_short_rerun.jsonl
```

The seventh machine's long runs and the 10-seed simulator pairs (the kit directory is `/tmp/gpukit` from the machine-6 block, which has `analyze_r9.py` and `realgpu/` in the layout `analyze_r11.py` expects):

```bash
python3 realgpu/r11/analyze_r11.py /tmp/gpukit /tmp/ss/r11/r11_results /tmp/ss/r11_analysis \
    /tmp/ss/raw/slacksched_realgpu_extra/results/extra/poisson_class_L1.2_s1_n4000.jsonl \
    /tmp/ss/r9/r9_results/long/poisson_edf_triage_L1.2_s1_n4000.jsonl
python3 paper/scripts/paired10.py results/final/x_seeds.jsonl results/final   # Table 8's simulated rows
```

`analyze_r11.py` reproduces the shipped `realgpu/results/r11/` files. `x_seeds` reruns with `GRIDS=x_seeds ./run_extra.sh` (needs `./vidur`; 100 runs, about 28 CPU-min).

`analyze_r10.py` reproduces the shipped `realgpu/results/r10/` files (the `path` column of `r10_runs.csv` was made relative after the run). The `x_calib` grids themselves rerun with `GRIDS="x_calib_cap x_calib" ./run_extra.sh` (needs `./vidur`).

### Figures

The scripts need pandas, matplotlib and the DejaVu Sans font. Their default paths point at our own machine, so set:

```bash
export SLACKSCHED_RESULTS=$PWD/results/final                              # simulator jsonl
export SLACKSCHED_REAL=/tmp/ss/rescore.csv                                # from rescore.py (or the shipped $PWD/paper/scripts/rescore.csv)
export SLACKSCHED_LONG=/tmp/ss/raw/slacksched_realgpu_extra/results/extra # EDF-Reject(+Cap) *_n4000.jsonl runs (Fig. 8b)
export SLACKSCHED_LONG_R9=/tmp/ss/r9/r9_results/long                        # EDF and EDF-Triage *_n4000.jsonl runs (Fig. 8b)
export SLACKSCHED_FIGS=/tmp/ss/figs; mkdir -p "$SLACKSCHED_FIGS"
cd paper/plot && for f in fig_*.py; do python3 "$f"; done
```

`fig_main.py`, `fig_reject.py`, `fig_memory.py`, `fig_gpus.py` and `fig_arrivals.py` need only `SLACKSCHED_RESULTS`; `fig_real.py` needs it and `SLACKSCHED_REAL`; `fig_cap.py` needs `SLACKSCHED_REAL`, `SLACKSCHED_LONG` and `SLACKSCHED_LONG_R9`.

## Limits worth knowing

- Every headline result is at 100–150% of capacity, beyond the range where Vidur's accuracy was validated (up to about 85–95%). Real capacity was 29% lower than simulated (5.05 vs 7.11 req/s); on the fifth machine full mixed engine steps were about 1.4× slower than Vidur predicts for the same batch shape. The calibrated simulator (`x_calib`) is fitted to that one machine's 120% runs and adds the one-step delay only when scoring.
- Output lengths are known exactly in every final run except the σ and "none" columns of Table 15 (`x_noise`). On the real GPU each request is forced to its true length.
- Simulated fully-on-time numbers, the extra baselines, Tables 5, 9, 11 and 18, Table 8's simulated rows (`x_seeds`), Table 15 except its "fixed" column, come from the second simulation machine; the rest of the simulator results come from the first.
- On the real GPU, rejection and the cap live in the load generator. It can't see whether a request without a first token is waiting or already part-way through prefill, and the cap counts requests sent, not requests running.
- Real runs used seven different rented A100s (table above). EDF-Triage vs EDF-Late and cap vs matched load are paired on the sixth machine alone; cap vs no cap (machines 2 and 1), matched vs no cap (6 and 1) and Tiers vs Class-Priority (3–4 and 1) cross machines. Repeats of the same run on different machines differed by 0.9–2.6 points; the sixth machine's seed-1 EDF-Triage and EDF-Reject+Cap runs came within 1.3 and 0.7 points of the fifth's.
- Three seeds per point (five for the sixth machine's pairs, ten for Table 8's simulated rows), one run for each long test except Class-Priority and EDF-Triage (three, two machines each), one seed for the 150% check.

## Not used in the paper

- `realgpu/run_long_edf.sh` (a long hardware EDF vs EDF-Triage run, documented in `EXPERIMENTS.md`) was never run; the long EDF and EDF-Triage runs in Table 7 came from experiment 4 of `realgpu/r9/run_r9.sh` instead, with the same workload files and settings.
- Parts of the `x_*` grids the paper does not report: the `pre8000` draw of `x_short`, the Class+Reject rows of `x_baselines`, the +Reject rows of `x_margin`, the cap 24/48 rows of `x_tiers_thr`, and most of the extra metrics in `extra_summary.md`.
- From the fifth machine: the step-logged EDF-Reject, Class-Priority and EDF-Triage 120% seed-1 runs (`diag/`) and the EDF-Reject+Cap 120% seed-1 repeat (`matched/`) feed the step-time diagnosis and the machine checks only, not the means of Tables 4 and 10; its own calibrations (`calib_r9*.json`) are for comparison only.
- From the sixth machine: its calibrations (`calib_r10_F.json`, `calib_r10_P.json`) are for comparison only, and no shipped script reads the step logs of its two 150% runs (`pred150/*.steps.jsonl`).
- `x_calib`'s 100% rows with the extra step and its 4,000-request rows are reported only in `EXPERIMENTS.md` and `analyze_calib.py`'s output (the paper gives the 100% mean gaps). With neither `step_calib` nor `ft_delay_steps` set, `slacksim.py` runs as before and only adds a few new timing keys to each result row (`x_short_rerun.jsonl`: 168/168 runs identical on every old key).
- `scripts/run_grid.py` also has `repro`, `steady` and `steady_ss` grids from the audit.
- `sweep.py`'s older grids (`main`, `sigma`, `stress`, ...) are the midterm-era setup and no longer feed the paper; Table 15's noise columns come from `x_noise`.

## History

1. **Midterm.** The midterm deck's results and charts came from our original scripts (the first `slacksim.py`, `analyze.py`, `sweep.sh` and `plots.py`), which are not in this repo; the files here with the same names are the rewrite described next. That setup used Vidur's vLLM prefill-first scheduler, a fixed 15 ms decode pace, Vidur's clipped Poisson arrivals, 3,000 requests per run, and a synthetic length predictor.
2. **Audit.** The code here started as an independent reimplementation written during an audit of the midterm results (`docs/review.md`). It reproduces the deck's scorecard within a few points (section 3.1 of the review). Those runs are `results/*.jsonl` (832 runs), summarized by `analyze.py` and `extra_analysis.py` into `results/summary.md`, `results/extra_summary.md` and `figs/`.
3. **Final.** We then extended the same code for the paper: hooks on the chunked-prefill scheduler, live pace, true Poisson arrivals, rejection, the batch cap, preemption victims, two GPUs and trace arrivals (`scripts/run_grid.py`, `results/final/`), and the real-GPU code in `realgpu/` (machines 1–4, Dec 1 to Dec 3, 2026). The length-predictor study was dropped to focus on ordering.
4. **Second machine.** Then the `x_*` grids (`sweep.py`, `run_extra.sh`, `analyze_extra.py`, `EXPERIMENTS.md`) on a second simulation machine with the same Vidur commit: reruns of the main grids with middle-60% fully-on-time metrics, extra baselines, length noise in the final setup, the simulator on the hardware's exact requests, the cap with other orders and over 16,000 requests, long batch work, a past-deadline hopeless test, the two-GPU rerun with the pace fix, fixed look-ahead margins and the Tiers threshold.
5. **Fifth A100.** One more hardware session on Dec 16 (`realgpu/r9/`): an engine step log in our scheduler class to compare step times with Vidur, the matched-load control for the batch cap, EDF-Late on hardware, and long runs of plain EDF and EDF-Triage.
6. **Calibrated simulator, sixth A100.** Then Vidur's step times fitted to the fifth machine's step logs, with and without a one-step first-token delay (`x_calib_cap`, `x_calib`, `scripts/analyze_calib.py`), its 150% predictions written down, and a last hardware session on Dec 17 (`realgpu/r10/`): EDF-Triage vs EDF-Late and the cap vs matched load on one machine with five seeds, and the 150% out-of-sample check.
7. **More seeds.** Table 8's simulated pairs rerun with seeds 1–10 on one machine (`x_seeds`, `paired10.py`), and a seventh A100 on Dec 17 (`realgpu/r11/`) for seeds 2–3 of the long Class-Priority and EDF-Triage runs.
