"""Fig. 8 (figs/fig_cap.pdf): batch cap on the real A100 (vLLM, Llama-3-8B).

(a) chats at 120% load, EDF-Reject vs EDF-Reject+Cap (cap 32 outstanding batch requests):
on time, rejected, fully on time (first token on time and TPOT <= 50 ms); bars = mean of
the 3 runs, middle 60% of arrivals.  (b) chats on time in the first and last third of a
4,000-request run at 120% load, one run each for EDF, EDF-Triage, EDF-Reject, EDF-Reject+Cap
(Tab. long; batch on time and Class-Priority, 47/42%, are reported there, not plotted, so the
legend fits).

Data
  (a) ../scripts/rescore.csv (override with SLACKSCHED_REAL), rows with n == 1500,
      load == 1.2, policy edf_reject / edf_reject_cap; columns chat_on, chat_rej,
      chat_full_mid.  rescore.csv already drops the slacksched_realgpu_extra re-run of
      edf_reject 120% seed 1, so EDF-Reject is the 3 main runs.
  (b) the raw 4,000-request runs poisson_<policy>_L1.2_s1_n4000.jsonl: EDF-Reject and
      EDF-Reject+Cap in results/real/extra/ (override with
      SLACKSCHED_LONG); plain EDF (slack_edf, our scheduler class) and EDF-Triage in
      results/real/long/ (override with SLACKSCHED_LONG_B).  Scored by realgpu/score.py
      (chat_ontime_first3rd / chat_ontime_last3rd), as in Tab. long: EDF 50/0% (the zero bar is labelled "0%"), EDF-Triage 62/54%, EDF-Reject 61/68%,
      EDF-Reject+Cap 76/77%.

usage: python3 fig_cap.py
  env SLACKSCHED_REAL (rescore.csv), SLACKSCHED_LONG, SLACKSCHED_LONG_B (dirs of the n4000 runs),
  SLACKSCHED_FIGS
"""
import os
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.ticker import PercentFormatter  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
REAL = os.environ.get("SLACKSCHED_REAL", os.path.join(HERE, "..", "scripts", "rescore.csv"))
LONG = os.environ.get("SLACKSCHED_LONG", os.path.join(HERE, "..", "..", "results", "real", "extra"))
LONG_B = os.environ.get("SLACKSCHED_LONG_B", os.path.join(HERE, "..", "..", "results", "real", "long"))
FIGS = os.environ.get("SLACKSCHED_FIGS", os.path.join(HERE, "..", "figs"))

# The PDF is printed at 0.84\columnwidth (189.00 bp wide), i.e. scaled by
# 189.00/225.32; font sizes are given at print size (P = printed pt) so every text is >= 7 pt on paper.
P = 225.324 / 189.0

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 7.8 * P, "axes.titlesize": 7.8 * P, "axes.labelsize": 7.8 * P,
    "xtick.labelsize": 7.2 * P, "ytick.labelsize": 7.2 * P, "legend.fontsize": 7.2 * P,
    "axes.linewidth": 0.6, "xtick.major.width": 0.6, "ytick.major.width": 0.6,
    "xtick.major.size": 3, "ytick.major.size": 3,
    "axes.spines.top": False, "axes.spines.right": False,
    "legend.frameon": False, "pdf.fonttype": 42,
})

PURPLE = "#6a2c91"
# policy, label, colour, extra bar style (same styles as fig_real.py)
STYLE = {
    "class": ("Class-Priority", "#3b6fb6", {}),
    "slack_edf": ("EDF", "#e9b35c", {}),
    "edf_triage": ("EDF-Triage", "#e08a00", {}),
    "edf_reject": ("EDF-Reject", PURPLE, {}),
    "edf_reject_cap": ("EDF-Reject+Cap", "#c9a3e0", {"hatch": "///", "edgecolor": PURPLE}),
}
A_POLICIES = ["edf_reject", "edf_reject_cap"]
A_METRICS = [("chat_on", "On time"), ("chat_rej", "Rejected"), ("chat_full_mid", "Fully on time")]
B_POLICIES = ["slack_edf", "edf_triage", "edf_reject", "edf_reject_cap"]
B_THIRDS = [(0, "First third"), (2, "Last third")]

