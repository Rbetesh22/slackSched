"""Fig. 7 (figs/fig_real.pdf): real A100 (vLLM, Llama-3-8B, 1,500 requests per run).

(a) chats on time vs offered load for FCFS, Class-Priority, EDF, EDF-Reject: real runs
(solid, filled markers, mean of 3 runs) and the simulator at the same relative load
(dotted, open markers); light bands = min-max over the real runs, thin whiskers = min-max over
the simulated runs.  (b) every policy at 100% and 120% load: bars = mean of 3 runs,
dots = single runs.  Metric: chat first token on time over the middle 60% of arrivals.

Data
  real: ../scripts/rescore.csv (column chat_on), rows with n == 1500.  The re-run
        in slacksched_realgpu_extra/ of a (policy, load, seed) that already has a run in
        the main result sets (only edf_reject 120% seed 1) is dropped, as in
        real_summary.csv; slack_edf is not plotted.
  sim:  results/final/w1_main.jsonl, w2_reject.jsonl and w4_arrivals.jsonl, sched ==
        "sarathi", arrivals == "poisson", chat_ontime_mid, mean over every run of the policy
        and load in those files (6 runs where two files have it: FCFS / Class-Priority at
        70, 100, 120% from w1+w4, EDF-Reject at 100, 120% from w2+w4; 3 otherwise).
        There is no simulated EDF run at 85%.

usage: python3 fig_real.py
  env SLACKSCHED_REAL (rescore.csv), SLACKSCHED_RESULTS (sim jsonl dir), SLACKSCHED_FIGS
"""
import json
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.legend_handler import HandlerTuple  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402
from matplotlib.ticker import PercentFormatter  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
REAL = os.environ.get("SLACKSCHED_REAL", os.path.join(HERE, "..", "scripts", "rescore.csv"))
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

PURPLE = "#6a2c91"
# policy, label, colour, extra bar style (panel b)
POLICIES = [
    ("fcfs", "FCFS", "#9a9a9a", {"hatch": "xxx", "hatchcolor": "white"}),
    ("class", "Class-Priority", "#3b6fb6", {}),
    ("edf", "EDF", "#e9b35c", {}),
    ("tiers", "SlackSched-Tiers", "#8c5a3c", {"hatch": "..", "hatchcolor": "white"}),
    ("llf", "SlackSched-LLF", "#b8876a", {"hatch": "\\\\\\\\", "hatchcolor": "white"}),
    ("edf_triage", "EDF-Triage", "#e08a00", {}),
    ("edf_reject", "EDF-Reject", PURPLE, {}),
    ("edf_reject_cap", "EDF-Reject+Cap", "#c9a3e0", {"hatch": "///", "edgecolor": PURPLE}),
]
COLOR = {p: c for p, _, c, _ in POLICIES}
# panel (a): policy, marker; sim marker size / edge width overrides
LINES = [("fcfs", "o"), ("class", "s"), ("edf", "^"), ("edf_reject", "X")]
SIM_MS = {"X": (5.0, 0.7)}
LOADS = [0.7, 0.85, 1.0, 1.2]

# ---- real runs
r = pd.read_csv(REAL)
r = r[r["n"] == 1500].copy()
r["extra"] = r["file"].str.contains("realgpu_extra/")
key = ["policy", "load", "seed"]
has_main = r[~r["extra"]].set_index(key).index
r = r[~(r["extra"] & r.set_index(key).index.isin(has_main))]
assert not r.duplicated(key).any()
runs = r.groupby(["policy", "load"])["chat_on"].apply(list)
real = r.groupby(["policy", "load"])["chat_on"].mean()


# ---- simulator
def load_jsonl(name):
    d = pd.DataFrame([json.loads(line) for line in open(os.path.join(RESULTS, name))])
    if "error" in d:
        d = d[d["error"].isna()]
    return d[(d["sched"] == "sarathi") & (d["arrivals"] == "poisson")]


s = pd.concat([load_jsonl(f) for f in ("w1_main.jsonl", "w2_reject.jsonl", "w4_arrivals.jsonl")])
sg = s.groupby(["strategy", "load"])["chat_ontime_mid"]
sim, sim_lo, sim_hi = sg.mean(), sg.min(), sg.max()

# Fixed page width and axes boxes (pt) so the panels line up; TOP / BOT pt of blank margin are cut off
# the top / bottom of the page (y positions below are in uncropped-page points).
W, H0 = 416.621484375, 225.905859375
TOP, BOT = 8.88, 4.66
H = H0 - TOP - BOT
# DX shifts every element sideways so the drawn content has equal blank margins left and right.
DX = 1.69
# left edges (points) of the legend above (a) and the legend above (b)
LEG_A_X, LEG_B_X = 24.0, 226.0
fig = plt.figure(figsize=(W / 72, H / 72))
ax_a = fig.add_axes([(46.721484375 + DX) / W, (33.705859375 - BOT) / H, 137.1914893617 / W, 138.6 / H])
ax_b = fig.add_axes([(224.2129737367 + DX) / W, (33.705859375 - BOT) / H, 185.2085106383 / W, 138.6 / H])

