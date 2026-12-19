import json, csv, sys, statistics as st
S = sys.argv[1]
rows = [json.loads(l) for l in open(f"{S}/pack/slackSched-main/results/final/x_short.jsonl")]
main = []
for f in ("w1_main.jsonl", "w2_reject.jsonl"):
    for l in open(f"{S}/pack/slackSched-main/results/final/{f}"):
        main.append(json.loads(l))
hw = list(csv.DictReader(open(f"{S}/work/rescore.csv")))
hwall = list(csv.DictReader(open(f"{S}/work/rescore_all.csv")))
pols = ["fcfs", "class", "edf", "tiers", "llf", "edf_triage", "edf_reject"]
def sim(pol, load, n, draw, field):
    v = [r[field] for r in rows if r["strategy"] == pol and r["load"] == load and r["n"] == n and r.get("draw_n") == draw]
    return v
def m(v): return 100 * st.mean(v) if v else float("nan")
def rng(v): return 100 * (max(v) - min(v)) if v else float("nan")
def hwv(pol, load, field, n="1500", tab=hw):
    return [float(r[field]) for r in tab if r["policy"] == pol and abs(float(r["load"]) - load) < 1e-9 and r["n"] == n]
def w1(pol, load, field):
    return [r[field] for r in main if r["strategy"] == pol and r["load"] == load and r["n"] == 8000 and r.get("sched") == "sarathi" and r.get("arrivals") == "poisson" and r.get("seed") in (1, 2, 3) and not r.get("batch_cap")]
print("pol load | simHW1500mid (rng) | hw mid (rng) | gap | simPre1500mid | sim8000mid | simHW1500 first1k | hw first1k | simHW batch_mid")
for load in (1.0, 1.2):
    for p in pols:
        a = sim(p, load, 1500, 2500, "chat_ontime_mid"); b = hwv(p, load, "chat_on")
        c = sim(p, load, 1500, 8000, "chat_ontime_mid"); d = w1(p, load, "chat_ontime_mid")
        e = sim(p, load, 1500, 2500, "chat_ontime_first1k"); f = hwv(p, load, "chat_on_first1k")
        g = sim(p, load, 1500, 2500, "batch_ontime_mid")
        print(f"{p:11s} {load} | {m(a):5.1f} ({rng(a):4.1f}) | {m(b):5.1f} ({rng(b):4.1f}) n={len(b)} | {m(a)-m(b):5.1f} | {m(c):5.1f} | {m(d):5.1f} (k={len(d)}) | {m(e):5.1f} | {m(f):5.1f} | {m(g):5.1f}")
print("\n4000-request runs at 120% (hw draw), sim 3-seed mean and seed 1; hw seed 1")
for p in pols:
    out = []
    for fld in ("chat_ontime_mid", "chat_ontime_first1k", "chat_ontime_last1k", "chat_ontime_first3rd", "chat_ontime_last3rd", "batch_ontime_mid", "batch_ontime_last3rd"):
        v = sim(p, 1.2, 4000, None, fld)
        s1 = [r[fld] for r in rows if r["strategy"] == p and r["load"] == 1.2 and r["n"] == 4000 and r.get("draw_n") is None and r["seed"] == 1]
        out.append(f"{fld.replace('chat_ontime_','c.').replace('batch_ontime_','b.')}={m(v):.1f}[s1 {100*s1[0]:.1f}, rng {rng(v):.1f}]")
    print(p, " ".join(out))
    pre = [m(sim(p, 1.2, 4000, 8000, f)) for f in ("chat_ontime_first1k", "chat_ontime_last1k")]
    print("   pre8000 n4000 first1k/last1k", [round(x, 1) for x in pre])
for p in ("class", "edf_reject", "edf_reject_cap"):
    r = [x for x in hwall if x["policy"] == p and x["n"] == "4000"][0]
    print("HW4000", p, "mid", round(100*float(r["chat_on"]),1), "first1k", round(100*float(r["chat_on_first1k"]),1), "last1k", round(100*float(r["chat_on_last1k"]),1), "batch_all", round(100*float(r["batch_on_all"]),1))
# per seed 1500 hw draw at 1.2
print("\nper-seed sim hw-draw 1500 mid at 1.2 / hw")
for p in pols:
    print(p, [round(100*r["chat_ontime_mid"],1) for r in sorted([r for r in rows if r["strategy"]==p and r["load"]==1.2 and r["n"]==1500 and r.get("draw_n")==2500], key=lambda r:r["seed"])],
          [round(100*float(r["chat_on"]),1) for r in sorted([r for r in hw if r["policy"]==p and abs(float(r["load"])-1.2)<1e-9 and r["n"]=="1500"], key=lambda r:int(r["seed"]))])
