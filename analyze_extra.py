"""Tables for the experiment pack (EXPERIMENTS.md), shaped like the paper's tables.

Reads results/final/x_*.jsonl (whatever exists; missing grids are skipped) and prints markdown:
mean ± SD over seeds, in percent, middle 60% of arrivals unless a column says otherwise.

usage: python3 analyze_extra.py [results_dir=results/final] [out.md=<results_dir>/extra_summary.md]
"""
import json
import math
import os
import sys
import warnings

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
warnings.filterwarnings("ignore", category=RuntimeWarning)   # SD of columns holding inf (rejected chats)
NAMES = {"fcfs": "FCFS", "class": "Class-Priority", "sjf": "SJF", "edf": "EDF", "edf_triage": "EDF-Triage",
         "tiers": "SlackSched-Tiers", "llf": "SlackSched-LLF", "class_triage": "Class-Triage",
         "sjf_prefill": "Shortest-Prompt-First", "class_reject": "Class+Reject", "edf_reject": "EDF-Reject",
         "edf_reject_cap": "EDF-Reject+Cap", "edf_triage_cap": "EDF-Triage+Cap", "tiers_cap": "SlackSched-Tiers+Cap",
         "edf_late": "EDF-Late", "edf_late_reject": "EDF-Late-Reject"}
MAIN = ["fcfs", "class", "sjf", "edf", "edf_triage", "tiers", "llf"]
# Real-GPU chats on time (middle 60%, 1,500 requests, mean of 3 runs) for the policies that are not in
# realgpu/results/real_summary.csv; copied from realgpu/results/SLACK_SUMMARY.md.
HW_SLACK = {("tiers", 1.0): 0.78, ("tiers", 1.2): 0.56, ("llf", 1.0): 0.78, ("llf", 1.2): 0.53,
            ("edf_triage", 1.0): 0.78, ("edf_triage", 1.2): 0.59}
# Real-GPU long runs (4,000 requests, 120%, one run each; Tab. long / realgpu/results/EXTRA_SUMMARY.md):
# chats on time first / last third, batch on time first / last third.
HW_LONG = {"class": (0.47, 0.42, 0.94, 0.00), "edf_reject": (0.61, 0.68, 1.00, 1.00)}
BASELINES = ["class_triage", "sjf_prefill", "class_reject"]


# ---------------------------------------------------------------------------- helpers
def load(path):
    """jsonl -> DataFrame; drops failed runs and half-written lines; one row per key (the last good one)."""
    if not os.path.exists(path):
        return pd.DataFrame()
    rows, bad = [], 0
    for line in open(path):
        try:
            d = json.loads(line)
        except ValueError:
            bad += 1
            continue
        if "error" in d and d["error"] is not None:
            bad += 1
            continue
        rows.append(d)
    if bad:
        print(f"{os.path.basename(path)}: {bad} failed or broken lines left out", file=sys.stderr)
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows)
    if "key" in df:
        df = df.drop_duplicates("key", keep="last")
    for c, v in {"batch_cap": 0, "sigma": 0.0, "mode": "point", "batch_ddl": 120.0, "draw_n": 0}.items():
        df[c] = df[c].fillna(v) if c in df else v
    return df.reset_index(drop=True)


def pct(x):
    return "" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{100 * x:.0f}%"


def cell(s, fmt="pct"):
    """'mean ± sd' over seeds for a Series; '(n=k)' if not exactly 3 seeds."""
    s = pd.Series(s, dtype=float).dropna()
    if not len(s):
        return "–"
    m, sd = s.mean(), (s.std() if len(s) > 1 else float("nan"))
    if fmt == "pct":
        txt = f"{100 * m:.1f}" + ("" if math.isnan(sd) else f" ± {100 * sd:.1f}")
    else:   # seconds
        txt = secs(m) + ("" if math.isnan(sd) or math.isinf(m) else f" ± {sd:.1f}")
    return txt + ("" if len(s) == 3 else f" (n={len(s)})")


def secs(x):
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "–"
    if math.isinf(x):
        return "inf"
    return f"{x:.2f} s" if x < 10 else (f"{x:.0f} s" if x < 120 else f"{x:.0f} s ({x / 60:.1f} min)")


def table(rows, header):
    out = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out) + "\n"


def sel(df, **kw):
    if not len(df):
        return df
    m = np.ones(len(df), bool)
    for k, v in kw.items():
        if k not in df:
            return df.iloc[0:0]
        col = df[k]
        m &= np.isclose(col.astype(float), v) if isinstance(v, (int, float)) and not isinstance(v, bool) else (col == v).values
    return df[m]


def cross90(xs, ys):
    """same rule as analyze_final.py: highest load with metric >= 90%, linear interpolation"""
    if not len(xs) or ys[0] < 0.9:
        return None
    for i in range(1, len(xs)):
        if ys[i] < 0.9:
            return xs[i - 1] + (0.9 - ys[i - 1]) * (xs[i] - xs[i - 1]) / (ys[i] - ys[i - 1])
    return float("inf")


