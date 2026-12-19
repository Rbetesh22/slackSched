"""r10 numbers: same-machine pairs (EDF-Triage vs EDF-Late), cap vs matched load, 150% vs timestamped predictions.
usage: python -I analyze_r10.py <gpukit dir> <unpacked r10_results> <pred150.json> <out dir>
Scoring and paired t intervals reuse analyze_r9.py (score.py metrics, received_share, paired).
"""
import glob
import io
import json
import os
import sys
from contextlib import redirect_stdout

kit, res, pred_path, out = sys.argv[1:5]
sys.path.insert(0, kit)
import analyze_r9 as a9  # noqa: E402
import pandas as pd  # noqa: E402

os.makedirs(out, exist_ok=True)
COLS = ["chat_ontime_mid", "batch_ontime_mid", "chat_rejected_mid", "chat_ontime_first3rd", "chat_ontime_last3rd",
        "median_tpot_ms"]
files = [f for f in glob.glob(os.path.join(res, "*", "poisson_*.jsonl")) if not f.endswith(".steps.jsonl")]
df = a9.score_files(files, lambda f: os.path.basename(os.path.dirname(f)))
df.to_csv(os.path.join(out, "r10_runs.csv"), index=False)

buf = io.StringIO()
with redirect_stdout(buf):
    print("== all r10 runs (one machine) ==")
    show = ["source", "policy", "load", "seed", "chat_ontime_mid", "batch_ontime_mid", "chat_rejected_mid",
            "median_tpot_ms", "recv_share", "errors"]
    print(df[show].sort_values(["source", "policy", "seed"]).to_string(index=False))

    def by_seed(src, pol, load=None):
        d = df[(df.source == src) & (df.policy == pol)]
        if load is not None:
            d = d[(d.load - load).abs() < 1e-6]
        return d.set_index("seed").sort_index()

    print("\n== 1. same machine, 120%, seeds 1-5: EDF-Triage vs EDF-Late ==")
    tri, late = by_seed("pairs", "edf_triage"), by_seed("pairs", "edf_late")
    a9.paired(tri, late, COLS[:5], "EDF-Triage", "EDF-Late")

    print("\n== 2. same machine, seeds 1-5: EDF-Reject+Cap 120% vs EDF-Reject without cap at matched load ==")
    cap, mat = by_seed("matched", "edf_reject_cap"), by_seed("matched", "edf_reject")
    t = pd.DataFrame({"cap_recv_share": cap.recv_share, "matched_load": mat.load,
                      "cap_recv_tok_s": cap.recv_tok_s, "matched_recv_tok_s": mat.recv_tok_s})
    t["tok_ratio"] = t.matched_recv_tok_s / t.cap_recv_tok_s
    print(t.round(4).to_string())
    a9.paired(cap, mat, COLS[:4], "Cap 120%", "EDF-Reject matched load")

    print("\n== 3. out of sample: 150% seed 1, timestamped predictions vs A100 ==")
    pred = json.load(open(pred_path))
    print(f"  predictions written {pred['written_utc']} (file {os.path.basename(pred_path)}); "
          f"r10 pod created 2026-12-17T06:08:19Z")
    rows = []
    for pol in ["edf_triage", "edf_reject"]:
        hw = by_seed("pred150", pol, 1.5).loc[1]
        for r in pred["rows"]:
            if r["strategy"] == pol and r["load"] == 1.5:
                lab = "sim +1 step" if r["ft_delay_steps"] else "sim fitted steps"
                rows.append(dict(policy=pol, source=lab, chat_ontime_mid=r["chat_ontime_mid"],
                                 batch_ontime_mid=r["batch_ontime_mid"], chat_rejected_mid=r["chat_rejected_mid"],
                                 chat_first3rd=r["chat_ontime_first3rd"], chat_last3rd=r["chat_ontime_last3rd"],
                                 tpot_ms=r["median_tpot_ms_mid"],
                                 chat_gap_pts=round((r["chat_ontime_mid"] - hw.chat_ontime_mid) * 100, 1)))
        rows.append(dict(policy=pol, source="A100 (r10)", chat_ontime_mid=hw.chat_ontime_mid,
                         batch_ontime_mid=hw.batch_ontime_mid, chat_rejected_mid=hw.chat_rejected_mid,
                         chat_first3rd=hw.chat_ontime_first3rd, chat_last3rd=hw.chat_ontime_last3rd,
                         tpot_ms=hw.median_tpot_ms, chat_gap_pts=0.0))
    p = pd.DataFrame(rows)
    p.to_csv(os.path.join(out, "pred150_vs_hw.csv"), index=False)
    print(p.round(3).to_string(index=False))
    print("  chat_gap_pts: simulator minus A100, chats on time (middle 60%)")

print(buf.getvalue())
open(os.path.join(out, "r10_summary.txt"), "w").write(buf.getvalue())
