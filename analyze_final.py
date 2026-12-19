"""Summaries for the final-experiments runs (week 1).

Inputs (jsonl from scripts/run_grid.py): results_w1_main, results_w1_pace, results_w1_targets.
Scoring window: the middle 60% of arrivals (first and last 20% dropped), so start-up and
wind-down don't count. "Settled" check: chat on time for the first vs last 1,000 requests.

usage: python analyze_final.py <results_dir> <out.md>
"""
import json
import os
import sys

import numpy as np
import pandas as pd

NAMES = {"fcfs": "FCFS", "class": "Class priority", "sjf": "Shortest-first", "edf": "EDF",
         "edf_triage": "EDF + triage", "tiers": "SlackSched (tiers)", "llf": "SlackSched (least slack)"}
ORDER = list(NAMES)
SCHED = {"vllm": "old vLLM design", "sarathi": "newer design (chunked prefill)"}


def load(path):
    if not os.path.exists(path):
        return pd.DataFrame()
    d = pd.DataFrame([json.loads(l) for l in open(path)])
    if "error" in d:
        bad = d["error"].notna().sum()
        if bad:
            print(f"{path}: {bad} failed runs left out")
        d = d[d["error"].isna()]
    return d


def pct(x):
    return "" if pd.isna(x) else f"{100 * x:.0f}%"


def cross90(xs, ys):
    """Highest load (share of capacity) where the metric is still >= 90%, by straight-line
    interpolation between tested loads. None if it starts below 90%; '>max' if never below."""
    if ys[0] < 0.9:
        return None
    for i in range(1, len(xs)):
        if ys[i] < 0.9:
            return xs[i - 1] + (0.9 - ys[i - 1]) * (xs[i] - xs[i - 1]) / (ys[i] - ys[i - 1])
    return float("inf")