def knee(d, strategy, metric):
    g = sel(d, strategy=strategy)
    if not len(g) or metric not in g:
        return "–"
    a = g.groupby("load")[metric].mean()
    xs = list(a.index)
    c = cross90(xs, list(a.values))
    return "<" + f"{int(100 * xs[0])}%" if c is None else (f">{int(100 * xs[-1])}%" if c == float("inf") else f"{100 * c:.0f}%")


def lbl(f):
    return f"{int(round(100 * f))}%"


# ---------------------------------------------------------------------------- sections
def sec_repro(rw, rdir):
    """x_rewindow reruns the paper's exact configs: do the old metrics come back?"""
    old = pd.concat([load(os.path.join(rdir, f"{g}.jsonl")) for g in ("w1_main", "w2_reject", "w5_cap")],
                    ignore_index=True)
    if not len(old) or not len(rw):
        return []
    j = old.merge(rw, on="key", suffixes=("_old", "_new"))
    # the pace-order fix (EXPERIMENTS.md) changes +Reject runs with live pace; every other row should be identical
    fixed = j["strategy_new"].str.contains("_reject") & (j["pace_new"].fillna("fixed") == "live")
    rows = []
    for grp, jj in [("unaffected by the fix", j[~fixed]), ("+Reject, live pace (changed by the fix)", j[fixed])]:
        for m in ["chat_ontime_mid", "batch_ontime_mid", "chat_ontime_tpot", "chat_ontime", "batch_ontime"]:
            if f"{m}_old" in jj and len(jj):
                d = (jj[f"{m}_new"] - jj[f"{m}_old"]).abs()
                rows.append([grp, m, len(jj), int((d < 1e-12).sum()), f"{100 * d.mean():.2f}", f"{100 * d.max():.2f}"])
    md = ["## 0. Reproduction check (x_rewindow vs the paper's jsonl, same run keys)\n",
          "Rows 'unaffected by the fix': identical rows mean this machine's Vidur timing models match the paper's. "
          "'+Reject, live pace': these runs are expected to differ, because the pack's code loads this step's pace "
          "before the rejection test (the paper's code used the previous step's); the size of the difference is the "
          "effect of that fix on one GPU. If the unaffected rows differ, restate the paper from the new rows only (all "
          "tables below do), never mixing old and new rows in one comparison.\n",
          table(rows, ["rows", "metric (old definition)", "runs matched", "identical", "mean |diff| (pts)",
                       "max |diff| (pts)"])]
    return md


def sec_knee(rw, xb):
    m = sel(rw, variant="w1_main")
    if not len(m):
        return []
    if len(xb):
        m = pd.concat([m, sel(xb, variant="x_baselines")], ignore_index=True)
    rows = []
    for s in [s for s in MAIN + BASELINES if s in set(m.strategy)]:
        pf, cp = sel(m, sched="vllm"), sel(m, sched="sarathi")
        rows.append([NAMES[s], knee(pf, s, "chat_ontime_mid"), knee(cp, s, "chat_ontime_mid"),
                     knee(pf, s, "chat_ontime_tpot"), knee(cp, s, "chat_ontime_tpot"),
                     knee(pf, s, "chat_ontime_tpot_mid"), knee(cp, s, "chat_ontime_tpot_mid")])
    return ["## 1. Tab. knee restated: highest load with 90% of chats on time\n",
            "First token: middle 60% (unchanged definition). Fully on time (first token AND TPOT <= 50 ms): "
            "the paper's whole-run numbers and the new middle-60% numbers. Interpolated as in analyze_final.py. "
            "Last three rows: new baselines (x_baselines).\n",
            table(rows, ["Order", "1st token PF", "1st token CP", "Fully PF (whole run, paper)",
                         "Fully CP (whole run, paper)", "Fully PF (mid 60%)", "Fully CP (mid 60%)"])]


def sec_main(rw, xb):
    """chats / fully / batch at every load, CP design, old orders + new baselines"""
    cp = pd.concat([sel(rw, variant="w1_main", sched="sarathi"),
                    sel(sel(rw, variant="w2_reject", sched="sarathi"), strategy="edf_reject"),   # class_reject: x_baselines
                    sel(xb, variant="x_baselines", sched="sarathi")], ignore_index=True)
    if not len(cp):
        return []
    loads = sorted(cp["load"].unique())
    order = [s for s in MAIN + ["class_triage", "sjf_prefill", "class_reject", "edf_reject"] if s in set(cp.strategy)]
    md = ["## 2. Main comparison incl. new baselines (chunked prefill, x_rewindow + x_baselines)\n"]
    for metric, title in [("chat_ontime_mid", "Chats on time"), ("chat_ontime_tpot_mid", "Chats fully on time (mid 60%)"),
                          ("batch_ontime_mid", "Batch on time (120 s)")]:
        rows = [[NAMES[s]] + [cell(sel(cp, strategy=s, load=l)[metric]) if metric in cp else "–" for l in loads]
                for s in order]
        md += [f"### {title}\n", table(rows, ["Order"] + [lbl(l) for l in loads])]
    rows = [[NAMES[s], knee(cp, s, "chat_ontime_mid"), knee(cp, s, "chat_ontime_tpot_mid")] for s in order]
    md += ["### Highest load with 90% of chats on time (CP)\n", table(rows, ["Order", "first token", "fully on time (mid 60%)"])]
    return md


