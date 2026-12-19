"""Per-seed paired differences for the key comparisons. usage: paired.py SCRATCH"""
import json, sys, os, numpy as np, pandas as pd
S = sys.argv[1]
T = 4.303  # t_{0.975, df=2}
rows = []
for f in ["w1_main", "w2_reject"]:
    for l in open(os.path.join(S, "pack/slackSched-main/results/final", f + ".jsonl")):
        d = json.loads(l)
        if d["sched"] == "sarathi" and d["arrivals"] == "poisson" and d["load"] in (1.0, 1.2, 1.5):
            rows.append(dict(policy=d["strategy"], load=d["load"], seed=d["seed"],
                             chat_on=d["chat_ontime_mid"], batch_on=d["batch_ontime_mid"],
                             chat_full=d["chat_ontime_tpot"]))
sim = pd.DataFrame(rows)
hw = pd.read_csv(os.path.join(S, "work/rescore.csv"))
hw = hw[hw.load.isin([1.0, 1.2])].copy(); hw["chat_full"] = hw["chat_full_mid"]  # paper tab:realx uses middle 60%

def means(df, name):
    m = df.groupby(["policy", "load"])[[c for c in ["chat_on", "batch_on", "chat_full"] if c in df]].agg(["mean", "std", "min", "max"])
    print(f"== {name} per-policy means (x100)"); print((m * 100).round(1).to_string()); print()

means(sim, "sim"); means(hw, "hw")

def paired(df, a, b, load, metric):
    x = df[(df.policy == a) & (df.load == load)].set_index("seed")[metric]
    y = df[(df.policy == b) & (df.load == load)].set_index("seed")[metric]
    d = ((x - y).dropna() * 100).sort_index()
    assert len(d) == 3, (a, b, load, metric, d)
    m, sd = d.mean(), d.std(ddof=1)
    return dict(A=a, B=b, load=load, metric=metric, A_mean=x.mean() * 100, B_mean=y.mean() * 100,
                d1=d.iloc[0], d2=d.iloc[1], d3=d.iloc[2], mean=m, sd=sd, min=d.min(), max=d.max(),
                lo=m - T * sd / np.sqrt(3), hi=m + T * sd / np.sqrt(3),
                same_sign=bool((d > 0).all() or (d < 0).all()))

out = []
for L in (1.0, 1.2, 1.5):
    for a, b in [("edf_triage", "tiers"), ("edf_triage", "llf"), ("tiers", "llf"), ("edf_reject", "edf_triage")]:
        for met in ("chat_on", "batch_on", "chat_full"):
            out.append(dict(setting="sim", **paired(sim, a, b, L, met)))
for L in (1.0, 1.2):
    for a, b in [("edf_reject", "edf_triage"), ("tiers", "class"), ("edf_reject_cap", "edf_reject"),
                 ("edf_triage", "class"), ("edf", "class"), ("tiers", "edf"), ("edf_triage", "tiers"), ("llf", "class"), ("edf_triage", "edf"), ("llf", "edf"), ("edf_reject", "edf"), ("edf_reject", "class"), ("class", "fcfs"), ("edf", "fcfs"), ("edf_reject_cap", "class"), ("edf_reject_cap", "edf_triage")]:
        for met in ("chat_on", "batch_on", "chat_full"):
            out.append(dict(setting="hw", **paired(hw, a, b, L, met)))
R = pd.DataFrame(out)
pd.set_option("display.width", 250)
print(R.round(2).to_string())
R.to_csv(os.path.join(S, "r7/paired/paired.csv"), index=False)
