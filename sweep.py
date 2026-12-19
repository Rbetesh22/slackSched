"""Run grids of slacksim experiments in parallel; append JSON lines to a results file.
usage: python sweep.py <grid_name> <out.jsonl> [workers]
grids: sanity, main, sigma, stress, long, extra, inflate, slo, kv2k, lowload, sarathi
experiment pack (final setup; see EXPERIMENTS.md): x_rewindow, x_baselines, x_noise, x_short,
       x_cap, x_longbatch_cap, x_longbatch, x_late, x_gpus_fix, x_margin, x_tiers_thr, x_calib_cap, x_calib, x_seeds
       (python sweep.py --count lists run counts)
"""
import itertools
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
VIDUR_DIR = os.environ.get("VIDUR_DIR", os.path.join(HERE, "vidur"))

STRATS = ["fcfs", "class", "sjf", "edf", "edf_triage", "tiers", "llf"]


def grid(name):
    G = []
    if name == "sanity":
        for s in STRATS:
            G.append(dict(strategy=s, qps=9, n=3000, seed=1))
        for q in [6.5, 7, 8, 12, 20]:
            G.append(dict(strategy="fcfs", qps=q, n=3000, seed=1))
    elif name == "main":
        for s, q, sd in itertools.product(STRATS, [5, 6, 7, 8, 9], range(1, 6)):
            G.append(dict(strategy=s, qps=q, n=3000, seed=sd))
    elif name == "sigma":
        for q, sd, sig in itertools.product([7, 9], range(1, 6), [0, 0.5, 1, 1.5, 2]):
            for m in ["rank", "point", "upper"]:
                G.append(dict(strategy="llf", qps=q, n=3000, seed=sd, sigma=sig, mode=m))
            G.append(dict(strategy="sjf", qps=q, n=3000, seed=sd, sigma=sig))
    elif name == "stress":
        base = ["fcfs", "class", "sjf", "edf", "edf_triage", "llf"]
        variants = {
            "mix80": dict(chat_frac=0.8),
            "ddl300": dict(batch_ddl=300.0),
            "truepoisson": dict(arrivals="poisson"),
            "bursty": dict(arrivals="gamma_cv2"),
            "kv8k": dict(num_blocks=8192),       # 131k tokens of KV (~16 GB) -> forces preemption
        }
        for (vn, v), s, q, sd in itertools.product(variants.items(), base, [7, 9], range(1, 4)):
            d = dict(strategy=s, qps=q, n=3000, seed=sd, variant=vn)
            d.update(v)
            G.append(d)
    elif name == "long":
        for s, q, sd in itertools.product(["fcfs", "class", "edf", "edf_triage", "llf"], [6, 7, 9], range(1, 3)):
            G.append(dict(strategy=s, qps=q, n=10000, seed=sd, variant="n10k"))
    elif name == "extra":
        for s, q, sd in itertools.product(["class_triage", "sjf_prefill"], [5, 6, 7, 8, 9], range(1, 6)):
            G.append(dict(strategy=s, qps=q, n=3000, seed=sd))
        for vn, v in {"mix80": dict(chat_frac=0.8), "kv8k": dict(num_blocks=8192), "bursty": dict(arrivals="gamma_cv2")}.items():
            for q, sd in itertools.product([7, 9], range(1, 4)):
                d = dict(strategy="class_triage", qps=q, n=3000, seed=sd, variant=vn)
                d.update(v)
                G.append(d)
        for q, sd in itertools.product([6, 7, 9], range(1, 3)):
            G.append(dict(strategy="class_triage", qps=q, n=10000, seed=sd, variant="n10k"))
    elif name == "inflate":
        # does the "upper bound" batch gain come from information or just pessimism? sigma=0, est = true*k
        for q, sd, k in itertools.product([7, 9], range(1, 6), [1, 2, 4, 8, 13]):
            G.append(dict(strategy="llf", qps=q, n=3000, seed=sd, sigma=0, mode=f"inflate{k}"))
    elif name == "slo":
        for s, q, sd in itertools.product(STRATS + ["class_triage", "sjf_prefill"], [7, 9], range(1, 4)):
            G.append(dict(strategy=s, qps=q, n=3000, seed=sd, variant="slo_metrics"))
    elif name == "kv2k":   # 2048 blocks = 32k tokens of KV: memory genuinely binds
        for s, q, sd in itertools.product(["fcfs", "class", "sjf", "edf", "edf_triage", "llf"], [5, 7, 9], range(1, 4)):
            G.append(dict(strategy=s, qps=q, n=3000, seed=sd, variant="kv2k", num_blocks=2048))
    elif name == "sarathi":  # chunked prefill (vLLM V1-like), FCFS only: the TPOT side-finding check
        for q, sd in itertools.product([5, 6, 7], range(1, 6)):
            G.append(dict(strategy="fcfs", qps=q, n=3000, seed=sd, variant="sarathi", sched="sarathi"))
    elif name == "lowload":
        for s, q, sd in itertools.product(STRATS, [4, 5.5], range(1, 6)):
            G.append(dict(strategy=s, qps=q, n=3000, seed=sd))
    elif name.startswith("x_"):
        G = xgrid(name)
    return G