def sec_reject(rw, xb):
    w = sel(rw, sched="sarathi")
    if len(w):   # w5_cap also holds plain EDF-Reject at 150%: take EDF-Reject from w2_reject only (3 seeds)
        w = w[w["variant"].isin(["w1_main", "w2_reject"])]
    if len(w) and len(xb):   # class_reject is in both w2_reject and x_baselines: use x_baselines once
        w = w[w["strategy"] != "class_reject"]
    cp = pd.concat([w, sel(xb, variant="x_baselines", sched="sarathi")], ignore_index=True)
    cp = cp[cp["batch_cap"] == 0] if len(cp) else cp
    if not len(cp):
        return []
    rows = []
    for s in ["edf_triage", "edf_reject", "class_reject", "class_triage"]:
        for l in [1.0, 1.2, 1.5]:
            g = sel(cp, strategy=s, load=l)
            if not len(g):
                continue
            rows.append([NAMES[s], lbl(l), cell(g.chat_ontime_mid), cell(g.get("chat_within2x_mid")),
                         cell(g.get("chat_rejected_mid")), cell(g.batch_ontime_mid), cell(g.get("batch_rejected_mid")),
                         cell(g.p99_chat_ttft, "s"), cell(g.get("p99_chat_ttft_mid"), "s"),
                         cell(g.get("p99_chat_ttft_served"), "s"), cell(g.get("p99_chat_ttft_served_mid"), "s")])
    return ["## 3. Tab. reject / Fig. reject(b) / the \"13 minutes\" restated\n",
            "p99 columns: first-token wait of all chats (rejected = inf) and of served chats, whole run (paper) "
            "and middle 60% (new). 'Within 2x' = first token within twice the target (soft metric, audit N6). "
            "The paper's \"13 minutes\" is EDF-Triage at 120%, p99 all (whole run); w1_main rows have no "
            "p99_served key, and for orders that never reject the two are the same. The old whole-run p99 of all chats "
            "is NaN ('–') whenever over 1% of chats were rejected (np.quantile of inf); the new *_mid keys give inf.\n",
            table(rows, ["Order", "Load", "Chats on time", "Within 2x", "Chats rej.", "Batch on time", "Batch rej.",
                         "p99 all (whole)", "p99 all (mid)", "p99 served (whole)", "p99 served (mid)"])]


def sec_capsim(rw):
    cp = sel(rw, sched="sarathi")
    if not len(cp):
        return []
    none = sel(cp, variant="w2_reject", strategy="edf_reject")
    caps = sel(cp, variant="w5_cap", strategy="edf_reject_cap")
    rows = []
    for l in [1.0, 1.2, 1.5]:
        for c in [0, 64, 32, 16]:
            g = sel(none, load=l) if c == 0 else sel(caps, load=l, batch_cap=c)
            if not len(g):
                continue
            rows.append([lbl(l), "none" if c == 0 else c, cell(g.chat_ontime_mid), cell(g.chat_ontime_tpot),
                         cell(g.get("chat_ontime_tpot_mid")), cell(g.batch_ontime_mid)])
    return ["## 4. Tab. capsim restated (EDF-Reject, CP, x_rewindow)\n",
            "'none' = the w2_reject runs (same config as the w4_arrivals Poisson rows the paper used).\n",
            table(rows, ["Load", "Cap", "Chats on time", "Fully on time (whole run, paper)",
                         "Fully on time (mid 60%)", "Batch on time"])]


