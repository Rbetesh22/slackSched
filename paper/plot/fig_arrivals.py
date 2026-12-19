"""Fig. 6 (figs/fig_arrivals.pdf): real arrival timing at 85% load, simulated.

Chats on time for five policies under Poisson arrivals and the Splitwise conversation and
code inter-arrival traces. Data: results/final/w4_arrivals.jsonl, load == 0.85, arrivals
poisson / trace_conv / trace_code; metric chat_ontime_mid (middle 60%), mean of 3 seeds.

usage: python3 fig_arrivals.py   (env SLACKSCHED_RESULTS / SLACKSCHED_FIGS override paths)
"""
import json
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.ticker import PercentFormatter  # noqa: E402
from matplotlib.transforms import ScaledTranslation  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.environ.get("SLACKSCHED_RESULTS", os.path.join(HERE, "..", "..", "results", "final"))
FIGS = os.environ.get("SLACKSCHED_FIGS", os.path.join(HERE, "..", "figs"))

# The PDF is printed at 0.86\columnwidth (193.50 bp wide), i.e. scaled by
# 193.50/234.96; font sizes are given at print size (P = printed pt) so every text is >= 7 pt on paper.
P = 234.961172 / 193.5

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 7.8 * P, "axes.titlesize": 7.8 * P, "axes.labelsize": 7.8 * P,
    "xtick.labelsize": 7.2 * P, "ytick.labelsize": 7.2 * P, "legend.fontsize": 7.2 * P,
    "axes.linewidth": 0.6, "xtick.major.width": 0.6, "ytick.major.width": 0.6,
    "xtick.major.size": 3, "ytick.major.size": 3,
    "axes.spines.top": False, "axes.spines.right": False,
    "legend.frameon": False, "pdf.fonttype": 42, "hatch.linewidth": 0.5,
})

POLICIES = [("fcfs", "FCFS"), ("class", "Class"), ("class_reject", "Class\n+Reject"),
            ("edf_triage", "EDF-\nTriage"), ("edf_reject", "EDF-\nReject")]
# arrivals, label, colour, extra bar style
ARRIVALS = [("poisson", "Poisson", "#4d4d4d", {}),
            ("trace_conv", "Conv. trace", "#9ecae1", {}),
            ("trace_code", "Code trace", "#fdae6b", {"hatch": "//", "edgecolor": "black", "linewidth": 0.5})]

d = pd.DataFrame([json.loads(line) for line in open(os.path.join(RESULTS, "w4_arrivals.jsonl"))])
if "error" in d:
    d = d[d["error"].isna()]
d = d[(d["load"] == 0.85) & (d["sched"] == "sarathi")]
mean = d.groupby(["strategy", "arrivals"])["chat_ontime_mid"].mean()

LINESP = 1.3079

# Fixed page size and axes box (pt) so the figure prints at the paper's column width.
W, H = 234.961172, 173.411534
fig = plt.figure(figsize=(W / 72, H / 72))
ax = fig.add_axes([46.721484375 / W, 30.502734375 / H, 186.0 / W, 116.424 / H])  # wider than fig_memory's 175.77 so the tick labels do not touch
x = np.arange(len(POLICIES))
bw = 0.27
for j, (arr, lab, col, kw) in enumerate(ARRIVALS):
    vals = [mean.loc[(p, arr)] for p, _ in POLICIES]
    style = {"linewidth": 0, **kw}
    ax.bar(x + (j - 1) * bw, vals, bw, color=col, label=lab, **style)
ax.set_xlim(-0.48, len(POLICIES) - 0.52)
ax.set_ylim(0, 1.05)
ax.set_yticks([0, 0.2, 0.4, 0.6, 0.8, 1.0])
ax.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
ax.set_xticks(x, [lab for _, lab in POLICIES])
# Two-line tick labels: fixed line pitch and baseline (as laid out by Matplotlib 3.11.2).
for t in ax.get_xticklabels():
    if "\n" in t.get_text():
        t.set_linespacing(LINESP)
        t.set_transform(t.get_transform() + ScaledTranslation(0, -0.72 / 72, fig.dpi_scale_trans))
ax.set_ylabel("Chats on time")
fig.legend(loc="lower left", bbox_to_anchor=(44.651797 / W, (156.933409 - 1.68) / H), ncol=3,
           handlelength=1.2, handletextpad=0.4, columnspacing=0.7, borderaxespad=0, borderpad=0)

os.makedirs(FIGS, exist_ok=True)
out = os.path.join(FIGS, "fig_arrivals.pdf")
fig.savefig(out)
print("wrote", os.path.abspath(out))
