"""Extra r10 metrics: fully on time, thirds, and cross-machine matched-vs-no-cap. usage (repo root): extra.py [R10DIR [OLD_RESCORE_ALL]]"""
import json, sys, glob, os, math
import numpy as np, pandas as pd
from scipy import stats
res, old = (sys.argv[1:] + ["/tmp/ss/r10/r10_results", "/tmp/ss/rescore_all.csv"][len(sys.argv) - 1:])[:2]
def sc(f):
    L = [json.loads(l) for l in open(f)]; h, r = L[0], pd.DataFrame(L[1:])
    ok = (r.t_done.notna() & r.error.isna() & ~r.rejected.astype(bool)).values
    ttft = np.where(r.t_first.notna(), r.t_first - r.t_plan, np.inf)
    tpot = np.where(ok & (r.ntok > 1).values, (r.t_done - r.t_first) / (r.ntok - 1).clip(lower=1), np.inf)
    slo = (r.ddl - r.t_plan).values; chat = (r.cls == "chat").values
    lo, hi = np.quantile(r.t_plan, [0.2, 0.8]); mid = ((r.t_plan >= lo) & (r.t_plan <= hi)).values
    t1, t2 = np.quantile(r.t_plan, [1/3, 2/3])
    c_on = ok & (ttft <= slo)
    return dict(src=os.path.basename(os.path.dirname(f)), policy=h["policy"], seed=h["seed"],
                full=(c_on & (tpot <= 0.05))[chat & mid].mean(), first=c_on[chat & (r.t_plan <= t1).values].mean(),
                last=c_on[chat & (r.t_plan >= t2).values].mean(), chat=c_on[chat & mid].mean(),
                le2x=(ok & (ttft <= 2 * slo))[chat & mid].mean())
df = pd.DataFrame([sc(f) for f in sorted(glob.glob(res + "/*/poisson_*.jsonl")) if "steps" not in f])
def ci(d):
    d = np.asarray(d) * 100; m = d.mean(); h = stats.t.ppf(0.975, len(d)-1) * d.std(ddof=1) / math.sqrt(len(d))
    return f"diffs {np.round(d,1)} mean {m:.2f} CI {m-h:+.2f} to {m+h:+.2f}"
g = lambda s, p: df[(df.src == s) & (df.policy == p)].sort_values("seed").reset_index(drop=True)
tri, late, cap, mat = g("pairs","edf_triage"), g("pairs","edf_late"), g("matched","edf_reject_cap"), g("matched","edf_reject")
for c in ["first", "last", "le2x"]: print("Tri-Late", c, ci(tri[c] - late[c]))
print("Late 1st/last means", late["first"].mean().round(3), late["last"].mean().round(3), "Tri", tri["first"].mean().round(3), tri["last"].mean().round(3))
for c in ["full", "le2x"]: print("Cap-matched", c, ci(cap[c] - mat[c]), "cap mean", cap[c].mean().round(3), "mat mean", mat[c].mean().round(3))
o = pd.read_csv(old); nc = o[(o.policy == "edf_reject") & (o.load == 1.2) & (o.n == 1500) & (o.src == "slacksched_realgpu_results")].sort_values("seed")
print(nc[["seed", "file", "chat_on", "chat_full_mid"]].to_string())
m3 = mat[mat.seed <= 3].set_index("seed"); n3 = nc.set_index("seed")
print("r10 matched - old no-cap (s1-3) chat", ci(m3.chat - n3.chat_on))
oc = o[(o.policy == "edf_reject_cap") & (o.load == 1.2) & (o.n == 1500)].sort_values("seed")
print(oc[["seed", "src", "chat_on", "chat_full_mid"]].to_string())
c3 = cap[cap.seed <= 3].set_index("seed")
print("r10 cap - old no-cap (s1-3)", ci(c3.chat - n3.chat_on))
print("old cap - old nocap", ci(oc.set_index("seed").chat_on - n3.chat_on))
print(df.round(3).to_string())
