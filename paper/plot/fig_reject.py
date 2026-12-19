"""Fig. 3 (figs/fig_reject.pdf): rejection, simulated, chunked-prefill design.

(a) chats on time (rejected chats count as missed), (b) 99th-percentile first-token latency
of the chats that were served, whole run, log scale; versus offered load (90-150%).
Class-Priority and EDF-Triage (dashed) against their +Reject versions (solid).
Data: sched == "sarathi"; Class-Priority / EDF-Triage from results/final/w1_main.jsonl,
Class-Priority+Reject / EDF-Reject from results/final/w2_reject.jsonl; metrics
chat_ontime_mid (middle 60%) and p99_chat_ttft_served (seconds), mean of the 3 seeds
(same numbers as week2_summary.md and the reject table).
In (a) EDF-Triage is within 0.25 points of EDF-Reject, so there it is drawn wide (lw 3.6, ms 6.5)
underneath a thin EDF-Reject (lw 0.9); the legend uses the panel (b) line styles.

usage: python3 fig_reject.py   (env SLACKSCHED_RESULTS / SLACKSCHED_FIGS override paths)
"""
import json
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.ticker import NullLocator, PercentFormatter  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.environ.get("SLACKSCHED_RESULTS", os.path.join(HERE, "..", "..", "results", "final"))
FIGS = os.environ.get("SLACKSCHED_FIGS", os.path.join(HERE, "..", "figs"))

# The PDF is printed at 0.78\textwidth (365.04 bp wide), i.e. scaled by
# 365.04/416.62; font sizes are given at print size (P = printed pt) so every text is >= 7 pt on paper.
P = 416.621484375 / 365.04

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 7.8 * P, "axes.titlesize": 7.8 * P, "axes.labelsize": 7.8 * P,
    "xtick.labelsize": 7.2 * P, "ytick.labelsize": 7.2 * P, "legend.fontsize": 7.2 * P,
    "axes.linewidth": 0.6, "xtick.major.width": 0.6, "ytick.major.width": 0.6,
    "xtick.major.size": 3, "ytick.major.size": 3,
    "axes.spines.top": False, "axes.spines.right": False,
    "legend.frameon": False, "pdf.fonttype": 42,
})

# policy, label, colour, marker, linestyle, source file
SERIES = [
    ("class", "Class-Priority", "#3b6fb6", "s", "--", "w1_main.jsonl"),
    ("class_reject", "Class-Priority+Reject", "#8fb3e0", "s", "-", "w2_reject.jsonl"),
    ("edf_triage", "EDF-Triage", "#e08a00", "P", "--", "w1_main.jsonl"),
    ("edf_reject", "EDF-Reject", "#6a2c91", "X", "-", "w2_reject.jsonl"),
]
LOADS = [0.9, 1.0, 1.2, 1.5]
METRICS = ["chat_ontime_mid", "p99_chat_ttft_served"]


def load_jsonl(name):
    d = pd.DataFrame([json.loads(line) for line in open(os.path.join(RESULTS, name))])
    if "error" in d:
        d = d[d["error"].isna()]
    if "p99_chat_ttft_served" not in d:
        # w1_main predates the served-only key; its orders never reject, so the two agree
        d["p99_chat_ttft_served"] = d["p99_chat_ttft"]
    return d[d["sched"] == "sarathi"]


data = {f: load_jsonl(f) for f in {s[5] for s in SERIES}}
mean = {pol: data[f][data[f]["strategy"] == pol].groupby("load")[METRICS].mean()
        for pol, _, _, _, _, f in SERIES}

# Fixed page width and axes boxes (pt) so the panels line up; TOP / BOT pt of blank margin are cut off
# the top / bottom of the page (y positions below are in uncropped-page points).
W, H0 = 416.621484375, 207.977859375
TOP, BOT = 8.88, 4.85
H = H0 - TOP - BOT
# DX shifts every element sideways so the drawn content has equal blank margins left and right.
DX = 1.56
fig = plt.figure(figsize=(W / 72, H / 72))
boxes = [(46.721484375, 33.705859375, 156.3362068966, 133.056),
         (253.0852774784, 33.705859375, 156.3362068966, 133.056)]
titles = ["Chat first token on time", "Slowest 1% of served chats"]
ylabels = ["Chats on time", "p99 first-token latency"]
letters = [("a", 18.5809671336), ("b", 224.9447602371)]

handles = []
for k, (x0, y0, w, h) in enumerate(boxes):
    ax = fig.add_axes([(x0 + DX) / W, (y0 - BOT) / H, w / W, h / H])
    for pol, lab, col, mk, ls, _ in SERIES:
        s = mean[pol].loc[LOADS, METRICS[k]]
        lw, ms = 1.2, 3.5
        if k == 0 and pol == "edf_triage":
            lw, ms = 3.6, 6.5
        elif k == 0 and pol == "edf_reject":
            lw = 0.9
        (ln,) = ax.plot([100 * ld for ld in LOADS], s.values, color=col, marker=mk, ls=ls, lw=lw,
                        ms=ms, mew=1.0, label=lab)
        if k == 1:
            handles.append(ln)
    ax.set_xticks([90, 100, 120, 150])
    if k == 0:
        ax.set_ylim(0.5, 1.0)
        ax.set_yticks([0.5, 0.6, 0.7, 0.8, 0.9, 1.0])
        ax.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    else:
        ax.set_yscale("log")
        ax.set_yticks([1, 10, 60, 600], ["1 s", "10 s", "1 min", "10 min"])
        ax.yaxis.set_minor_locator(NullLocator())
    ax.set_xlabel("Offered load (% of capacity)")
    ax.set_ylabel(ylabels[k])
    ax.set_title(titles[k], loc="left")
    ax.text((letters[k][1] + DX) / W, (171.825323125 - BOT) / H, letters[k][0], transform=fig.transFigure, fontsize=8.5 * P,
            fontweight="bold")

fig.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5 + DX / W, (H0 - 10.4 - BOT) / H), ncol=4,
           handlelength=2.2, borderaxespad=0, borderpad=0)

os.makedirs(FIGS, exist_ok=True)
out = os.path.join(FIGS, "fig_reject.pdf")
fig.savefig(out)
print("wrote", os.path.abspath(out))
