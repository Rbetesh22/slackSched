"""Independent rescoring of r10 per-request jsonl. usage (repo root): myscore.py [RESULTS_DIR [PRED_JSON]]"""
import json, sys, glob, os, math
import numpy as np, pandas as pd
from scipy import stats
res, predp = (sys.argv[1:] + ["/tmp/ss/r10/r10_results", "results/final/pred150_20261217T055016Z.json"][len(sys.argv) - 1:])[:2]
def score(f):
    L = [json.loads(l) for l in open(f)]
    h, r = L[0], pd.DataFrame(L[1:])
    ok = (r.t_done.notna() & r.error.isna() & ~r.rejected.astype(bool)).values
    ttft = np.where(r.t_first.notna(), r.t_first - r.t_plan, np.inf)
    e2e = np.where(ok, r.t_done - r.t_plan, np.inf)
    tpot = np.where(ok & (r.ntok > 1).values, (r.t_done - r.t_first) / (r.ntok - 1).clip(lower=1), np.inf)
    slo = (r.ddl - r.t_plan).values; chat = (r.cls == "chat").values
    lo, hi = np.quantile(r.t_plan, [0.2, 0.8]); mid = ((r.t_plan >= lo) & (r.t_plan <= hi)).values
    c_on = ok & (ttft <= slo); b_on = ok & (e2e <= slo)
    tok = (r.P + r.D).values
    sent = (r.t_sent.notna() & (r.t_sent >= lo) & (r.t_sent <= hi)).values
    return dict(src=os.path.basename(os.path.dirname(f)), policy=h["policy"], load=h["load"], seed=h["seed"], n=len(r),
                chat=c_on[chat & mid].mean(), batch=b_on[~chat & mid].mean(), rej=r.rejected.values[chat & mid].mean(),
                tpot=np.median(tpot[ok & np.isfinite(tpot)]) * 1000, errors=int(r.error.notna().sum()),
                recv_share=tok[sent].sum() / tok[mid].sum(), recv_tok_s=tok[sent].sum() / (hi - lo))
df = pd.DataFrame([score(f) for f in sorted(glob.glob(res + "/*/poisson_*.jsonl")) if "steps" not in f])
pd.set_option("display.width", 220)
print(df.round(4).to_string(index=False))
def paired(a, b, col, lab):
    d = (a[col].values - b[col].values) * 100
    m = d.mean(); h = stats.t.ppf(0.975, len(d) - 1) * d.std(ddof=1) / math.sqrt(len(d))
    print(f"{lab} {col}: diffs {np.round(d,1)} mean {m:.2f} CI {m-h:+.2f} to {m+h:+.2f}; t={m/(d.std(ddof=1)/math.sqrt(len(d))):.2f} p={2*stats.t.sf(abs(m/(d.std(ddof=1)/math.sqrt(len(d)))), len(d)-1):.3f}")
g = lambda s, p: df[(df.src == s) & (df.policy == p)].sort_values("seed").reset_index(drop=True)
tri, late = g("pairs", "edf_triage"), g("pairs", "edf_late")
for c in ["chat", "batch"]: paired(tri, late, c, "Triage-Late")
print("triage mean", tri.chat.mean().round(4), "late mean", late.chat.mean().round(4))
cap, mat = g("matched", "edf_reject_cap"), g("matched", "edf_reject")
for c in ["chat", "batch", "rej"]: paired(cap, mat, c, "Cap-matched")
print("cap mean", cap.chat.mean().round(4), "matched mean", mat.chat.mean().round(4), "cap batch", cap.batch.values)
print("matched loads", mat.load.values, "cap recv_share", cap.recv_share.round(4).values)
print("tok ratio matched/cap", (mat.recv_tok_s / cap.recv_tok_s).round(4).values)
print("cap rej", cap.rej.round(3).values, "mat rej", mat.rej.round(3).values)
p = json.load(open(predp)); print("pred written", p["written_utc"])
for row in p["rows"]:
    if row["load"] == 1.5: print({k: row[k] for k in ["strategy", "ft_delay_steps", "chat_ontime_mid", "batch_ontime_mid", "chat_rejected_mid", "median_tpot_ms_mid"]})
print(df[df.src == "pred150"].round(4).to_string(index=False))
