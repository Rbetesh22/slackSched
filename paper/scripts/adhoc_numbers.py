import sys, os, re, glob, datetime as dt, numpy as np, pandas as pd
# usage: adhoc_numbers.py RAW_DIR... [--vidur-pred vidur_pred.csv]   (run from the repo root)
# RAW_DIR: folders holding the unpacked tarballs (searched recursively). Prints each paper claim next to the value.
# vidur_pred.csv: vidur_hook.py's output (not shipped); without it the step ratios come from r9/real_vs_vidur.csv.
sys.path.insert(0, "realgpu/r9"); import analyze_r9 as a  # noqa: E402
args = sys.argv[1:]; VP = args.pop(args.index("--vidur-pred") + 1) if "--vidur-pred" in args else None
args = [x for x in args if x != "--vidur-pred"]
F = lambda pat: sorted({f for d in args for f in glob.glob(f"{d}/**/{pat}", recursive=True)})
runs = [f for f in F("poisson_*.jsonl") if not f.endswith(".steps.jsonl")]
show = lambda claim, val: print(f"  paper: {claim:42s} recomputed: {val}")
rng = lambda v, f="{:.1f}": f.format(min(v)) + "-" + f.format(max(v))

print("Batch cap, EDF-Reject+Cap at 120%, 1,500 requests (extra tarball)")
cap = [f for f in runs if "/extra/" in f and "edf_reject_cap_L1.2_" in f and "_n1500" in f]
R = []
for f in cap:
    h, d = a.load_rows(f); b = d[d.cls == "batch"]; svc = (b.t_done - b.t_sent).mean()
    R.append(dict(arr=len(b) / d.t_plan.max(), svc=svc, fin=32 / svc, share=100 * a.received_share(f)["recv_share"],
                  slow=(b.t_done - b.t_plan).max()))
R = pd.DataFrame(R)
show("batch arrivals 3.1-3.2 req/s", rng(R.arr) + " req/s (batch requests / last arrival)")
show("mean service 10.6-11.0 s", rng(R.svc) + " s (sent -> done)")
show("32 outstanding finish 2.9-3.0 req/s", rng(R.fin, "{:.2f}") + " req/s (32 / mean service)")
show("engine got 91-94% of offered tokens", rng(R.share) + "% (analyze_r9.received_share)")
show("slowest batch within 74 s", f"{R.slow.max():.0f} s")

