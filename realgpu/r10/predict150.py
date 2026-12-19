"""Calibrated-simulator predictions for the r10 out-of-sample check, written BEFORE any r10 GPU run.

Same configs as sweep.py x_calib (hw draw: n=1500, draw_n=2500; step_calib=a100_r9; load relative to the
calibrated capacity 5.082 req/s), at 150% load, seed 1, for EDF-Triage and EDF-Reject, fitted steps and
+1 step. The 120% seed-1 rows are re-run first as a check that this reproduces the shipped x_calib rows.
usage: VIDUR python predict150.py <pack dir> <out.json>
"""
import datetime
import json
import os
import sys

pack, out = sys.argv[1], sys.argv[2]
sys.path.insert(0, pack)
import sweep  # noqa: E402

CAP = 5.082
kw = dict(cap=CAP, step_calib=sweep.STEP_CALIB, cap_calib=CAP, n=1500, draw_n=2500)
shipped = {}
for line in open(os.path.join(pack, "results", "final", "x_calib.jsonl")):
    d = json.loads(line)
    shipped[d["key"]] = d

KEYS = ["chat_ontime_mid", "batch_ontime_mid", "chat_rejected_mid", "chat_ontime_first3rd", "chat_ontime_last3rd",
        "median_tpot_ms_mid", "chat_ontime", "batch_ontime"]
rows = []
for load, variant in [(1.2, "x_calib"), (1.5, "r10_pred150")]:
    for s in ["edf_triage", "edf_reject"]:
        for ft in [0, 1]:
            extra = dict(ft_delay_steps=1) if ft else {}
            p = sweep._final(variant, s, load, 1, **kw, **extra)
            r = sweep.work(p)
            row = dict(load=load, strategy=s, ft_delay_steps=ft, qps=p["qps"], key=r["key"],
                       error=r.get("error"), **{k: r.get(k) for k in KEYS})
            if load == 1.2:
                ref = shipped.get(r["key"])
                row["matches_shipped"] = bool(ref) and all(ref.get(k) == r.get(k) for k in KEYS if k in ref)
            rows.append(row)
            print(json.dumps(row), flush=True)

json.dump(dict(written_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
               note="written before any r10 GPU run; hardware 150% = 1.5 x shipped capacity 5.0467 req/s",
               calibrated_capacity=CAP, rows=rows), open(out, "w"), indent=1)
print("wrote", out)