# ----------------------------------------------------------------------------
# Experiment pack. Every x_ grid copies the final setup of scripts/run_grid.py (w1_main etc.):
# chunked-prefill design ("sarathi"), live pace, true Poisson arrivals, n=8000, seeds 1-3,
# chat target 0.5 s / 5x prefill, batch deadline 120 s, load = share of measured capacity
# (7.11 req/s chunked, 6.39 prefill-first) -- and changes only the variable under test.
# ----------------------------------------------------------------------------
CAP = {"vllm": 6.39, "sarathi": 7.11}
MAIN_LOADS = [0.6, 0.7, 0.8, 0.9, 0.95, 1.0, 1.2, 1.5]
OVER = [1.0, 1.2, 1.5]
SEEDS = range(1, 4)
LONGBATCH_Q = 0.9      # batch outputs resampled from the trace's top decile
MARGINS = [2, 7, 15, 30, 60]   # x_margin: fixed hopeless margins (s)
SHORT_STRATS = ["fcfs", "class", "edf", "edf_triage", "edf_reject", "tiers", "llf"]   # x_short, x_calib
STEP_CALIB = "a100_r9"         # x_calib: slacksim.STEP_CALIB entry (fit on the r9 hardware step logs)


def _final(variant, strategy, load, seed, sched="sarathi", cap=None, **kw):
    cap = cap or CAP[sched]
    d = dict(n=8000, arrivals="poisson", pace="live", sched=sched, strategy=strategy,
             qps=round(load * cap, 3), load=load, seed=seed, variant=variant)
    d.update(kw)
    return d


def longbatch_capacity(path=None):
    """Capacity (req/s) of the long-batch workload, measured by x_longbatch_cap (n / makespan, mean of seeds).
    Env CAP_LB overrides. Loads in x_longbatch are shares of this number."""
    return measured_capacity("x_longbatch_cap", "CAP_LB", path)


def measured_capacity(cap_grid, env, path=None):
    """Mean n / makespan of the FCFS-flood runs in results/final/<cap_grid>.jsonl (the method of the "cap" grid)."""
    if os.environ.get(env):
        return float(os.environ[env])
    path = path or os.path.join(HERE, "results", "final", f"{cap_grid}.jsonl")
    caps = []
    if os.path.exists(path):
        for line in open(path):
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if "error" not in d and d.get("makespan"):
                caps.append(d["n"] / d["makespan"])
    if len(caps) < 3:
        raise SystemExit(f"needs the capacity: run {cap_grid} first ({path}), or set {env}=<req/s>")
    return round(sum(caps) / len(caps), 3)


