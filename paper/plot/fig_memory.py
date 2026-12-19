"""Fig. 4 (figs/fig_memory.pdf): small KV cache, simulated, chunked-prefill design.

Chats on time vs offered load (% of full-memory capacity) for Class-Priority and EDF-Triage
with a 2,048-block (32,768-token) KV cache and the default preemption victim (latest
arrival), solid; the same orders with the full cache, dotted.
Data: small cache = results/final/w2_memory.jsonl, sched == "sarathi", num_blocks == 2048,
victim == "latest" (70/85/100/120%); full cache = results/final/w1_main.jsonl,
sched == "sarathi" (70/100/120%; w1_main has no 85% run). Metric chat_ontime_mid (middle
60%), mean of the 3 seeds (same numbers as the 2,048-block table in week2_summary.md).

usage: python3 fig_memory.py   (env SLACKSCHED_RESULTS / SLACKSCHED_FIGS override paths)
"""
import json
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.ticker import PercentFormatter  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.environ.get("SLACKSCHED_RESULTS", os.path.join(HERE, "..", "..", "results", "final"))
FIGS = os.environ.get("SLACKSCHED_FIGS", os.path.join(HERE, "..", "figs"))

# The PDF is printed at 0.86\columnwidth (193.50 bp wide), i.e. scaled by
# 193.50/233.85; font sizes are given at print size (P = printed pt) so every text is >= 7 pt on paper.
P = 233.845546875 / 193.5

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 7.8 * P, "axes.titlesize": 7.8 * P, "axes.labelsize": 7.8 * P,
    "xtick.labelsize": 7.2 * P, "ytick.labelsize": 7.2 * P, "legend.fontsize": 7.2 * P,
    "axes.linewidth": 0.6, "xtick.major.width": 0.6, "ytick.major.width": 0.6,
    "xtick.major.size": 3, "ytick.major.size": 3,
    "axes.spines.top": False, "axes.spines.right": False,
    "legend.frameon": False, "pdf.fonttype": 42,
})

# policy, label, colour, marker
SERIES = [("class", "Class-Priority", "#3b6fb6", "s"), ("edf_triage", "EDF-Triage", "#e08a00", "P")]
SMALL_LOADS = [0.7, 0.85, 1.0, 1.2]
FULL_LOADS = [0.7, 1.0, 1.2]
GREY = "#555555"


def load_jsonl(name):
    d = pd.DataFrame([json.loads(line) for line in open(os.path.join(RESULTS, name))])
    if "error" in d:
        d = d[d["error"].isna()]
    return d[d["sched"] == "sarathi"]


m = load_jsonl("w2_memory.jsonl")
m = m[(m["num_blocks"] == 2048) & (m["victim"] == "latest")]
small = m.groupby(["strategy", "load"])["chat_ontime_mid"].mean()
full = load_jsonl("w1_main.jsonl").groupby(["strategy", "load"])["chat_ontime_mid"].mean()

# Fixed page size and axes box (pt) so the figure prints at the paper's column width.
W, H = 233.845546875, 162.873859375
fig = plt.figure(figsize=(W / 72, H / 72))
ax = fig.add_axes([46.721484375 / W, 33.705859375 / H, 175.77 / W, 121.968 / H])
handles = []
for pol, lab, col, mk in SERIES:
    (ln,) = ax.plot([100 * ld for ld in SMALL_LOADS], [small[(pol, ld)] for ld in SMALL_LOADS], color=col,
                    marker=mk, ls="-", lw=1.2, ms=3.5, mew=1.0, label=lab)
    ax.plot([100 * ld for ld in FULL_LOADS], [full[(pol, ld)] for ld in FULL_LOADS], color=col, ls=":", lw=1.0)
    handles.append(ln)
handles += [Line2D([], [], color=GREY, ls="-", lw=1.2, label="small KV cache"),
            Line2D([], [], color=GREY, ls=":", lw=1.0, label="full KV cache")]
ax.set_xticks([70, 80, 90, 100, 110, 120])
# room below the Class-Priority line for the legend
ax.set_ylim(0.0, 1.02)
ax.set_yticks([0.0, 0.2, 0.4, 0.6, 0.8, 1.0])
ax.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
ax.set_xlabel("Offered load (% of full-memory capacity)")
ax.set_ylabel("Chats on time")
ax.legend(handles=handles, loc="lower left", handlelength=1.8, borderaxespad=0.3)

os.makedirs(FIGS, exist_ok=True)
out = os.path.join(FIGS, "fig_memory.pdf")
fig.savefig(out)
print("wrote", os.path.abspath(out))