def sec_cap(xc, rw):
    if not len(xc):
        return []
    base = sel(rw, sched="sarathi")
    base = base[(base["batch_cap"] == 0) & base["variant"].isin(["w1_main", "w2_reject"])] if len(base) else base
    short = xc[xc["n"] == 8000]
    rows = []
    for s, s0 in [("edf_triage_cap", "edf_triage"), ("tiers_cap", "tiers"), ("edf_reject_cap", "edf_reject")]:
        for l in [1.0, 1.2, 1.5]:
            for c in [0, 64, 32, 16]:
                g = sel(base, strategy=s0, load=l) if c == 0 else sel(short, strategy=s, load=l, batch_cap=c)
                if not len(g):
                    continue
                rows.append([NAMES[s0], lbl(l), "none" if c == 0 else c, cell(g.chat_ontime_mid),
                             cell(g.get("chat_ontime_tpot_mid")), cell(g.batch_ontime_mid), cell(g.get("batch_rejected_mid"))])
    md = ["## 5. Batch cap with and without rejection (x_cap; 'none' from x_rewindow)\n",
          table(rows, ["Order", "Load", "Cap", "Chats on time", "Fully on time", "Batch on time", "Batch rej."])]
    # does the cap hold over time? n=16000 vs n=8000, first vs last third of arrivals
    rows = []
    src8 = {"edf_reject_cap": "w5_cap", "edf_reject": "w2_reject", "edf_triage": "w1_main"}
    for s, c in [("edf_reject_cap", 32), ("edf_reject", 0), ("edf_triage", 0)]:
        for n, src in [(8000, sel(rw, variant=src8[s])), (16000, xc)]:
            g = sel(src, strategy=s, load=1.2, n=n, sched="sarathi")
            g = g[g["batch_cap"] == c] if len(g) else g
            if not len(g):
                continue
            rows.append([NAMES[s] + (f" {c}" if c else ""), f"{n:,}", cell(g.get("chat_ontime_first3rd")),
                         cell(g.get("chat_ontime_last3rd")), cell(g.get("batch_ontime_first3rd")),
                         cell(g.get("batch_ontime_last3rd")), cell(g.get("batch_rejected_last3rd")),
                         cell(g.get("max_batch_e2e_served_first3rd"), "s"), cell(g.get("max_batch_e2e_served_last3rd"), "s")])
    if rows:
        md += ["### Does the cap hold over time? (120% load, first vs last third of arrivals, whole run)\n",
               table(rows, ["Policy", "Requests", "Chats 1st 3rd", "Chats last 3rd", "Batch 1st 3rd", "Batch last 3rd",
                            "Batch rej. last 3rd", "Slowest batch 1st 3rd", "Slowest batch last 3rd"])]
    # determinism: x_cap edf_reject_cap rows vs the identical w5_cap configs in x_rewindow
    a = sel(short, strategy="edf_reject_cap")
    b = sel(rw, variant="w5_cap", strategy="edf_reject_cap")
    if len(a) and len(b):
        k = ["load", "seed", "batch_cap"]
        j = a.merge(b, on=k, suffixes=("_x", "_w"))
        if len(j):
            d = (j.chat_ontime_mid_x - j.chat_ontime_mid_w).abs().max()
            md.append(f"Determinism check: {len(j)} EDF-Reject+Cap runs appear in both x_cap and x_rewindow "
                      f"(same config, different variant label); max |diff| chats on time = {100 * d:.3f} pts.\n")
    return md


def sec_noise(xn):
    if not len(xn):
        return []
    md = ["## 6. Length-estimate noise (x_noise; final setup, log-normal noise, 'point' estimate)\n",
          "sigma = 0 is the oracle (paper). Noise enters batch time-left (all four orders), hence the hopeless test and "
          "EDF-Reject's batch rejection, and Tiers' shortest-batch tier. 'median' (mode=rank) = batch time-left uses "
          "the trace median (129 tokens) for every request; Tiers' shortest-batch tier then still sorts by the true "
          "length, so for Tiers 'median' is not a no-information control.\n"]
    loads = sorted(xn["load"].unique())
    levels = [("point", s) for s in sorted(xn[xn["mode"] == "point"]["sigma"].unique())] + \
             ([("rank", 0.0)] if (xn["mode"] == "rank").any() else [])
    for metric, title in [("chat_ontime_mid", "Chats on time"), ("batch_ontime_mid", "Batch on time"),
                          ("batch_rejected_mid", "Batch rejected (EDF-Reject only)")]:
        rows = []
        for s in ["edf_triage", "edf_reject", "tiers", "llf"]:
            if metric == "batch_rejected_mid" and s != "edf_reject":
                continue
            for mode, sig in levels:
                g = sel(xn, strategy=s, mode=mode, sigma=sig)
                if len(g):
                    rows.append([NAMES[s], "median" if mode == "rank" else f"{sig:g}"] +
                                [cell(sel(g, load=l).get(metric)) for l in loads])
        md += [f"### {title}\n", table(rows, ["Order", "sigma"] + [lbl(l) for l in loads])]
    return md


