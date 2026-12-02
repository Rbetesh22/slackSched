"""Extra grids for the talk-prep audit, reusing the repo's sweep.work runner.
usage: python run_grid.py <grid> <out.jsonl> [workers]
grids:
  repro  - rerun 4 runs from results/main.jsonl to confirm the code reproduces them
  steady - long runs under/near capacity (steady state), 4 strategies x 6 loads x 3 seeds
"""
import itertools, json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import sweep  # noqa: E402


def grid(name):
    G = []
    if name == "repro":
        for s, q in [("edf_triage", 9), ("fcfs", 7), ("class", 5), ("llf", 8)]:
            G.append(dict(strategy=s, qps=q, n=3000, seed=1))
    elif name == "steady":
        for s, q, sd in itertools.product(["fcfs", "class", "edf", "edf_triage"],
                                          [4.0, 4.5, 5.0, 5.5, 5.75, 6.0], range(1, 4)):
            G.append(dict(strategy=s, qps=q, n=8000, seed=sd, variant="steady"))
    elif name == "steady_ss":
        for s, q, sd in itertools.product(["tiers", "llf"], [4.0, 4.5, 5.0, 5.5, 5.75, 6.0], range(1, 4)):
            G.append(dict(strategy=s, qps=q, n=8000, seed=sd, variant="steady"))
    elif name == "cap":   # capacity: finished requests per second when heavily overloaded
        for sch, sd in itertools.product(["vllm", "sarathi"], range(1, 4)):
            G.append(dict(strategy="fcfs", qps=14, n=5000, seed=sd, sched=sch, arrivals="poisson", variant="cap"))
    elif name in ("w1_main", "w1_targets", "w1_pace"):
        # final runs: true Poisson arrivals, live decode pace, load = share of each design's capacity
        CAP = {"vllm": 6.39, "sarathi": 7.11}      # measured by the "cap" grid
        base = dict(n=8000, arrivals="poisson", pace="live")
        if name == "w1_main":    # both designs, all 7 policies, under and over capacity
            for sch, s, f, sd in itertools.product(["vllm", "sarathi"],
                    ["fcfs", "class", "sjf", "edf", "edf_triage", "tiers", "llf"],
                    [0.6, 0.7, 0.8, 0.9, 0.95, 1.0, 1.2, 1.5], range(1, 4)):
                G.append(dict(base, strategy=s, qps=round(f * CAP[sch], 3), load=f, sched=sch, seed=sd, variant="w1_main"))
        elif name == "w1_targets":   # newer design only; change one target at a time
            combos = [(0.25, 120), (1.0, 120), (2.0, 120), (0.5, 60), (0.5, 300), (0.5, 600)]
            for (cs, bd), s, f, sd in itertools.product(combos, ["fcfs", "class", "edf", "edf_triage", "tiers"],
                                                        [0.85, 1.0, 1.2, 1.5], range(1, 4)):
                G.append(dict(base, strategy=s, qps=round(f * CAP["sarathi"], 3), load=f, sched="sarathi",
                              chat_slo_s=cs, batch_ddl=bd, seed=sd, variant="w1_targets"))
        else:   # fixed 15 ms pace vs live pace, for the policies that use batch time-left
            for sch, s, f, sd in itertools.product(["vllm", "sarathi"], ["edf_triage", "tiers", "llf"],
                                                   [0.9, 1.2, 1.5], range(1, 4)):
                G.append(dict(base, pace="fixed", strategy=s, qps=round(f * CAP[sch], 3), load=f, sched=sch, seed=sd, variant="w1_pace"))
    elif name in ("w2_reject", "w2_memory"):
        CAP = {"vllm": 6.39, "sarathi": 7.11}
        base = dict(n=8000, arrivals="poisson", pace="live")
        if name == "w2_reject":   # item 2: turn hopeless requests away (FCFS/class/EDF+triage come from w1_main)
            for sch, s, f, sd in itertools.product(["vllm", "sarathi"], ["class_reject", "edf_reject"],
                                                   [0.9, 1.0, 1.2, 1.5], range(1, 4)):
                G.append(dict(base, strategy=s, qps=round(f * CAP[sch], 3), load=f, sched=sch, seed=sd, variant="w2_reject"))
        else:   # item 4 (RQ3): small GPU memory so requests get kicked out; who to kick out
            for sch, s, v, f, nb, sd in itertools.product(["vllm", "sarathi"], ["class", "edf_triage"],
                                                          ["latest", "batch_first", "cheapest"],
                                                          [0.7, 0.85, 1.0, 1.2], [2048, 4096], range(1, 4)):
                G.append(dict(base, strategy=s, victim=v, num_blocks=nb, qps=round(f * CAP[sch], 3), load=f,
                              sched=sch, seed=sd, variant="w2_memory"))
    elif name == "cap2":   # capacity re-check with this workspace's retrained timing models
        for sch, sd in itertools.product(["vllm", "sarathi"], range(1, 4)):
            G.append(dict(strategy="fcfs", qps=14, n=5000, seed=sd, sched=sch, arrivals="poisson", variant="cap2"))
    elif name == "w5_cap":
        CAP = 7.11
        base = dict(n=8000, pace="live", sched="sarathi", arrivals="poisson", variant="w5_cap")
        for f, sd in itertools.product([0.7, 0.85, 1.0, 1.2, 1.5], range(1, 4)):
            G.append(dict(base, strategy="edf_reject_cap", batch_cap=32, qps=round(f * CAP, 3), load=f, seed=sd))
        for c, f, sd in itertools.product([16, 64], [1.0, 1.2, 1.5], range(1, 4)):
            G.append(dict(base, strategy="edf_reject_cap", batch_cap=c, qps=round(f * CAP, 3), load=f, seed=sd))
        for sd in range(1, 4):   # plain turn-away at 150% for comparison (0.7-1.2 are in w4_arrivals)
            G.append(dict(base, strategy="edf_reject", qps=round(1.5 * CAP, 3), load=1.5, seed=sd))
    elif name == "w4_arrivals":
        CAP = 7.11
        base = dict(n=8000, pace="live", sched="sarathi")
        for arr, s, f, sd in itertools.product(["poisson", "trace_conv", "trace_code"],
                                               ["fcfs", "class", "edf_triage", "edf_reject", "class_reject"],
                                               [0.7, 0.85, 1.0, 1.2], range(1, 4)):
            G.append(dict(base, arrivals=arr, strategy=s, qps=round(f * CAP, 3), load=f, seed=sd, variant="w4_arrivals"))
    elif name == "w3_gpus":   # item 5: two GPUs, shared vs separate (chat GPU + batch GPU)
        CAP1 = 7.11   # one GPU, newer design (from "cap"; re-checked by "cap2")
        base = dict(n=16000, arrivals="poisson", pace="live", sched="sarathi")
        for route, strats in [("shared", ["fcfs", "class", "edf_triage", "edf_reject"]),
                              ("separate", ["fcfs", "edf_reject"])]:
            for s, f, cf, sd in itertools.product(strats, [0.7, 0.85, 1.0, 1.2], [0.5, 0.8, 0.2], range(1, 4)):
                G.append(dict(base, route=route, strategy=s, qps=round(f * 2 * CAP1, 3), load=f, chat_frac=cf,
                              seed=sd, variant="w3_gpus"))
    return G


if __name__ == "__main__":
    name, out = sys.argv[1], sys.argv[2]
    w = int(sys.argv[3]) if len(sys.argv) > 3 else 2
    G = grid(name)
    done = set()
    if os.path.exists(out):
        for line in open(out):
            d = json.loads(line)
            if "error" not in d:
                done.add(d.get("key"))
    todo = [g for g in G if json.dumps(g, sort_keys=True) not in done]
    print(f"{name}: {len(G)} runs, {len(todo)} to do", flush=True)
    from multiprocessing.pool import ThreadPool as Pool
    with Pool(w) as pool, open(out, "a") as f:
        for i, r in enumerate(pool.imap_unordered(sweep.work, todo)):
            f.write(json.dumps(r, default=float) + "\n")
            f.flush()
            print(i, r.get("strategy"), r.get("qps"), round(r.get("wall", 0) or 0, 1), r.get("error", ""), flush=True)