def xgrid(name):
    G = []
    if name == "x_rewindow":
        # exact copies of the paper's main, rejection and cap runs (same keys as results/final/w1_main,
        # w2_reject, w5_cap), rerun so every row also carries the new middle-60% / thirds metrics.
        sys.path.insert(0, os.path.join(HERE, "scripts"))
        import run_grid
        for g in ("w1_main", "w2_reject", "w5_cap"):
            G += run_grid.grid(g)
    elif name == "x_baselines":   # audit N10: missing simple baselines, at the main grid's loads, both designs
        # (class_reject at 90-150% is also in w2_reject; rerun here at all eight loads so the rows share one file)
        for sch, s, f, sd in itertools.product(["vllm", "sarathi"], ["class_triage", "sjf_prefill", "class_reject"],
                                               MAIN_LOADS, SEEDS):
            G.append(_final(name, s, f, sd, sched=sch))
    elif name == "x_noise":       # audit N7: oracle lengths. log-normal noise on the batch length estimate
        for s, f, sig, sd in itertools.product(["edf_triage", "edf_reject", "tiers", "llf"], OVER,
                                               [0, 0.5, 1, 2], SEEDS):
            G.append(_final(name, s, f, sd, sigma=sig, mode="point"))
        for s, f, sd in itertools.product(["edf_triage", "edf_reject", "tiers", "llf"], OVER, SEEDS):
            G.append(_final(name, s, f, sd, sigma=0, mode="rank"))   # no length information at all (median)
    elif name == "x_short":       # audit N3/F2: is the sim-hardware gap run length? hardware-length runs
        # Two draws per length:
        #  "hw":   n=1500 with draw_n=2500, n=4000 the plain n=4000 draw -- exactly the request sequences of the
        #          shipped real-GPU workloads (realgpu/workloads/poisson_s{seed}.npz and *_n4000.npz);
        #  "pre8000": draw_n=8000 -- the first n requests of the n=8000 runs in w1_main, so run length is the
        #          only change vs the main grid (same draw as make_workloads.py PREFIX_OF=8000).
        for (n, dn), s, f, sd in itertools.product([(1500, 2500), (4000, None), (1500, 8000), (4000, 8000)],
                                                   SHORT_STRATS, [1.0, 1.2], SEEDS):
            d = _final(name, s, f, sd, n=n)
            if dn:
                d["draw_n"] = dn
            G.append(d)
    elif name == "x_cap":         # audit N5/N10: batch cap with and without rejection; does it hold over time
        for s, c, f, sd in itertools.product(["edf_triage_cap", "tiers_cap", "edf_reject_cap"], [16, 32, 64],
                                             OVER, SEEDS):
            G.append(_final(name, s, f, sd, batch_cap=c))
        for sd in SEEDS:          # twice as long (about 37 min of simulated overload): first vs last third
            G.append(_final(name, "edf_reject_cap", 1.2, sd, n=16000, batch_cap=32))
            G.append(_final(name, "edf_reject", 1.2, sd, n=16000))     # same without the cap
            G.append(_final(name, "edf_triage", 1.2, sd, n=16000))     # keeps hopeless work: batch backlog (N5)
    elif name == "x_longbatch_cap":   # capacity of the long-batch workload (same method as the "cap" grid)
        for sd in SEEDS:
            G.append(dict(strategy="fcfs", qps=14, n=5000, seed=sd, sched="sarathi", arrivals="poisson",
                          batch_long_q=LONGBATCH_Q, variant=name))
    elif name == "x_longbatch":   # audit N11: is "slack ~ EDF" an artifact of short batch work?
        cap = longbatch_capacity()
        for s, f, bd, sd in itertools.product(["edf_triage", "llf", "tiers", "edf_reject"], [1.0, 1.2],
                                              [60.0, 120.0], SEEDS):
            G.append(_final(name, s, f, sd, cap=cap, batch_ddl=bd, batch_long_q=LONGBATCH_Q, cap_lb=cap))
    elif name == "x_late":        # hopeless test: slack-based s_r < 0 vs QoServe-style "already late" (d_r - t < 0)
        # edf_triage / edf_reject are in-grid references: rerun with the pace-order fix (see EXPERIMENTS.md), so
        # all four orders come from the same code; edf_reject differs from w2_reject by that fix only
        for s, f, sd in itertools.product(["edf_late", "edf_late_reject", "edf_triage", "edf_reject"],
                                          MAIN_LOADS, SEEDS):
            G.append(_final(name, s, f, sd))
    elif name == "x_margin":      # hopeless test with a fixed look-ahead: d_r - t < m (no per-request work estimate)
        # m = 0 is EDF-Late, s_r < 0 is EDF-Triage (both in x_late, same keys and code). 7 s ~ median batch service
        # time (first step to last token) at 100-150% load under EDF-Triage, 15-30 s ~ its 90th percentile.
        # Chats: own idle prefill time (= slack's chat test) or a constant 0.1 s (~ median idle prefill).
        for m, f, sd in itertools.product(MARGINS, [0.9] + OVER, SEEDS):
            G.append(_final(name, "edf_margin", f, sd, margin_s=m))
            G.append(_final(name, "edf_margin", f, sd, margin_s=m, chat_margin_s=0.1))
        for m, f, sd in itertools.product(MARGINS, OVER, SEEDS):
            G.append(_final(name, "edf_margin_reject", f, sd, margin_s=m))
    elif name == "x_tiers_thr":   # SlackSched-Tiers' "starving batch" threshold (paper: 30 s, untuned)
        # 0: no batch tier 2 (all safe batch shortest-first); >= 120 s (the batch deadline): every safe batch
        # request in tier 2 by slack, tier 3 empty. 30 s rows rerun x_noise's sigma=0 tiers runs (extra key only).
        for thr, f, sd in itertools.product([0, 5, 10, 20, 30, 60, 120], OVER, SEEDS):
            G.append(_final(name, "tiers", f, sd, tiers_starve_s=thr))
        for s, c, f, sd in itertools.product(["edf_triage_cap", "edf_reject_cap"], [24, 48], OVER, SEEDS):
            G.append(_final(name, s, f, sd, batch_cap=c))   # cap sizes between x_cap's 16 / 32 / 64
    elif name == "x_gpus_fix":    # the paper's two-GPU runs (w3_gpus, shared and separate) with the pace-order fix
        # same configurations as scripts/run_grid.py grid("w3_gpus"); only the variant label differs, so rows from
        # the fixed code are never confused with the shipped (unfixed) w3_gpus rows
        sys.path.insert(0, os.path.join(HERE, "scripts"))
        import run_grid
        for d in run_grid.grid("w3_gpus"):
            G.append(dict(d, variant=name))
    elif name == "x_calib_cap":   # capacity with Vidur's step times calibrated to the measured A100 steps
        for sd in SEEDS:
            G.append(dict(strategy="fcfs", qps=14, n=5000, seed=sd, sched="sarathi", arrivals="poisson",
                          step_calib=STEP_CALIB, variant=name))
    elif name == "x_calib":       # x_short's hw draw with calibrated step times, load = share of calibrated capacity
        cap = measured_capacity("x_calib_cap", "CAP_CALIB")
        kw = dict(cap=cap, step_calib=STEP_CALIB, cap_calib=cap)
        for s, f, sd in itertools.product(SHORT_STRATS, [1.0, 1.2], SEEDS):
            G.append(_final(name, s, f, sd, n=1500, draw_n=2500, **kw))
        for s in ["edf", "edf_triage"]:   # next to the hardware n = 4,000 runs (plain n = 4,000 draw)
            G.append(_final(name, s, 1.2, 1, n=4000, **kw))
            G.append(_final(name, s, 1.2, 1, n=4000, ft_delay_steps=1, **kw))
        for s, f, sd in itertools.product(SHORT_STRATS, [1.2, 1.0], SEEDS):   # + first token one step late (async)
            G.append(_final(name, s, f, sd, n=1500, draw_n=2500, ft_delay_steps=1, **kw))
    elif name == "x_seeds":       # tab:paired simulated rows with seeds 1-10 on one machine
        # w1_main keys (EDF-Triage, Tiers, LLF) and x_late keys (EDF-Late, EDF-Triage), chunked prefill, 100/120%
        for s, f, sd in itertools.product(["edf_triage", "tiers", "llf"], [1.0, 1.2], range(1, 11)):
            G.append(dict(n=8000, arrivals="poisson", pace="live", strategy=s, qps=round(f * CAP["sarathi"], 3),
                          load=f, sched="sarathi", seed=sd, variant="w1_main"))
        for s, f, sd in itertools.product(["edf_late", "edf_triage"], [1.0, 1.2], range(1, 11)):
            G.append(_final("x_late", s, f, sd))
    else:
        raise SystemExit(f"unknown grid {name}")
    return G