def sec_short(xs, rw, hw):
    if not len(xs):
        return []
    base = sel(rw, sched="sarathi")
    base = base[base["variant"].isin(["w1_main", "w2_reject"])] if len(base) else base
    allr = pd.concat([xs, base], ignore_index=True)
    allr["draw"] = np.where(allr["draw_n"].fillna(0) == 8000, "pre8000", "hw")
    allr.loc[allr["n"] == 8000, "draw"] = "main"
    md = ["## 7. Run length (x_short): simulator at hardware length vs n = 8,000\n",
          "'hw' = exactly the request sequences of the shipped real-GPU workloads (realgpu/workloads/poisson_s{1,2,3}.npz "
          "for 1,500, *_n4000.npz for 4,000; same arrival times and chat/batch labels, scaled to the load). "
          "'pre8000' = the first n requests of the n = 8,000 main-grid runs, so only run length differs from the 8,000 "
          "column. Hardware = real A100, 1,500 requests, 3 runs.\n"]
    cols = [(1500, "hw"), (1500, "pre8000"), (4000, "hw"), (4000, "pre8000"), (8000, "main")]
    for metric, mt in [("chat_ontime_mid", "Chats on time"), ("batch_ontime_mid", "Batch on time")]:
        for l in [1.0, 1.2]:
            rows = []
            for s in ["fcfs", "class", "edf", "edf_triage", "edf_reject", "tiers", "llf"]:
                r = [NAMES[s]] + [cell(sel(allr, strategy=s, load=l, n=n, draw=dr).get(metric)) for n, dr in cols]
                h = sel(hw, policy=s, load=l) if len(hw) else hw
                if metric == "chat_ontime_mid":
                    r.append(cell(h[metric]) if len(h) else (pct(HW_SLACK[(s, l)]) + "*" if (s, l) in HW_SLACK else "–"))
                else:
                    r.append(cell(h[metric]) if len(h) and metric in h else "–")
                rows.append(r)
            md += [f"### {mt} at {lbl(l)} load\n",
                   table(rows, ["Order", "sim 1,500 hw", "sim 1,500 pre8000", "sim 4,000 hw", "sim 4,000 pre8000",
                                "sim 8,000", "hardware 1,500"])]
    rows = []
    for s in ["edf", "edf_triage", "edf_reject", "class"]:
        for n, dr in cols[2:]:
            g = sel(allr, strategy=s, load=1.2, n=n, draw=dr)
            if len(g):
                rows.append([NAMES[s], f"sim {n:,} {dr}", cell(g.get("chat_ontime_first3rd")), cell(g.get("chat_ontime_last3rd")),
                             cell(g.get("batch_ontime_first3rd")), cell(g.get("batch_ontime_last3rd"))])
        if s in HW_LONG:
            rows.append([NAMES[s], "hardware 4,000 (Tab. long, 1 run)"] + [pct(v) for v in HW_LONG[s]])
    md += ["### 120% load, first vs last third of arrivals, whole run (compare Tab. long)\n",
           table(rows, ["Order", "Run", "Chats 1st 3rd", "Chats last 3rd", "Batch 1st 3rd", "Batch last 3rd"]),
           "\\* from realgpu/results/SLACK_SUMMARY.md (no per-run csv shipped).\n"]
    return md


def sec_longbatch(xl, xlc):
    if not len(xl):
        return []
    md = ["## 8. Long batch outputs (x_longbatch): is slack ~ EDF an artifact of short batch work?\n"]
    if len(xlc):
        caps = xlc["n"] / xlc["makespan"]
        md.append(f"Batch outputs resampled from the trace's top decile. Capacity of this workload (FCFS flood, "
                  f"x_longbatch_cap): {caps.mean():.2f} ± {caps.std():.2f} req/s (vs 7.11 for the normal workload); "
                  "loads below are shares of it.\n")
    if "cap_lb" in xl:
        md.append(f"Capacity used for the loads: {', '.join(f'{c:g}' for c in sorted(xl.cap_lb.unique()))} req/s.\n")
    order = ["edf_triage", "llf", "tiers", "edf_reject"]
    rows = []
    for bd in sorted(xl["batch_ddl"].unique()):
        for l in sorted(xl["load"].unique()):
            r = [f"{bd:g} s", lbl(l)]
            for s in order:
                g = sel(xl, strategy=s, load=l, batch_ddl=bd)
                r.append(f"{cell(g.chat_ontime_mid)} / {cell(g.batch_ontime_mid)}" if len(g) else "–")
            rows.append(r)
    md += ["Each cell: chats on time / batch on time (mean ± SD, %).\n",
           table(rows, ["Batch deadline", "Load"] + [NAMES[s] for s in order])]
    g = sel(xl, strategy="edf_reject")
    if len(g):
        rows = [[f"{bd:g} s", lbl(l), cell(sel(g, load=l, batch_ddl=bd).get("chat_rejected_mid")),
                 cell(sel(g, load=l, batch_ddl=bd).get("batch_rejected_mid"))]
                for bd in sorted(g.batch_ddl.unique()) for l in sorted(g.load.unique())]
        md += ["### EDF-Reject: share rejected\n", table(rows, ["Batch deadline", "Load", "Chats rejected", "Batch rejected"])]
    return md


