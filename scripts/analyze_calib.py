"""x_calib vs x_short vs hardware. usage: analyze_calib.py <repo> <rescore.csv> <long_runs.csv> <x_short_rerun.jsonl>"""
import json, sys, numpy as np, pandas as pd
repo, resc, longf, rerun = sys.argv[1:5]
L = lambda f: pd.DataFrame([json.loads(l) for l in open(f) if l.strip()])
xs, xc = L(f"{repo}/results/final/x_short.jsonl"), L(f"{repo}/results/final/x_calib.jsonl")
NAME = dict(fcfs="FCFS", **{"class": "Class-Priority"}, edf="EDF", edf_triage="EDF-Triage", edf_reject="EDF-Reject", tiers="Tiers", llf="LLF")
out = []
P = lambda *a: out.append(" ".join(str(x) for x in a))

# determinism: rerun of x_short with the new code, every old key equal
rr = L(rerun); old = {r["key"]: r for r in map(dict, xs.to_dict("records"))}
nd, nk, tot = 0, 0, 0
for r in rr.to_dict("records"):
    o = old[r["key"]]; tot += 1
    bad = [k for k in o if k not in ("key", "wall", "out_dir") and not (o[k] == r.get(k) or (isinstance(o[k], float) and np.isnan(o[k]) and np.isnan(r.get(k))))]
    nd += bool(bad); nk += len(bad)
P(f"## Determinism\nx_short rerun with the new slacksim.py (option off): {tot} runs, {nd} with any old key different ({nk} values).")

cap = L(f"{repo}/results/final/x_calib_cap.jsonl")
c = cap.n / cap.makespan
P(f"\n## Capacity (FCFS flood, qps 14, n 5000)\ncalibrated: {', '.join(f'{x:.3f}' for x in c)} -> mean {c.mean():.3f} req/s (raw Vidur 7.11; hardware 5.05). median TPOT in the flood {cap.median_tpot_ms_all.median():.1f} ms")

hw = pd.read_csv(resc); hw = hw[hw.n == 1500]
sim_old = xs[(xs.n == 1500) & (xs.draw_n == 2500)]
sim_new = xc[(xc.n == 1500) & (xc.ft_delay_steps.isna())]
sim_ft = xc[(xc.n == 1500) & (xc.ft_delay_steps == 1)]
rows = []
for load in [1.0, 1.2]:
    for s in NAME:
        h = hw[(hw.policy == s) & (hw.load == load)].set_index("seed")
        def g(df, col):
            return df[(df.strategy == s) & (df.load == load)].set_index("seed")[col]
        o, n = g(sim_old, "chat_ontime_mid"), g(sim_new, "chat_ontime_mid")
        f = g(sim_ft, "chat_ontime_mid")
        seeds = sorted(set(h.index) & set(o.index) & set(n.index))
        go = (o[seeds] - h.chat_on[seeds]) * 100; gn = (n[seeds] - h.chat_on[seeds]) * 100
        gf = (f[seeds] - h.chat_on[seeds]) * 100 if len(f) else pd.Series([np.nan])
        rows.append(dict(load=load, policy=NAME[s], hw=h.chat_on[seeds].mean() * 100, sim_old=o[seeds].mean() * 100,
                         sim_cal=n[seeds].mean() * 100, sim_cal_ft=f[seeds].mean() * 100 if len(f) else np.nan,
                         gap_old=go.mean(), gap_cal=gn.mean(), gap_cal_ft=gf.mean(),
                         gap_cal_by_seed="/".join(f"{x:+.0f}" for x in gn),
                         closed=(1 - gn.mean() / go.mean()) * 100 if abs(go.mean()) > 3 else np.nan,
                         closed_ft=(1 - gf.mean() / go.mean()) * 100 if abs(go.mean()) > 3 else np.nan,
                         rej_hw=h.chat_rej[seeds].mean() * 100, rej_old=g(sim_old, "chat_rejected_mid")[seeds].mean() * 100,
                         rej_cal=g(sim_new, "chat_rejected_mid")[seeds].mean() * 100,
                         tpot_hw=h.tpot_med_mid[seeds].mean(), tpot_cal=g(sim_new, "median_tpot_ms_mid")[seeds].mean(),
                         batch_hw=h.batch_on[seeds].mean() * 100, batch_cal=g(sim_new, "batch_ontime_mid")[seeds].mean() * 100,
                         wait_cal=g(sim_new, "chat_wait_med_ms_mid")[seeds].mean(), s2ft_cal=g(sim_new, "chat_sched_to_ft_med_ms_mid")[seeds].mean(),
                         seeds=len(seeds)))
