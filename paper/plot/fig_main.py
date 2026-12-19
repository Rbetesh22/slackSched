"""Fig. 2 (figs/fig_main.pdf): chunked-prefill design, simulated, seven queue orders.

(a) chat first token on time, (b) batch finished within 120 s, versus offered load.
Data: results/final/w1_main.jsonl, sched == "sarathi"; metrics chat_ontime_mid /
batch_ontime_mid (middle 60% of arrivals), mean of the 3 seeds; light bands = min-max over the seeds.

Every series has its own marker and dash pattern, and EDF-Triage is thicker with hollow
markers, so the lines can be told apart in grayscale.

usage: python3 fig_main.py   (env SLACKSCHED_RESULTS / SLACKSCHED_FIGS override paths)
"""
import json
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.ticker import PercentFormatter  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.environ.get("SLACKSCHED_RESULTS", os.path.join(HERE, "..", "..", "results", "final"))
FIGS = os.environ.get("SLACKSCHED_FIGS", os.path.join(HERE, "..", "figs"))

# The PDF is printed at 0.86\textwidth (402.48 bp wide), i.e. scaled by
# 402.48/474.82; font sizes are given at print size (P = printed pt) so every text is >= 7 pt on paper.
P = 474.825 / 402.48

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 7.8 * P, "axes.titlesize": 7.8 * P, "axes.labelsize": 7.8 * P,
    "xtick.labelsize": 7.2 * P, "ytick.labelsize": 7.2 * P, "legend.fontsize": 7.2 * P,
    "axes.linewidth": 0.6, "xtick.major.width": 0.6, "ytick.major.width": 0.6,
    "xtick.major.size": 3, "ytick.major.size": 3,
    "axes.spines.top": False, "axes.spines.right": False,
    "legend.frameon": False, "pdf.fonttype": 42,
})

# policy, label, colour, marker, linestyle
# Each series has its own dash pattern so the lines stay apart when printed in grayscale.
SERIES = [
    ("fcfs", "FCFS", "#9a9a9a", "o", ":"),
    ("class", "Class-Priority", "#3b6fb6", "s", "-"),
    ("sjf", "SJF", "#5aa39a", "v", "-."),
    ("edf", "EDF", "#e9b35c", "^", (0, (4, 1.5))),
    ("tiers", "SlackSched-Tiers", "#8c5a3c", "D", "-"),
    ("llf", "SlackSched-LLF", "#b8876a", "*", (0, (1.5, 1))),
    ("edf_triage", "EDF-Triage", "#e08a00", "P", "-"),
]
MS = {"*": 5.5}  # star slightly larger so its shape reads at print size
# EDF-Triage is the main result: thicker line, hollow markers.
LW = {"edf_triage": 1.9}
MFC = {"edf_triage": "white"}

d = pd.DataFrame([json.loads(line) for line in open(os.path.join(RESULTS, "w1_main.jsonl"))])
if "error" in d:
    d = d[d["error"].isna()]
d = d[d["sched"] == "sarathi"]
g = d.groupby(["strategy", "load"])[["chat_ontime_mid", "batch_ontime_mid"]]
mean, lo, hi = g.mean(), g.min(), g.max()

# Fixed page size and axes boxes (pt) so the panels line up and print at the paper's text width.
W, H = 474.825, 215.106
fig = plt.figure(figsize=(W / 72, H / 72))
boxes = [(61.9125, 33.705859, 156.336207, 138.6), (268.276293, 33.705859, 156.336207, 138.6)]
titles = ["Chat requests: first token on time", "Batch requests: finished on time"]
metrics = ["chat_ontime_mid", "batch_ontime_mid"]
letters = [("a", 33.771983), ("b", 240.135776)]

handles = []
for k, (x0, y0, w, h) in enumerate(boxes):
    ax = fig.add_axes([x0 / W, y0 / H, w / W, h / H])
    ax.axvline(100, color="#bbbbbb", lw=0.6, ls=":")
    for pol, lab, col, mk, ls in SERIES:
        s = mean.loc[pol][metrics[k]]
        ax.fill_between(100 * s.index.values, lo.loc[pol][metrics[k]].values, hi.loc[pol][metrics[k]].values,
                        color=col, alpha=0.2, lw=0, zorder=1)
        (ln,) = ax.plot(100 * s.index.values, s.values, color=col, marker=mk, ls=ls, lw=LW.get(pol, 1.2),
                        ms=MS.get(mk, 3.5), mew=1.0, mfc=MFC.get(pol, col), label=lab)
        if k == 0:
            handles.append(ln)
    ax.set_ylim(-0.03, 1.03)
    ax.set_xticks([60, 80, 100, 120, 140])
    ax.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    ax.set_xlabel("Offered load (% of capacity)")
    if k == 0:
        ax.set_ylabel("On time (middle 60%)")
    ax.set_title(titles[k], loc="left")
    fig.text(letters[k][1] / W, 177.480203 / H, letters[k][0], fontsize=8.5 * P, fontweight="bold")

fig.legend(handles=handles, loc="center", bbox_to_anchor=(0.5, 200.83 / H), ncol=7,
           handlelength=1.4, handletextpad=0.5, columnspacing=0.75, borderaxespad=0)

os.makedirs(FIGS, exist_ok=True)
out = os.path.join(FIGS, "fig_main.pdf")
fig.savefig(out)
print("wrote", os.path.abspath(out))
