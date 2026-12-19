"""r11 long runs (n=4000, 120%): score like realgpu/score.py, plus batch late/missed (as analyze_r9.py section E).
usage: python -I analyze_r11.py <gpukit dir> <unpacked r11_results> <out dir> [seed-1 run jsonl ...]
"""
import os
import sys
from contextlib import redirect_stdout
import io
import glob

kit, res, out = sys.argv[1:4]
seed1 = sys.argv[4:]
sys.path.insert(0, kit)
import analyze_r9 as a9  # noqa: E402
import pandas as pd  # noqa: E402

os.makedirs(out, exist_ok=True)
files = sorted(glob.glob(os.path.join(res, "long", "poisson_*.jsonl")))
rows = []
for f, src in [(f, "r11 (seventh machine)") for f in files] + [(f, "seed-1 run (earlier)") for f in seed1]:
    s = a9.scorer.score(f)
    h, d = a9.load_rows(f)
    b = d[d.cls == "batch"]
    late = int((~((b.t_done - b.t_plan) <= 120)).sum())
    rows.append(dict(source=src, policy=h["policy"], seed=int(h["seed"]), n=int(h["n"]),
                     chat_ontime_mid=s["chat_ontime_mid"], batch_ontime_mid=s["batch_ontime_mid"],
                     chat_first3rd=s["chat_ontime_first3rd"], chat_last3rd=s["chat_ontime_last3rd"],
                     batch_first3rd=s["batch_ontime_first3rd"], batch_last3rd=s["batch_ontime_last3rd"],
                     chat_rejected_mid=s["chat_rejected_mid"], batch_late_or_missed=late, batch_n=len(b),
                     slowest_batch_s=round(float((b.t_done - b.t_plan).max()), 0),
                     median_tpot_ms=s["median_tpot_ms"], errors=s["errors"], wall_s=round(h.get("wall_s", float("nan")), 0)))
df = pd.DataFrame(rows).sort_values(["policy", "seed", "source"])
df.to_csv(os.path.join(out, "r11_long_runs.csv"), index=False)
buf = io.StringIO()
with redirect_stdout(buf):
    print("== r11 long runs: 4,000 requests at 120% (middle 60% and first / last third by arrival) ==")
    print(df.round(3).to_string(index=False))
    print("\n== mean over seeds (all rows shown above; machines differ for seed 1) ==")
    cols = ["chat_ontime_mid", "batch_ontime_mid", "chat_first3rd", "chat_last3rd", "batch_first3rd", "batch_last3rd",
            "batch_late_or_missed"]
    print(df.groupby("policy")[cols].agg(["mean", "min", "max"]).round(3).T.to_string())
print(buf.getvalue())
open(os.path.join(out, "r11_summary.txt"), "w").write(buf.getvalue())