def sec_late(xl):
    """x_late: slack-based hopeless test (s_r < 0) vs QoServe-style 'already late' (d_r - t < 0)"""
    if not len(xl):
        return []
    order = [s for s in ["edf_triage", "edf_late", "edf_reject", "edf_late_reject"] if s in set(xl.strategy)]
    rows = []
    for s in order:
        for l in sorted(xl["load"].unique()):
            g = sel(xl, strategy=s, load=l)
            if not len(g):
                continue
            rows.append([NAMES[s], lbl(l), cell(g.chat_ontime_mid), cell(g.batch_ontime_mid),
                         cell(g.get("chat_rejected_mid")), cell(g.get("batch_rejected_mid")),
                         cell(g.get("p99_chat_ttft_served_mid"), "s")])
    md = ["## 9. Hopeless test: slack (s_r < 0) vs already late (d_r - t < 0) (x_late; chunked prefill)\n",
          "EDF-Triage / EDF-Reject demote / turn away a waiting request once its slack is negative (the deadline cannot "
          "be met even if it started now); EDF-Late / EDF-Late-Reject only once its deadline has already passed "
          "(remaining work ignored, as in QoServe). Everything else is identical (EDF order, preempted requests first, "
          "both classes). All four orders from this grid, i.e. the same code (with the pace-order fix). Rejected = share "
          "of that class turned away; p99 = first-token wait of served chats. Middle 60% of arrivals.\n",
          table(rows, ["Order", "Load", "Chats on time", "Batch on time", "Chats rejected", "Batch rejected",
                       "p99 first token (served chats)"])]
    rows = [[NAMES[s], knee(xl, s, "chat_ontime_mid"), knee(xl, s, "batch_ontime_mid")] for s in order]
    md += ["### Highest load with 90% on time (x_late)\n", table(rows, ["Order", "chats", "batch"])]
    return md


def sec_gpus_fix(xg, rdir):
    """x_gpus_fix (fixed code) vs the shipped w3_gpus rows (unfixed code), same configurations"""
    if not len(xg):
        return []
    old = load(os.path.join(rdir, "w3_gpus.jsonl"))
    k = ["route", "strategy", "load", "chat_frac", "seed"]
    md = ["## 10. Two GPUs rerun with the pace-order fix (x_gpus_fix vs shipped w3_gpus)\n",
          "Old = results/final/w3_gpus.jsonl (paper; rejection test could read the other GPU's pace). New = x_gpus_fix "
          "(same configurations, fixed code). Only EDF-Reject uses the pace in its rejection test, so FCFS, Class and "
          "EDF-Triage rows should be identical; any difference there is run-to-run noise or a different machine, and "
          "sets the scale for reading the EDF-Reject differences.\n"]
    if not len(old):
        return md + ["(w3_gpus.jsonl not found: no comparison)\n"]
    j = old.merge(xg, on=k, suffixes=("_old", "_new"))
    rows = []
    for s in ["fcfs", "class", "edf_triage", "edf_reject"]:
        jj = sel(j, strategy=s)
        if not len(jj):
            continue
        d = pd.concat([(jj[f"{m}_new"] - jj[f"{m}_old"]).abs() for m in ["chat_ontime_mid", "batch_ontime_mid"]], axis=1).max(axis=1)
        rows.append([NAMES[s], len(jj), int((d < 1e-12).sum()), f"{100 * d.max():.2f}"])
    md += [table(rows, ["Order", "runs matched", "identical (chats & batch mid)", "max |diff| (pts)"])]
    rows = []
    for route in ["shared", "separate"]:
        for cf in [0.2, 0.5, 0.8]:
            for l in sorted(xg["load"].unique()):
                o = sel(old, route=route, strategy="edf_reject", chat_frac=cf, load=l)
                n = sel(xg, route=route, strategy="edf_reject", chat_frac=cf, load=l)
                if not len(n):
                    continue
                rows.append([route, f"{cf:g}", lbl(l),
                             cell(o.get("chat_ontime_mid")) if len(o) else "–", cell(n.chat_ontime_mid),
                             cell(o.get("batch_ontime_mid")) if len(o) else "–", cell(n.batch_ontime_mid),
                             cell(o.get("batch_rejected_mid")) if len(o) else "–", cell(n.get("batch_rejected_mid")),
                             cell(o.get("p99_chat_ttft_served"), "s") if len(o) else "–",
                             cell(n.get("p99_chat_ttft_served"), "s")])
    md += ["### EDF-Reject on two GPUs, old (unfixed) vs new (fixed)\n",
           table(rows, ["Route", "Chat share", "Load", "Chats old", "Chats new", "Batch old", "Batch new",
                        "Batch rej. old", "Batch rej. new", "p99 served old (whole)", "p99 served new (whole)"])]
    return md


def paired(a, b, metric):
    """A - B per seed (same requests per seed), points: 'mean (s1/s2/s3)'."""
    j = a[["seed", metric]].merge(b[["seed", metric]], on="seed", suffixes=("_a", "_b")).sort_values("seed")
    if not len(j):
        return "–"
    d = 100 * (j[f"{metric}_a"] - j[f"{metric}_b"])
    return f"{d.mean():+.1f} (" + "/".join(f"{x:+.1f}" for x in d) + ")" + ("" if len(d) == 3 else f" n={len(d)}")


def _margin_rows(xm, strategy, chat):
    g = sel(xm, strategy=strategy)
    if not len(g):
        return g
    cm = g["chat_margin_s"] if "chat_margin_s" in g else pd.Series(np.nan, index=g.index)
    return g[cm.isna()] if chat is None else g[np.isclose(cm.astype(float), chat)]