print("Long cap run (4,000 requests): held-batch waits and the extrapolation")
h, d = a.load_rows([f for f in runs if "/extra/" in f and "edf_reject_cap_L1.2_s1_n4000" in f][0])
b = d[d.cls == "batch"].assign(hold=lambda x: x.t_sent - x.t_plan, e2e=lambda x: x.t_done - x.t_plan, m=lambda x: (x.t_plan // 60).astype(int))
show("held 33 s median, 56 s max (Tab. long)", f"{b.hold.median():.0f} s, {b.hold.max():.0f} s")
cross = []  # slowest batch request per arrival minute, linear trend, minute it reaches the 120 s deadline
for lo in range(4):
    g = b[b.m >= lo].groupby("m").e2e.max(); k, c = np.polyfit(g.index * 60 + 30, g.values, 1); cross.append((120 - c) / k / 60)
show("first miss at 15-25 min of 120% load", rng(cross) + " min (estimate: per-minute slowest batch, linear trend, fit from min 0-3)")

pat = re.compile(r"(\d\d)-(\d\d) (\d\d):(\d\d):(\d\d) .*Running: (\d+) reqs, Waiting: (\d+) reqs, GPU KV cache usage: ([\d.]+)%")
ts = lambda mo, dd, H, M, S: dt.datetime(2000, mo, dd, H, M, S, tzinfo=dt.timezone.utc).timestamp()  # logs carry no year
E = []
for log in F("vllm*.log"):
    home = os.path.dirname(os.path.dirname(log)); st = []
    for l in open(log):
        if m := pat.search(l):
            st.append((ts(*map(int, m.groups()[:5])), *map(float, m.groups()[5:])))
    st = pd.DataFrame(st, columns=["t", "run", "wait", "kv"]); day = dt.datetime.fromtimestamp(st.t.min(), dt.timezone.utc)
    t0s = {}  # runs without t0_unix in the header (Dec 3 tarball): start times from logs/run.log
    for l in open(f"{home}/logs/run.log") if os.path.exists(f"{home}/logs/run.log") else []:
        if m := re.match(r"(\d\d):(\d\d):(\d\d) run (\S+)", l):
            t0s[os.path.join(home, m.group(4))] = ts(day.month, day.day, *map(int, m.groups()[:3]))
    for f in [f for f in runs if f.startswith(home + "/")]:
        h, d = a.load_rows(f)
        t0 = ts(*(lambda u: (u.month, u.day, u.hour, u.minute, u.second))(dt.datetime.fromtimestamp(h["t0_unix"], dt.timezone.utc))) if "t0_unix" in h else t0s.get(f)
        if t0 is None: continue
        A, D = st[st.t.between(t0, t0 + d.t_plan.max())], st[(st.t > t0 + d.t_plan.max()) & (st.t <= t0 + h["wall_s"])]
        if len(A) > 3:
            E.append(dict(src=os.path.basename(home).replace("slacksched_realgpu_", "").replace("_results", ""), run=os.path.basename(f), load=h["load"], policy=h["policy"], med=A.run.median(),
                          max=A.run.max(), dmax=D.run.max(), kv=A.kv.max(), dkv=D.kv.max()))
E = pd.DataFrame(E); E12 = E[E.load == 1.2]; old = E[E.src == "slack"]
print(f"Engine log (vLLM stats every 10 s): {len(E)} runs, {len(E12)} at 120%")
show("KV <=26% arriving, <=31% drain (Dec 3 runs)", f"{old.kv.max():.1f}%, {old.dkv.max():.1f}% ({len(old)} runs of the Dec 3 tarball)")
show("  same, every run with an engine log", f"{E.kv.max():.1f}%, {E.dkv.max():.1f}% (" + ", ".join(f"{s} {g.kv.max():.0f}/{g.dkv.max():.0f}" for s, g in E.groupby("src")) + ")")
show("<=106 of 128 slots arriving, 120%", f"max {E12['max'].max():.0f}")
show("median 62-81 slots arriving, 120%", rng(E12.med, "{:.0f}") + " (" + rng(E12[~E12.policy.str.endswith("cap")].med, "{:.0f}") + " without the cap)")
show("up to 123 slots in the drain, 120%", f"max {E12.dmax.max():.0f} (" + ", ".join(f"{s} {g.dmax.max():.0f}" for s, g in E12.groupby("src")) + ")")

print("Fifth machine's step logs (every step, 120%)")
S = []
for f in [f for f in F("*.steps.jsonl") if "_L1.2_" in f]:
    s, _ = a.load_steps(f); h, d = a.load_rows(f.replace(".steps", "")); ta = h["t0_unix"] + d.t_plan.max()
    q = s[s.nw0 > 0]
    S.append(dict(med=s[s.t <= ta].nr.median(), max=s[s.t <= ta].nr.max(), dmax=s[s.t > ta].nr.max(), sort=100 * s.ts.sum() * 1000 / s.step_ms.sum(),
                  us=np.polyfit(q.nw0, q.ts * 1e6, 1)[0] if q.ts.max() > 0 else np.nan))
S = pd.DataFrame(S)
show("<=106 slots arriving / median 62-81", f"max {S['max'].max():.0f} / median " + rng(S.med, "{:.0f}") + f" ({len(S)} runs)")
show("up to 123 slots in the drain", f"max {S.dmax.max():.0f}")
show("sort 4-5 us per waiting request", rng(S.us.dropna(), "{:.1f}") + " us (slope, scheduler-class orders only)")
show("sort under 2% of total step time", f"max {S.sort.max():.2f}% (sort time / measured step time)")
if VP:
    st = pd.concat(a.load_steps(f)[0].assign(run=os.path.basename(f)[:-12]) for f in F("*.steps.jsonl") if "_L1.2_" in f)
    m = st[st.step_ms.notna() & (st.pf_tok > 0)].merge(pd.read_csv(VP), on=["run", "i"]).dropna(subset=["vidur_ms"])
    r = (m.step_ms / m.vidur_ms).groupby(pd.cut(m.nd, a.ND_BINS, labels=a.ND_LABELS), observed=True).median()
    note = "pooled median over steps"
else:
    v = pd.read_csv("realgpu/results/r9/real_vs_vidur.csv"); v = v[v.pf_bin.astype(str) != "0"]
    r = v.groupby("nd_bin").apply(lambda x: (x.ratio_med * x.n).sum() / x.n.sum()); note = "r9/real_vs_vidur.csv, step-weighted per-run medians"
show("mixed steps 1.10x at 17-32 decodes", f"{r['17-32']:.3f}x ({note})")
show("mixed steps 1.54x at 97-128 decodes", f"{r['97-128']:.3f}x")

print("Load generator records")
O = []  # requests outstanding at the load generator: sent, not yet finished or cancelled
for f in [f for f in runs if re.search(r"/(runs|extra)/poisson_edf_reject_L", f)]:
    h, d = a.load_rows(f); d = d[d.t_sent.notna()]
    cut = np.maximum(d.t_sent, d.ddl - d.prefill_est)  # cancel time is not logged: a rejected chat goes at the first 50 ms poll past this
    for lab, end in (("lo", d.t_done.fillna(cut)), ("hi", d.t_done.fillna(cut + 0.05))):
        ev = pd.concat([pd.Series(1, d.t_sent.values), pd.Series(-1, end.values)]).sort_index(kind="stable")
        O.append(dict(run=os.path.basename(f), load=h["load"], b=lab, n=ev.groupby(level=0).sum().cumsum().max()))
O = pd.DataFrame(O).pivot_table(index=["run", "load"], columns="b", values="n").reset_index()
show("EDF-Reject never over 112 outstanding", f"max {O.lo.max():.0f}-{O.hi.max():.0f} ({len(O)} EDF-Reject runs of the first and extra tarballs; "
     f"120%: {O[O.load == 1.2].lo.max():.0f}-{O[O.load == 1.2].hi.max():.0f}; range = rejected chats' unlogged cancel time)")
L = []  # send lag: scheduled send (t_plan) to actual send (t_sent); held batch requests of the cap runs left out
for f in runs:
    h, d = a.load_rows(f); d = d[d.t_sent.notna() & ~((h["policy"] == "edf_reject_cap") & (d.cls == "batch"))]
    L.append(dict(src=f.split("slacksched_realgpu_")[-1].split("/")[0], p99=1000 * (d.t_sent - d.t_plan).quantile(0.99), mx=1000 * (d.t_sent - d.t_plan).max(),
                  w13=(d.t_sent - d.t_plan <= 0.013).mean()))
L = pd.DataFrame(L)
show("send lag (no number in main.tex)", f"p99 {rng(L.p99)} ms per run, max {L.mx.max():.0f} ms; {100 * L.w13.min():.1f}% within 13 ms in every run ({len(L)} runs)")
show("  per tarball, max p99 / max", ", ".join(f"{s} {g.p99.max():.1f}/{g.mx.max():.0f}" for s, g in L.groupby("src")) + " ms")

print("Fifth machine's step logs: step time and the one-step scheduling delay (120%)")
W, ST = [], []
for f in [f for f in F("*.steps.jsonl") if "_L1.2_" in f]:
    s, r = a.load_steps(f); h, d = a.load_rows(f.replace(".steps", "")); ST.append(s.assign(run=os.path.basename(f)[:-12]))
    s = s.assign(begin=s.tu.astype(float).shift(1))  # a step begins when the previous step's output comes back
    r = r.dropna(subset=["rid", "s1"]).assign(i=lambda x: x.rid.astype(int)).merge(d[["i", "cls"]], on="i")
    j = pd.merge_asof(r.sort_values("s1"), s[["t", "begin"]].sort_values("t"), left_on="s1", right_on="t", direction="nearest")  # s1 = t of its first step
    W.append(1000 * (j.begin - j.s1)[j.cls == "chat"].median())
show("chat waited median 62-70 ms for its step", rng(W) + f" ms (first scheduled -> previous step's output, {len(W)} runs)")
ST = pd.concat(ST); real = ST[ST.pf_tok > 0].step_ms.median()
if VP:
    m = ST[ST.step_ms.notna() & (ST.pf_tok > 0)].merge(pd.read_csv(VP), on=["run", "i"]); vid = m.vidur_ms.median(); note = "pooled median"
else:
    v = pd.read_csv("realgpu/results/r9/real_vs_vidur.csv"); v = v[v.pf_bin.astype(str) != "0"]
    vid = (v.vidur_ms * v.n).sum() / v.n.sum(); note = "step-weighted cell medians, r9/real_vs_vidur.csv"
show("0.5 s = about 7 real steps, 10 simulated", f"{500 / real:.1f} real ({real:.1f} ms) vs {500 / vid:.1f} Vidur ({vid:.1f} ms, {note}); steps with prompt tokens")