# ---- (a) real vs simulated
for pol, mk in LINES:
    col = COLOR[pol]
    y = [real[(pol, ld)] for ld in LOADS]
    ax_a.plot([100 * ld for ld in LOADS], y, color=col, marker=mk, ls="-", lw=1.3, ms=3.5, mew=1.0)
    ax_a.fill_between([100 * ld for ld in LOADS], [min(runs[(pol, ld)]) for ld in LOADS],
                      [max(runs[(pol, ld)]) for ld in LOADS], color=col, alpha=0.12, lw=0, zorder=1)
    ls_ = [ld for ld in LOADS if (pol, ld) in sim.index]
    ms, mew = SIM_MS.get(mk, (3.0, 1.0))
    ax_a.vlines([100 * ld for ld in ls_], [sim_lo[(pol, ld)] for ld in ls_], [sim_hi[(pol, ld)] for ld in ls_],
                color=col, lw=0.7, zorder=1.5)
    ax_a.plot([100 * ld for ld in ls_], [sim[(pol, ld)] for ld in ls_], color=col, marker=mk, ls=":",
              lw=1.0, ms=ms, mew=mew, mfc="white")
ax_a.set_ylim(-0.03, 1.03)
ax_a.set_xticks([70, 85, 100, 120])
ax_a.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
ax_a.set_xlabel("Offered load (% of capacity)", labelpad=4.234)
ax_a.set_ylabel("Chats on time", labelpad=4.287)
ax_a.set_title("Real vs simulated", loc="left")
KEY_GREY = "#555555"
ax_a.legend([(Patch(facecolor=KEY_GREY, alpha=0.12, lw=0),
              Line2D([], [], color=KEY_GREY, ls="-", lw=1.3, marker="o", ms=3.5, mew=1.0)),
             Line2D([], [], color=KEY_GREY, ls=":", lw=1.0, marker="o", ms=3.0, mew=1.0, mfc="white")],
            ["Real", "Simulated"], handler_map={tuple: HandlerTuple(ndivide=1)}, loc="lower left",
            handlelength=2.0, handletextpad=0.6, labelspacing=0.3, borderaxespad=0.3, borderpad=0)

# ---- (b) every policy at 100% and 120%
GROUPS = [1.0, 1.2]
x = np.arange(len(GROUPS))
step = 0.105
bw = 0.95 * step
for j, (pol, lab, col, kw) in enumerate(POLICIES):
    xs = x + (j - (len(POLICIES) - 1) / 2) * step
    vals = [real[(pol, g)] for g in GROUPS]
    style = {"edgecolor": col, "linewidth": 0.6, **kw}
    hcol = style.pop("hatchcolor", None)
    if hcol is None:
        ax_b.bar(xs, vals, bw, color=col, label=lab, **style)
    else:
        # hatch in a colour other than the edge (Matplotlib < 3.11 has no hatchcolor):
        # plain bar first, then an unfilled hatch-only bar on top (same in the legend).
        hatch = style.pop("hatch")
        ax_b.bar(xs, vals, bw, color=col, **style)
        ax_b.bar(xs, vals, bw, fill=False, hatch=hatch, edgecolor=hcol, linewidth=0)
    for xi, g in zip(xs, GROUPS):
        v = runs[(pol, g)]
        ax_b.scatter([xi] * len(v), v, s=6, color="black", alpha=0.6, lw=0, zorder=3)
    if pol == "fcfs" and real[(pol, 1.2)] == 0:
        ax_b.text(xs[1] + bw / 2, 0.017, "0%", ha="right", va="bottom", fontsize=7.2 * P, color="#666666")
ax_b.set_ylim(0, 1.0)
ax_b.set_yticks([0, 0.2, 0.4, 0.6, 0.8, 1.0])
ax_b.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
ax_b.set_xticks(x, [f"{round(100 * g)}% load" for g in GROUPS])
ax_b.set_title("Every policy on the real A100", loc="left")

fig.text((22.0270162899 + DX) / W, (177.480203125 - BOT) / H, "a", fontsize=8.5 * P, fontweight="bold")
fig.text((201.9879524601 + DX) / W, (177.480203125 - BOT) / H, "b", fontsize=8.5 * P, fontweight="bold")



class Overlay(tuple):
    """Legend handles drawn on top of each other (a plain tuple is drawn side by side)."""


MARKER = dict(LINES)
handles, labels = [], []
for pol, lab, col, kw in [p for p in POLICIES if p[0] in MARKER] + [p for p in POLICIES if p[0] not in MARKER]:
    kw = dict(kw)
    hcol = kw.pop("hatchcolor", None)
    hatch = kw.pop("hatch", None)
    base = Patch(facecolor=col, edgecolor=kw.get("edgecolor", col), linewidth=0.6,
                 hatch=None if hcol else hatch)
    patch = base if hcol is None else Overlay((base, Patch(fill=False, hatch=hatch, edgecolor=hcol, linewidth=0)))
    if pol in MARKER:
        patch = (patch, Line2D([], [], color=col, ls="-", lw=1.3, marker=MARKER[pol], ms=3.5, mew=1.0))
    handles.append(patch)
    labels.append(lab)
LEG = dict(handler_map={Overlay: HandlerTuple(ndivide=1), tuple: HandlerTuple(ndivide=None, pad=0.5)}, loc="upper left", ncol=2, labelspacing=0.53125,
           handletextpad=0.8, columnspacing=1.0, borderaxespad=0, borderpad=0)
fig.legend(handles[:4], labels[:4], bbox_to_anchor=(LEG_A_X / W, (215.51 - BOT) / H), handlelength=3.4, **LEG)
fig.legend(handles[4:], labels[4:], bbox_to_anchor=(LEG_B_X / W, (215.51 - BOT) / H), handlelength=1.2, **LEG)

os.makedirs(FIGS, exist_ok=True)
out = os.environ.get("SLACKSCHED_OUT", os.path.join(FIGS, "fig_real.pdf"))
fig.savefig(out)
print("wrote", os.path.abspath(out))