def sec_margin(xm, xl):
    """x_margin: fixed look-ahead d_r - t < m vs slack (EDF-Triage) and past deadline (EDF-Late), paired by seed"""
    if not len(xm):
        return []
    md = ["## 11. Hopeless test with a fixed margin (x_margin; chunked prefill)\n",
          "EDF-Margin(m): a waiting batch request is hopeless once d_r - t < m (same m for every request, no work "
          "estimate); chats use their own idle prefill time (= slack's chat test) or, with 'chat 0.1 s', a constant. "
          "m = 0 is EDF-Late; s_r < 0 is EDF-Triage (both from x_late, same code, rerun bit-identically). "
          "Δ = A - B per seed in points, mean (seed 1/2/3). Middle 60% of arrivals.\n"]
    tri, late = sel(xl, strategy="edf_triage"), sel(xl, strategy="edf_late")
    loads = sorted(xm["load"].unique())
    cfgs = [("EDF-Late (m=0)", late)]
    cfgs += [(f"m={m:g} s", _margin_rows(sel(xm, margin_s=m), "edf_margin", None)) for m in sorted(xm.margin_s.unique())]
    cfgs += [(f"m={m:g} s, chat 0.1 s", _margin_rows(sel(xm, margin_s=m), "edf_margin", 0.1))
             for m in sorted(xm.margin_s.unique())]
    cfgs += [("EDF-Triage (s_r<0)", tri)]
    rows = [[n] + [f"{100 * sel(g, load=l).chat_ontime_mid.mean():.1f}/{100 * sel(g, load=l).batch_ontime_mid.mean():.1f}"
                   if len(sel(g, load=l)) else "–" for l in loads] for n, g in cfgs]
    md += ["### Chats / batch on time (%), mean of 3 seeds\n", table(rows, ["Order"] + [lbl(l) for l in loads])]
    for l in [x for x in loads if x >= 1.0]:
        rows = []
        for n, g in cfgs[:-1]:
            a = sel(g, load=l)
            rows.append([n, paired(a, sel(tri, load=l), "chat_ontime_mid"), paired(a, sel(tri, load=l), "batch_ontime_mid"),
                         paired(a, sel(late, load=l), "chat_ontime_mid"), paired(a, sel(late, load=l), "batch_ontime_mid")])
        md += [f"### Paired by seed at {lbl(l)} load\n",
               table(rows, ["Order", "Δ chats vs EDF-Triage", "Δ batch vs EDF-Triage", "Δ chats vs EDF-Late",
                            "Δ batch vs EDF-Late"])]
    rej, lrej = sel(xl, strategy="edf_reject"), sel(xl, strategy="edf_late_reject")
    rows = []
    for l in sorted(_margin_rows(xm, "edf_margin_reject", None)["load"].unique()):
        for n, g in ([("EDF-Late-Reject (m=0)", lrej)] +
                     [(f"m={m:g} s +Reject", _margin_rows(sel(xm, margin_s=m), "edf_margin_reject", None))
                      for m in sorted(xm.margin_s.unique())] + [("EDF-Reject (s_r<0)", rej)]):
            a = sel(g, load=l)
            if not len(a):
                continue
            rows.append([n, lbl(l), cell(a.chat_ontime_mid), cell(a.batch_ontime_mid), cell(a.chat_rejected_mid),
                         cell(a.batch_rejected_mid), paired(a, sel(rej, load=l), "chat_ontime_mid"),
                         paired(a, sel(rej, load=l), "batch_ontime_mid")])
    md += ["### With rejection (hopeless waiting requests removed)\n",
           table(rows, ["Order", "Load", "Chats on time", "Batch on time", "Chats rejected", "Batch rejected",
                        "Δ chats vs EDF-Reject", "Δ batch vs EDF-Reject"])]
    return md