t = pd.DataFrame(rows)
pd.set_option("display.width", 250)
P("\n## Chats on time (middle 60%, %), n = 1,500 hw draw, mean of seeds; gaps = sim - hardware, paired by seed")
P(t[["load", "policy", "seeds", "hw", "sim_old", "sim_cal", "sim_cal_ft", "gap_old", "gap_cal", "gap_cal_by_seed", "gap_cal_ft", "closed", "closed_ft"]].round(1).to_string(index=False))
P("\n## Chats rejected (%), median TPOT (ms), batch on time (%), calibrated-sim chat waits (ms)")
P(t[["load", "policy", "rej_hw", "rej_old", "rej_cal", "tpot_hw", "tpot_cal", "batch_hw", "batch_cal", "wait_cal", "s2ft_cal"]].round(1).to_string(index=False))
ov = t[(t.load == 1.2) & (t.policy != "FCFS")]
P(f"\n120%, six non-FCFS policies: mean gap old {ov.gap_old.mean():+.1f}, calibrated {ov.gap_cal.mean():+.1f}, calibrated + 1-step first token {ov.gap_cal_ft.mean():+.1f} points; "
  f"share closed {100*(1-ov.gap_cal.mean()/ov.gap_old.mean()):.0f}% / {100*(1-ov.gap_cal_ft.mean()/ov.gap_old.mean()):.0f}%")
ov = t[(t.load == 1.0) & (t.policy != "FCFS")]
P(f"100%, six non-FCFS policies: mean gap old {ov.gap_old.mean():+.1f}, calibrated {ov.gap_cal.mean():+.1f}, + 1-step first token {ov.gap_cal_ft.mean():+.1f}")

# old sim tpot (x_short has no tpot key): from rerun file
ro = rr[(rr.n == 1500) & (rr.draw_n == 2500)]
P("\nuncalibrated sim median TPOT (ms, middle 60%, x_short rerun):", ro.groupby(["strategy", "load"]).median_tpot_ms_mid.mean().round(1).to_dict())
P("uncalibrated sim chat wait / scheduled->first token (ms):", ro[ro.load == 1.2].groupby("strategy")[["chat_wait_med_ms_mid", "chat_sched_to_ft_med_ms_mid"]].mean().round(0).to_dict("index"))

lg = pd.read_csv(longf).set_index("policy")
P("\n## n = 4,000 at 120%, seed 1 (hardware long runs: in-server EDF = 'slack_edf')")
for s, hs in [("edf", "slack_edf"), ("edf_triage", "edf_triage")]:
    o = xs[(xs.n == 4000) & (xs.draw_n.isna()) & (xs.strategy == s) & (xs.load == 1.2) & (xs.seed == 1)].iloc[0]
    n = xc[(xc.n == 4000) & (xc.strategy == s) & xc.ft_delay_steps.isna()].iloc[0]
    nf = xc[(xc.n == 4000) & (xc.strategy == s) & (xc.ft_delay_steps == 1)].iloc[0]
    h = lg.loc[hs]
    P(f"{NAME[s]:11s} chat on time mid / first third / last third: hw {h.chat_ontime_mid*100:.0f}/{h.chat_ontime_first3rd*100:.0f}/{h.chat_ontime_last3rd*100:.0f}; "
      f"sim old {o.chat_ontime_mid*100:.0f}/{o.chat_ontime_first3rd*100:.0f}/{o.chat_ontime_last3rd*100:.0f}; "
      f"sim calibrated {n.chat_ontime_mid*100:.0f}/{n.chat_ontime_first3rd*100:.0f}/{n.chat_ontime_last3rd*100:.0f}; "
      f"+1-step first token {nf.chat_ontime_mid*100:.0f}/{nf.chat_ontime_first3rd*100:.0f}/{nf.chat_ontime_last3rd*100:.0f}; "
      f"batch last third hw {h.batch_ontime_last3rd*100:.0f} cal {n.batch_ontime_last3rd*100:.0f}; TPOT hw {h.median_tpot_ms:.1f} cal {n.median_tpot_ms_mid:.1f}")
print("\n".join(out))
t.to_csv(sys.argv[5] if len(sys.argv) > 5 else "/dev/null", index=False)
