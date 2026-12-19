"""Regenerate rescore.csv from raw real-GPU jsonl. usage: rescore.py RAWDIR OUT.csv"""
import json, sys, glob, os
import numpy as np, pandas as pd
raw, out = sys.argv[1], sys.argv[2]
files = [f for f in glob.glob(os.path.join(raw, "**", "poisson_*.jsonl"), recursive=True)]
rows_out = []
for f in sorted(files):
    L = [json.loads(l) for l in open(f)]
    h, r = L[0], pd.DataFrame(L[1:])
    r = r.sort_values("t_plan").reset_index(drop=True)
    ok = (r.t_done.notna() & r.error.isna() & ~r.rejected).values
    ttft = np.where(r.t_first.notna(), r.t_first - r.t_plan, np.inf)
    e2e = np.where(ok, r.t_done - r.t_plan, np.inf)
    tpot = np.where(ok & (r.ntok > 1).values, (r.t_done - r.t_first) / (r.ntok - 1).clip(lower=1), np.inf)
    slo = (r.ddl - r.t_plan).values
    chat = (r.cls == "chat").values
    lo, hi = np.quantile(r.t_plan, [0.2, 0.8]); mid = ((r.t_plan >= lo) & (r.t_plan <= hi)).values
    c_on = ok & (ttft <= slo); b_on = ok & (e2e <= slo); full = c_on & (tpot <= 0.05)
    m = lambda x, s: float(np.mean(x[s])) if s.any() else float("nan")
    first = np.zeros(len(r), bool); first[:1000] = True
    last = np.zeros(len(r), bool); last[-1000:] = True
    sc = chat & mid & ok
    rows_out.append(dict(
        policy=h["policy"], load=h["load"], seed=h["seed"], n=h["n"], src=f.split("/raw/")[1].split("/")[0], file=os.path.basename(f),
        chat_on=m(c_on, chat & mid), chat_full=m(full, chat), chat_full_mid=m(full, chat & mid),
        batch_on=m(b_on, ~chat & mid), chat_rej=m(r.rejected.values, chat & mid),
        chat_le2x=m(ok & (ttft <= 2 * slo), chat & mid),
        p99=float(np.quantile(ttft[sc], 0.99)) if sc.any() else float("nan"),
        tpot_med_all=float(np.median(tpot[ok & np.isfinite(tpot)]) * 1000),
        tpot_med_mid=float(np.median(tpot[ok & mid & np.isfinite(tpot)]) * 1000),
        errors=int(r.error.notna().sum()),
        chat_on_all=m(c_on, chat), chat_on_first1k=m(c_on, chat & first), chat_on_last1k=m(c_on, chat & last),
        batch_on_all=m(b_on, ~chat)))
df = pd.DataFrame(rows_out)
df.to_csv(out.replace(".csv", "_all.csv"), index=False)
d = df[df.n == 1500]
# the later rerun of EDF-Reject 120% seed 1 is dropped; the paper uses the first
d = d[~((d.policy == "edf_reject") & (d.load == 1.2) & (d.seed == 1) & (d.src == "slacksched_realgpu_extra"))]
d.to_csv(out, index=False)
print(len(df), len(d))
print(d.groupby(["policy", "load"])[["chat_on", "chat_full", "batch_on", "chat_le2x", "chat_on_first1k"]].mean().round(3).to_string())