XGRIDS = ["x_rewindow", "x_baselines", "x_noise", "x_short", "x_cap", "x_longbatch_cap", "x_longbatch",
          "x_late", "x_gpus_fix", "x_margin", "x_tiers_thr", "x_calib_cap", "x_calib", "x_seeds"]


def work(p):
    # one fresh process per run (Vidur keeps global state; fork-pools hang)
    import subprocess
    vd = VIDUR_DIR
    try:
        import hashlib
        q = dict(p)  # own output folder per run, so parallel runs never write to the same place
        q.setdefault("out_dir", "/tmp/vidur_out/" + hashlib.md5(json.dumps(p, sort_keys=True).encode()).hexdigest()[:12])
        out = subprocess.run([sys.executable, os.path.join(HERE, "slacksim.py"), json.dumps(q)],
                             cwd=vd, capture_output=True, text=True, timeout=1800)
        line = [l for l in out.stdout.splitlines() if l.startswith("{")][-1]
        r = json.loads(line)
    except Exception as e:
        r = dict(p, error=repr(e))
    r["key"] = json.dumps(p, sort_keys=True)
    return r


if __name__ == "__main__":
    if sys.argv[1:2] == ["--count"]:
        for g in XGRIDS:
            try:
                print(g, len(grid(g)))
            except SystemExit as e:
                print(g, "?", e)
        sys.exit(0)
    name, out = sys.argv[1], sys.argv[2]
    w = int(sys.argv[3]) if len(sys.argv) > 3 else 2
    G = grid(name)
    if not G:
        raise SystemExit(f"grid {name!r} is empty or unknown")
    done = set()
    if os.path.exists(out):
        for line in open(out):
            try:
                d = json.loads(line)
            except ValueError:   # half-written last line after a crash: that run is simply redone
                continue
            if "error" not in d:
                done.add(d.get("key"))
    todo = [g for g in G if json.dumps(g, sort_keys=True) not in done]
    print(f"{name}: {len(G)} runs, {len(todo)} to do", flush=True)
    from multiprocessing.pool import ThreadPool as Pool
    with Pool(w) as pool, open(out, "a") as f:
        for i, r in enumerate(pool.imap_unordered(work, todo)):
            f.write(json.dumps(r, default=float) + "\n")
            f.flush()
            if i % 10 == 0:
                print(i, r.get("strategy"), r.get("qps"), r.get("wall"), r.get("error", ""), flush=True)