def table(rows, header):
    out = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def main(rdir, out_md):
    md = []
    m = load(os.path.join(rdir, "w1_main.jsonl"))
    if len(m):
        m["chat_full_mid"] = np.nan  # filled below when available
        g = m.groupby(["sched", "strategy", "load"])
        agg = g[["chat_ontime_mid", "batch_ontime_mid", "chat_ontime", "chat_ontime_tpot", "chat_tpot_ok",
                 "batch_ontime", "p99_chat_ttft", "chat_ontime_first1k", "chat_ontime_last1k", "goodput_span",
                 "eff_qps", "makespan"]].mean()
        sd = g["chat_ontime_mid"].std()
        cnt = g.size()
        loads = sorted(m["load"].unique())
        for sch in ["vllm", "sarathi"]:
            if sch not in agg.index.get_level_values(0):
                continue
            a = agg.loc[sch]
            md.append(f"## {SCHED[sch]}\n")
            md.append(f"Runs per point: {cnt.loc[sch].min()}–{cnt.loc[sch].max()}. Load = share of this design's capacity.\n")
            for metric, title in [("chat_ontime_mid", "Chat first word on time"),
                                  ("chat_ontime_tpot", "Chat on time, first word AND 50 ms per word"),
                                  ("batch_ontime_mid", "Batch on time (120 s)")]:
                rows = []
                for s in ORDER:
                    if s in a.index.get_level_values(0):
                        rows.append([NAMES[s]] + [pct(a.loc[(s, l)][metric]) if (s, l) in a.index else "" for l in loads])
                md.append(f"### {title}\n")
                md.append(table(rows, ["Policy"] + [f"{int(round(100 * l))}%" for l in loads]) + "\n")
            # headline: highest load with >= 90% chat on time
            rows = []
            for s in ORDER:
                if s not in a.index.get_level_values(0):
                    continue
                xs = [l for l in loads if (s, l) in a.index]
                c1 = cross90(xs, [a.loc[(s, l)]["chat_ontime_mid"] for l in xs])
                c2 = cross90(xs, [a.loc[(s, l)]["chat_ontime_tpot"] for l in xs])
                f = lambda c: "never" if c is None else (f"> {int(100 * xs[-1])}%" if c == float("inf") else f"{100 * c:.0f}%")
                rows.append([NAMES[s], f(c1), f(c2)])
            md.append("### Highest load with 9 in 10 chats on time\n")
            md.append(table(rows, ["Policy", "first word only", "first word + 50 ms/word"]) + "\n")
            # settled check at the overload points
            rows = []
            for s in ORDER:
                for l in [1.2, 1.5]:
                    if (s, l) in a.index:
                        r = a.loc[(s, l)]
                        rows.append([NAMES[s], f"{int(100 * l)}%", pct(r.chat_ontime_first1k), pct(r.chat_ontime_last1k),
                                     f"{r.p99_chat_ttft:.1f} s"])
            md.append("### Overload: does it settle? (first vs last 1,000 requests)\n")
            md.append(table(rows, ["Policy", "Load", "Chat on time, first 1k", "last 1k", "Slowest 1% chat wait"]) + "\n")
            # spread between seeds at a few loads, for the policies we compare most
            rows = []
            for s in ["fcfs", "class", "edf_triage", "tiers"]:
                for l in [0.9, 1.0, 1.2]:
                    if (s, l) in a.index:
                        rows.append([NAMES[s], f"{int(100 * l)}%", pct(a.loc[(s, l)].chat_ontime_mid),
                                     f"±{100 * sd.loc[(sch, s, l)]:.1f} pts"])
            md.append("### Spread between runs (chat first word, middle 60%)\n")
            md.append(table(rows, ["Policy", "Load", "Mean", "Std. dev. across seeds"]) + "\n")

    p = load(os.path.join(rdir, "w1_pace.jsonl"))
    if len(p) and len(m):
        md.append("## Fixed 15 ms pace vs live pace\n")
        rows = []
        live = m.groupby(["sched", "strategy", "load"])[["chat_ontime_mid", "batch_ontime_mid"]].mean()
        fixed = p.groupby(["sched", "strategy", "load"])[["chat_ontime_mid", "batch_ontime_mid"]].mean()
        for k in fixed.index:
            if k in live.index:
                rows.append([SCHED[k[0]], NAMES[k[1]], f"{int(100 * k[2])}%",
                             pct(fixed.loc[k].chat_ontime_mid), pct(live.loc[k].chat_ontime_mid),
                             pct(fixed.loc[k].batch_ontime_mid), pct(live.loc[k].batch_ontime_mid)])
        md.append(table(rows, ["Design", "Policy", "Load", "Chat (fixed)", "Chat (live)", "Batch (fixed)", "Batch (live)"]) + "\n")

    t = load(os.path.join(rdir, "w1_targets.jsonl"))
    if len(t):
        md.append("## Targets and deadlines (newer design)\n")
        base = m[m["sched"] == "sarathi"].copy() if len(m) else pd.DataFrame()
        if len(base):
            base = base[base["load"].isin(t["load"].unique()) & base["strategy"].isin(t["strategy"].unique())]
            base["chat_slo_s"], base["batch_ddl"] = 0.5, 120.0
            t = pd.concat([t, base], ignore_index=True)
        t["chat_slo_s"] = t["chat_slo_s"].fillna(0.5)
        t["batch_ddl"] = t["batch_ddl"].fillna(120.0)
        a = t.groupby(["chat_slo_s", "batch_ddl", "load", "strategy"])[["chat_ontime_mid", "batch_ontime_mid"]].mean()
        rows = []
        for (cs, bd, l), grp in a.groupby(level=[0, 1, 2]):
            grp = grp.droplevel([0, 1, 2])
            best_c = grp.chat_ontime_mid.idxmax()
            best_b = grp.batch_ontime_mid.idxmax()
            cell = lambda s: f"{pct(grp.loc[s].chat_ontime_mid)} / {pct(grp.loc[s].batch_ontime_mid)}" if s in grp.index else ""
            rows.append([f"{cs:g} s", f"{bd:g} s", f"{int(100 * l)}%", cell("fcfs"), cell("class"), cell("edf"),
                         cell("edf_triage"), cell("tiers"), NAMES[best_c]])
        md.append("Each cell: chat on time / batch on time.\n")
        md.append(table(rows, ["Chat target", "Batch deadline", "Load", "FCFS", "Class priority", "EDF",
                               "EDF + triage", "SlackSched (tiers)", "Best for chat"]) + "\n")

    open(out_md, "w").write("\n".join(md))
    print("wrote", out_md)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
