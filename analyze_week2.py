"""Week 2 summaries: turning requests away (item 2) and who gets kicked out when memory runs out (item 4, RQ3).

Same scoring as analyze_final.py: middle 60% of arrivals. A turned-away request counts as missed.
FCFS, class priority and EDF + triage at full memory come from w1_main (same settings).

usage: python analyze_week2.py <results_dir> <out.md>
"""
import json
import os
import sys

import numpy as np
import pandas as pd

NAMES = {"fcfs": "FCFS", "class": "Class priority", "class_reject": "Class priority + turn away",
         "edf_triage": "EDF + triage (move to back)", "edf_reject": "EDF + turn away"}
SCHED = {"vllm": "old vLLM design", "sarathi": "newer design (chunked prefill)"}
VICT = {"latest": "latest arrival (vLLM default)", "batch_first": "batch first", "cheapest": "batch first, least work done"}


def load(path):
    if not os.path.exists(path):
        return pd.DataFrame()
    d = pd.DataFrame([json.loads(l) for l in open(path)])
    if "error" in d:
        d = d[d["error"].isna()]
    return d


def pct(x):
    return "" if pd.isna(x) else f"{100 * x:.0f}%"


def secs(x):
    return "" if pd.isna(x) or not np.isfinite(x) else (f"{x:.1f} s" if x < 60 else f"{x / 60:.1f} min")


def table(rows, header):
    out = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def main(rdir, out_md):
    md = []
    w1 = load(os.path.join(rdir, "w1_main.jsonl"))
    rj = load(os.path.join(rdir, "w2_reject.jsonl"))
    if len(rj):
        base = w1[w1["strategy"].isin(["fcfs", "class", "edf_triage"]) & w1["load"].isin(rj["load"].unique())].copy()
        for c in ["chat_rejected_mid", "batch_rejected_mid", "chat_rejected", "batch_rejected"]:
            base[c] = 0.0
        base["p99_chat_ttft_served"] = base["p99_chat_ttft"]
        d = pd.concat([base, rj], ignore_index=True)
        a = d.groupby(["sched", "strategy", "load"]).mean(numeric_only=True)
        n = d.groupby(["sched", "strategy", "load"]).size()
        md.append("## Item 2: turning requests away when overloaded\n")
        md.append(f"Runs per point: {n.min()}–{n.max()}. Turned-away requests count as missed.\n")
        for sch in ["sarathi", "vllm"]:
            rows = []
            for s in NAMES:
                for l in sorted(d["load"].unique()):
                    k = (sch, s, l)
                    if k in a.index:
                        r = a.loc[k]
                        rows.append([NAMES[s], f"{int(round(100 * l))}%", pct(r.chat_ontime_mid), pct(r.chat_rejected_mid),
                                     pct(r.batch_ontime_mid), pct(r.batch_rejected_mid), secs(r.p99_chat_ttft_served),
                                     f"{pct(r.chat_ontime_first1k)} / {pct(r.chat_ontime_last1k)}"])
            md.append(f"### {SCHED[sch]}\n")
            md.append(table(rows, ["Policy", "Load", "Chat on time", "Chat turned away", "Batch on time",
                                   "Batch turned away", "Slowest 1% of served chats", "Chat on time, first / last 1k"]) + "\n")

    mm = load(os.path.join(rdir, "w2_memory.jsonl"))
    if len(mm):
        a = mm.groupby(["sched", "num_blocks", "strategy", "victim", "load"]).mean(numeric_only=True)
        n = mm.groupby(["sched", "num_blocks", "strategy", "victim", "load"]).size()
        full = w1.groupby(["sched", "strategy", "load"]).mean(numeric_only=True) if len(w1) else None
        md.append("## Item 4 (RQ3): memory runs out, who gets kicked out\n")
        md.append(f"Runs per point: {n.min()}–{n.max()}. Memory = KV-cache blocks of 16 tokens "
                  "(2,048 blocks = 32,768 tokens; 4,096 = 65,536). Load = share of full-memory capacity. "
                  "Thrown-away work = tokens already processed by kicked-out requests, which must be redone.\n")
        for sch in ["sarathi", "vllm"]:
            for nb in sorted(mm["num_blocks"].unique()):
                rows = []
                for s in ["class", "edf_triage"]:
                    for l in sorted(mm["load"].unique()):
                        for v in VICT:
                            k = (sch, nb, s, v, l)
                            if k not in a.index:
                                continue
                            r = a.loc[k]
                            fm = ""
                            if full is not None and (sch, s, l) in full.index:
                                fm = pct(full.loc[(sch, s, l)].chat_ontime_mid) if v == "latest" else ""
                            kicked_chat = r.kicked_chat / r.kickouts if r.kickouts else np.nan
                            rows.append([NAMES.get(s, s), f"{int(round(100 * l))}%", VICT[v], pct(r.chat_ontime_mid),
                                         pct(r.batch_ontime_mid), f"{r.kickouts:.0f}", pct(kicked_chat),
                                         f"{r.wasted_tokens / 1000:.0f}k", f"{r.n / r.makespan:.2f}", fm])
                md.append(f"### {SCHED[sch]}, {nb:,} blocks\n")
                md.append(table(rows, ["Policy", "Load", "Who gets kicked out", "Chat on time", "Batch on time",
                                       "Kick-outs per run", "of them chats", "Thrown-away work (tokens)",
                                       "Finished req/s", "Chat on time, full memory"]) + "\n")
    open(out_md, "w").write("\n".join(md))
    print("wrote", out_md)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
