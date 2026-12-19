"""Fig. 5 (figs/fig_gpus.pdf): two simulated GPUs at 100% load, separate vs shared.

Left: chats on time; right: batch on time; x = chat share of traffic (20/50/80%).
Data: results/final/w3_gpus.jsonl, strategy == "edf_reject", load == 1.0, route
"separate" / "shared"; metrics chat_ontime_mid / batch_ontime_mid (middle 60%), mean of
the 3 seeds (same numbers as the 100% column of the gpus table).

usage: python3 fig_gpus.py   (env SLACKSCHED_RESULTS / SLACKSCHED_FIGS override paths)
"""
import json
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.ticker import PercentFormatter  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.environ.get("SLACKSCHED_RESULTS", os.path.join(HERE, "..", "..", "results", "final"))
FIGS = os.environ.get("SLACKSCHED_FIGS", os.path.join(HERE, "..", "figs"))

# The PDF is printed at scale=0.9 (195.02 bp wide);
# font sizes are given at print size (P = printed pt) so every text is >= 7 pt on paper.
P = 1 / 0.9

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 7.8 * P, "axes.titlesize": 7.8 * P, "axes.labelsize": 7.8 * P,
    "xtick.labelsize": 7.2 * P, "ytick.labelsize": 7.2 * P, "legend.fontsize": 7.2 * P,
    "axes.linewidth": 0.6, "xtick.major.width": 0.6, "ytick.major.width": 0.6,
    "xtick.major.size": 3, "ytick.major.size": 3,
    "axes.spines.top": False, "axes.spines.right": False,
    "legend.frameon": False, "pdf.fonttype": 42,
})

ROUTES = [("separate", "Separate (chat GPU + batch GPU)", "#bdbdbd"),
          ("shared", "Shared (both GPUs take both)", "#6a2c91")]
FRACS = [0.2, 0.5, 0.8]

d = pd.DataFrame([json.loads(line) for line in open(os.path.join(RESULTS, "w3_gpus.jsonl"))])
if "error" in d:
    d = d[d["error"].isna()]
d = d[(d["strategy"] == "edf_reject") & (d["load"] == 1.0)]
mean = d.groupby(["route", "chat_frac"])[["chat_ontime_mid", "batch_ontime_mid"]].mean()

# Fixed page width and axes boxes (pt) so the panels line up; TOP / BOT pt of blank margin are cut off
# the top / bottom of the page (y positions below are in uncropped-page points).
W, H0 = 216.685625, 189.545859
TOP, BOT = 8.88, 7.05
H = H0 - TOP - BOT
# DX shifts every element sideways so the drawn content has equal blank margins left and right.
DX = 0.78
fig = plt.figure(figsize=(W / 72, H / 72))
boxes = [(33.715625, 33.705859, 82.9103773585, 110.88), (126.5752476415, 33.705859, 82.9103773585, 110.88)]
titles = ["Chats on time", "Batch on time"]
metrics = ["chat_ontime_mid", "batch_ontime_mid"]
x = np.arange(len(FRACS))
bw = 0.36

for k, (x0, y0, w, h) in enumerate(boxes):
    ax = fig.add_axes([(x0 + DX) / W, (y0 - BOT) / H, w / W, h / H])
    for j, (route, lab, col) in enumerate(ROUTES):
        vals = [mean.loc[(route, f), metrics[k]] for f in FRACS]
        ax.bar(x + (j - 0.5) * bw, vals, bw, color=col, lw=0, label=lab)
    ax.set_ylim(0, 1.05)
    ax.set_yticks([0, 0.2, 0.4, 0.6, 0.8, 1.0])
    ax.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    if k == 1:
        ax.tick_params(labelleft=False)
    ax.set_xticks(x, [f"{round(100 * f)}%" for f in FRACS])
    ax.set_xlabel("Chat share")
    ax.set_title(titles[k], loc="left")
    if k == 0:
        handles, labels = ax.get_legend_handles_labels()

fig.legend(handles, labels, loc="upper left", bbox_to_anchor=((39.635938 + DX) / W, (179.15 - BOT) / H), labelspacing=0.53125,
           handlelength=2.0, handletextpad=0.8, borderaxespad=0, borderpad=0)

os.makedirs(FIGS, exist_ok=True)
out = os.path.join(FIGS, "fig_gpus.pdf")
fig.savefig(out)
print("wrote", os.path.abspath(out))
