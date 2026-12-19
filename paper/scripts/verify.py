# independent rescoring of new and old real runs + every derived number used in the paper
import json, glob, os, sys, math
import numpy as np, pandas as pd
NEW, OLD = sys.argv[1:3] if len(sys.argv) > 2 else ("/tmp/ss/r9/r9_results", "/tmp/ss/raw")   # unpacked r9 tarball, the other four
def load(p):
    L = [json.loads(l) for l in open(p)]
    return L[0], pd.DataFrame(L[1:])
def sc(p):
    h, d = load(p)
    lo, hi = np.quantile(d.t_plan, [0.2, 0.8]); mid = (d.t_plan >= lo) & (d.t_plan <= hi)
    ok = d.error.isna() & ~d.rejected.astype(bool)
    chat_on = ok & (d.t_first <= d.ddl)
    bat_on = ok & (d.t_done <= d.ddl)
    c, b = d.cls == "chat", d.cls == "batch"
    q1, q2 = np.quantile(d.t_plan, [1/3, 2/3]); t1 = d.t_plan <= q1; t3 = d.t_plan >= q2
    r = dict(policy=h["policy"], load=h["load"], seed=h["seed"], n=h["n"],
             chat=chat_on[mid & c].mean(), batch=bat_on[mid & b].mean(), rej=d.rejected[mid & c].astype(bool).mean(),
             c1=chat_on[t1 & c].mean(), c3=chat_on[t3 & c].mean(), b1=bat_on[t1 & b].mean(), b3=bat_on[t3 & b].mean(),
             err=int(d.error.notna().sum()))
    return r
def collect(pat):
    return pd.DataFrame([dict(sc(p), src=next((x for x in p.split('/') if x.startswith('slacksched_realgpu')), p.split('/')[-2]), f=os.path.basename(p))
                         for p in sorted(glob.glob(pat, recursive=True)) if not p.endswith("steps.jsonl")])
new = collect(f"{NEW}/*/poisson_*.jsonl")
old = collect(f"{OLD}/**/poisson_*.jsonl")
old = old[~old.f.str.contains("cap_s")]
pd.set_option("display.width", 250)
print(new.round(3).to_string())
def g(df, pol, load, n=1500, src=None):
    m = (df.policy == pol) & ((df.load - load).abs() < 1e-6) & (df.n == n)
    if src: m &= df.src.str.contains(src)
    return df[m].drop_duplicates("seed").set_index("seed").sort_index()
print("\nold srcs", old.src.unique())
def pair(a, b, col, lab):
    s = sorted(set(a.index) & set(b.index)); d = np.array([(a.loc[i, col] - b.loc[i, col]) * 100 for i in s])
    m = d.mean(); h = 4.303 * d.std(ddof=1) / math.sqrt(3) if len(d) == 3 else float('nan')
    print(f"{lab:55s} {col:6s} seeds {s} diffs {np.round(d,1)} mean {m:.1f} CI {m-h:.1f},{m+h:.1f}")
# 1 machine checks
print("\n== 1 machine checks (new seed-1 repeat vs earlier)")
for pol, src in [("edf_reject","realgpu_results"),("edf_reject","extra"),("class","realgpu_results"),("edf_reject_cap","extra"),("edf_triage","slack")]:
    a = new[(new.policy==pol)&((new.load-1.2).abs()<1e-6)&(new.seed==1)&(new.n==1500)]
    b = g(old,pol,1.2,src=src)
    print(pol, src, a.chat.round(4).tolist(), "old", round(b.loc[1,"chat"],4), "diff pts", np.round((a.chat.values-b.loc[1,'chat'])*100,1))
# 3 matched
print("\n== 3 matched-load")
mt = new[(new.f.str.contains("edf_reject_L1.1|edf_reject_L1.0"))].set_index("seed").sort_index()
print(mt[["load","chat","batch","rej"]].round(3))
cap_old = g(old,"edf_reject_cap",1.2,src="extra"); rej_first = g(old,"edf_reject",1.2,src="realgpu_results")
print("cap old", cap_old[["chat","batch","rej"]].round(3).to_dict()); 
pair(cap_old, mt, "chat", "cap(old,2nd machine) - matched no-cap(new)")
pair(cap_old, rej_first, "chat", "cap(old) - no-cap 120%(first)")
pair(mt, rej_first, "chat", "matched(new) - no-cap 120% (first)")
capnew = new[(new.policy=="edf_reject_cap")].iloc[0]
print("same machine cap-new - matched s1", round((capnew.chat - mt.loc[1,"chat"])*100,1))
print("means: matched", mt.chat.mean().round(3), "cap_old", cap_old.chat.mean().round(3), "rej_first", rej_first.chat.mean().round(3), "rej120 rej", rej_first.rej.mean().round(3), "matched rej", mt.rej.mean().round(3), "cap rej", cap_old.rej.mean().round(3))
print("matched loads", mt.load.tolist(), "batch", mt.batch.tolist())
# 4 late
print("\n== 4 EDF-Late")
late = g(new,"edf_late",1.2); tri = g(old,"edf_triage",1.2)
print("tri srcs", tri.src.tolist())
print("late", late[["chat","batch","c1","c3"]].round(3).to_dict('list'), "mean", late.chat.mean().round(4), "batch min", late.batch.min())
print("tri ", tri[["chat","batch","c1","c3"]].round(3).to_dict('list'), "mean", tri.chat.mean().round(4))
for c in ["chat","c1","c3","batch"]: pair(tri, late, c, "triage(old) - late(new)")
trin = new[(new.policy=="edf_triage")&(new.n==1500)].iloc[0]
print("same machine s1 triage-late chat", round((trin.chat-late.loc[1,'chat'])*100,1), "last3", round((trin.c3-late.loc[1,'c3'])*100,1))
# 5 long
print("\n== 5 long")
print(new[new.n==4000][["policy","chat","batch","rej","c1","c3","b1","b3"]].round(3))
print(old[old.n==4000][["policy","src","chat","batch","rej","c1","c3","b1","b3"]].round(3))