def sec_tiers_thr(xt, xl, xc):
    """x_tiers_thr: SlackSched-Tiers' starving threshold, and cap sizes 24 / 48 next to x_cap's 16 / 32 / 64"""
    if not len(xt):
        return []
    tri = sel(xl, strategy="edf_triage")
    t = sel(xt, strategy="tiers")
    loads = sorted(t["load"].unique())
    md = ["## 12. SlackSched-Tiers threshold and cap size (x_tiers_thr; chunked prefill)\n",
          "Tiers: a safe batch request with slack below the threshold moves to tier 2 (by slack), others to tier 3 "
          "(shortest output first). 0 s = no tier 2; 120 s = the batch deadline, tier 3 empty. Paper: 30 s. "
          "Each cell: chats / batch on time (%), mean of 3 seeds; Δ = Tiers - EDF-Triage (x_late) per seed, points.\n"]
    rows = []
    for thr in sorted(t.tiers_starve_s.unique()):
        g = sel(t, tiers_starve_s=thr)
        r = [f"{thr:g} s"]
        for l in loads:
            a = sel(g, load=l)
            r.append(f"{100 * a.chat_ontime_mid.mean():.1f}/{100 * a.batch_ontime_mid.mean():.1f}")
        for l in loads:
            a = sel(g, load=l)
            r += [paired(a, sel(tri, load=l), "chat_ontime_mid"), paired(a, sel(tri, load=l), "batch_ontime_mid")]
        rows.append(r)
    rows.append(["EDF-Triage"] + [f"{100 * sel(tri, load=l).chat_ontime_mid.mean():.1f}/"
                                  f"{100 * sel(tri, load=l).batch_ontime_mid.mean():.1f}" for l in loads] + [""] * (2 * len(loads)))
    hdr = ["Threshold"] + [lbl(l) for l in loads] + sum([[f"Δ chats {lbl(l)}", f"Δ batch {lbl(l)}"] for l in loads], [])
    md += [table(rows, hdr)]
    rows = []
    for thr in sorted(t.tiers_starve_s.unique()):
        g = sel(t, tiers_starve_s=thr)
        rows.append([f"{thr:g} s"] + [cell(sel(g, load=l).chat_ontime_tpot_mid) for l in loads])
    md += ["### Tiers: chats fully on time (first token and TPOT <= 50 ms)\n", table(rows, ["Threshold"] + [lbl(l) for l in loads])]
    rows = []
    for s in ["edf_triage_cap", "edf_reject_cap"]:
        base = sel(xl, strategy=s[:-4])
        for c in [0, 16, 24, 32, 48, 64]:
            g = base if c == 0 else pd.concat([sel(xc, strategy=s, batch_cap=c, n=8000), sel(xt, strategy=s, batch_cap=c)])
            if not len(g):
                continue
            rows.append([NAMES[s[:-4]], "none" if c == 0 else c] +
                        [f"{100 * sel(g, load=l).chat_ontime_mid.mean():.1f}/{100 * sel(g, load=l).batch_ontime_mid.mean():.1f}"
                         for l in loads] + [cell(sel(g, load=1.2).chat_ontime_tpot_mid)])
    md += ["### Cap size (16/32/64 from x_cap, 24/48 from x_tiers_thr, none from x_late): chats / batch on time (%)\n",
           table(rows, ["Order", "Cap"] + [lbl(l) for l in loads] + ["chats fully on time 120%"])]
    return md


def sec_runtime(dfs):
    rows = []
    for name, d in dfs.items():
        if len(d) and "wall" in d:
            rows.append([name, len(d), f"{d.wall.mean():.1f}", f"{d.wall.max():.1f}", f"{d.wall.sum() / 3600:.2f}"])
    return ["## Run times on this machine\n", table(rows, ["grid", "runs", "mean s/run", "max s/run", "CPU hours"])] if rows else []


def main(rdir, out_md):
    X = {g: load(os.path.join(rdir, f"{g}.jsonl")) for g in
         ["x_rewindow", "x_baselines", "x_noise", "x_short", "x_cap", "x_longbatch_cap", "x_longbatch",
          "x_late", "x_gpus_fix", "x_margin", "x_tiers_thr"]}
    hw_path = os.path.join(HERE, "realgpu", "results", "real_summary.csv")
    hw = pd.read_csv(hw_path) if os.path.exists(hw_path) else pd.DataFrame()
    if len(hw) and "arrivals" in hw:
        hw = hw[hw["arrivals"].fillna("poisson") == "poisson"]
    rw = X["x_rewindow"]
    md = ["# Experiment pack results\n", "Generated by analyze_extra.py. Mean ± SD over seeds (3 unless marked), percent; "
          "middle 60% of arrivals unless a column says 'whole run'. CP = chunked prefill (7.11 req/s), PF = prefill first (6.39).\n"]
    md += sec_repro(rw, rdir)
    md += sec_knee(rw, X["x_baselines"])
    md += sec_main(rw, X["x_baselines"])
    md += sec_reject(rw, X["x_baselines"])
    md += sec_capsim(rw)
    md += sec_cap(X["x_cap"], rw)
    md += sec_noise(X["x_noise"])
    md += sec_short(X["x_short"], rw, hw)
    md += sec_longbatch(X["x_longbatch"], X["x_longbatch_cap"])
    md += sec_late(X["x_late"])
    md += sec_gpus_fix(X["x_gpus_fix"], rdir)
    md += sec_margin(X["x_margin"], X["x_late"])
    md += sec_tiers_thr(X["x_tiers_thr"], X["x_late"], X["x_cap"])
    md += sec_runtime(X)
    txt = "\n".join(md)
    print(txt)
    with open(out_md, "w") as f:
        f.write(txt)
    print(f"wrote {out_md}", file=sys.stderr)


if __name__ == "__main__":
    rdir = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "results", "final")
    main(rdir, sys.argv[2] if len(sys.argv) > 2 else os.path.join(rdir, "extra_summary.md"))
