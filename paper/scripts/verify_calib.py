import json, sys, numpy as np, pandas as pd, glob, os
# usage: verify_calib.py [REPO [R9_ANALYSIS]]  (R9_ANALYSIS: analyze_r9.py --out folder with vidur_pred.csv)
S, A9 = (sys.argv[1:] + [".", "/tmp/ss/r9_analysis"][len(sys.argv) - 1:])[:2]; R=f"{S}/results/final"
L=lambda f: pd.DataFrame([json.loads(l) for l in open(f) if l.strip()])
cap=L(f"{R}/x_calib_cap.jsonl"); c=cap.n/cap.makespan
print("capacity per seed", c.round(3).tolist(), "mean", round(c.mean(),3), "flood TPOT", cap.get("median_tpot_ms_all", pd.Series()).round(1).tolist())
xs=L(f"{R}/x_short.jsonl"); xc=L(f"{R}/x_calib.jsonl")
hw=pd.read_csv(f"{S}/paper/scripts/rescore.csv"); hw=hw[hw.n==1500]
print("x_calib qps at 1.2:", sorted(xc[xc.load==1.2].qps.unique()), "ft_delay values", xc.get("ft_delay_steps").unique().tolist())
old=xs[(xs.n==1500)&(xs.draw_n==2500)]; cal=xc[(xc.n==1500)&xc.ft_delay_steps.isna()]; ft=xc[(xc.n==1500)&(xc.ft_delay_steps==1)]
res={}
for load in (1.0,1.2):
  G={}
  for s in ["fcfs","class","edf","edf_triage","edf_reject","tiers","llf"]:
    h=hw[(hw.policy==s)&(hw.load==load)].set_index("seed").chat_on*100
    g=lambda d,col="chat_ontime_mid": d[(d.strategy==s)&(d.load==load)].set_index("seed")[col]*100
    o,n,f=g(old),g(cal),g(ft); sd=sorted(set(h.index)&set(o.index)&set(n.index)&set(f.index))
    G[s]=dict(hw=h[sd].mean(),old=o[sd].mean(),cal=n[sd].mean(),ft=f[sd].mean(),go=(o[sd]-h[sd]).mean(),gc=(n[sd]-h[sd]).mean(),gf=(f[sd]-h[sd]).mean(),
      rej_hw=hw[(hw.policy==s)&(hw.load==load)].chat_rej.mean()*100, rej_cal=g(cal,"chat_rejected_mid")[sd].mean(), tpot_cal=(g(cal,"median_tpot_ms_mid")[sd]/100).mean(), tpot_hw=hw[(hw.policy==s)&(hw.load==load)].tpot_med_mid.mean(), n=len(sd))
  T=pd.DataFrame(G).T; print(load); print(T.round(1).to_string())
  six=T.drop("fcfs"); print(" mean6 gap old/cal/ft", six.go.mean().round(1), six.gc.mean().round(1), six.gf.mean().round(1), " gf range", six.gf.min().round(1), six.gf.max().round(1))
# fit R2
d=pd.read_csv(f"{A9}/steps_for_vidur.csv").merge(pd.read_csv(f"{A9}/vidur_pred.csv"),on=["run","i"]).dropna(subset=["vidur_ms","step_ms"]).assign(haspf=lambda x:(x.pf_tok>0).astype(int)); print("steps", len(d), "runs", d.run.nunique(), sorted(d.run.unique())[:5])
f=d[d.step_ms/d.vidur_ms<=3]; print("dropped", len(d)-len(f), "engine-time share", round(1-f.step_ms.sum()/d.step_ms.sum(),4))
m=f.haspf==1
A=np.column_stack([np.ones(m.sum()),f.vidur_ms[m],f.nd[m]]); bm=np.linalg.lstsq(A,f.step_ms[m],rcond=None)[0]
B=np.column_stack([np.ones((~m).sum()),f.vidur_ms[~m]]); bd=np.linalg.lstsq(B,f.step_ms[~m],rcond=None)[0]
p=np.where(m, np.column_stack([np.ones(len(f)),f.vidur_ms,f.nd])@bm, np.column_stack([np.ones(len(f)),f.vidur_ms])@bd)
y=f.step_ms.values; r2=1-((y-p)**2).sum()/((y-y.mean())**2).sum(); r2v=1-((y-f.vidur_ms)**2).sum()/((y-y.mean())**2).sum()
print("mixed coef", bm.round(3), "dec coef", bd.round(3), "R2", round(r2,3), "raw vidur R2", round(r2v,3))