# ---- (a) 1,500-request runs at 120% load
r = pd.read_csv(REAL)
r = r[(r["n"] == 1500) & (r["load"] == 1.2) & r["policy"].isin(A_POLICIES)]
assert (r.groupby("policy").size() == 3).all()
a_mean = r.groupby("policy")[[m for m, _ in A_METRICS]].mean()


# ---- (b) one 4,000-request run per policy at 120% load, scored as Tab. long
sys.path.insert(0, os.path.join(HERE, "..", "..", "realgpu"))
from score import score  # noqa: E402


def chat_on_by_third(policy):
    d = LONG_B if policy in ("slack_edf", "edf_triage") else LONG
    s = score(os.path.join(d, f"poisson_{policy}_L1.2_s1_n4000.jsonl"))
    return {0: s["chat_ontime_first3rd"], 2: s["chat_ontime_last3rd"]}


b_val = {p: chat_on_by_third(p) for p in B_POLICIES}
for p in B_POLICIES:
    print(f"(b) {p}: {b_val[p][0]:.1%} / {b_val[p][2]:.1%}")

# Fixed page size and axes boxes (pt) so the panels line up and print at the paper's column width.
W, H = 225.324, 278.6414315789
fig = plt.figure(figsize=(W / 72, H / 72))
ax_a = fig.add_axes([42.354 / W, 185.1482105263 / H, 175.77 / W, 71.9747368421 / H])
ax_b = fig.add_axes([42.354 / W, 51.9949473684 / H, 175.77 / W, 71.9747368421 / H])


def bars(ax, x, vals, pol, bw):
    lab, col, kw = STYLE[pol]
    ax.bar(x, vals, bw, color=col, label=lab, **{"edgecolor": col, "linewidth": 0.6, **kw})


x = np.arange(len(A_METRICS))
bw = 0.36
for j, pol in enumerate(A_POLICIES):
    bars(ax_a, x + (j - 0.5) * bw, [a_mean.loc[pol, m] for m, _ in A_METRICS], pol, bw)
ax_a.set_xticks(x, [lab for _, lab in A_METRICS])
ax_a.set_title("Chats, 120% load", loc="left")
ax_a.legend(loc="upper right", handlelength=1.2)

x = np.arange(len(B_THIRDS))
bw = 0.2
for j, pol in enumerate(B_POLICIES):
    xs = x + (j - (len(B_POLICIES) - 1) / 2) * bw
    vals = [b_val[pol][t] for t, _ in B_THIRDS]
    bars(ax_b, xs, vals, pol, bw)
    for xi, v in zip(xs, vals):
        if v == 0:
            ax_b.text(xi, 0.02, "0%", ha="center", va="bottom", fontsize=7.2 * P, color="#666666")
ax_b.set_xticks(x, [lab for _, lab in B_THIRDS])
ax_b.set_title("Chats on time, long run", loc="left")

for ax, letter, y in [(ax_a, "a", 263.8437753289), (ax_b, "b", 130.6905121711)]:
    ax.set_ylim(0, 1.0)
    ax.set_yticks([0, 0.2, 0.4, 0.6, 0.8, 1.0])
    ax.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    ax.text(7.2 / W, y / H, letter, transform=fig.transFigure, fontsize=8.5 * P, fontweight="bold")

handles, labels = ax_b.get_legend_handles_labels()
fig.legend(handles, labels, loc="upper left", bbox_to_anchor=(53.514 / W, 30.4 / H), ncol=2,
           handlelength=1.0, columnspacing=0.8, borderaxespad=0, borderpad=0)

os.makedirs(FIGS, exist_ok=True)
out = os.path.join(FIGS, "fig_cap.pdf")
fig.savefig(out)
print("wrote", os.path.abspath(out))
