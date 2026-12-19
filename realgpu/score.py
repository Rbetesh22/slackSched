"""Score real-GPU runs the same way slacksim.summarize() scores simulator runs.

  python score.py results/runs/*.jsonl  ->  prints a table and writes results/real_summary.csv

Per run: middle 60% of requests by arrival; chat on time = first word by its deadline; chat word speed ok =
<= 50 ms per word after the first; batch on time = finished within its deadline. Turned-away and failed
requests count as missed. Capacity runs: requests finished per second (n / time of last finish).
"""
import json, sys, os
import numpy as np
import pandas as pd

TPOT_OK = 0.05


def score(path):
    lines = [json.loads(l) for l in open(path)]
    h, rows = lines[0], pd.DataFrame(lines[1:])
    ok = rows.t_done.notna() & rows.error.isna() & ~rows.rejected
    ttft = np.where(rows.t_first.notna(), rows.t_first - rows.t_plan, np.inf)
    e2e = np.where(ok, rows.t_done - rows.t_plan, np.inf)
    tpot = np.where(ok & (rows.ntok > 1), (rows.t_done - rows.t_first) / (rows.ntok - 1).clip(lower=1), np.inf)
    slo = rows.ddl - rows.t_plan
    chat = (rows.cls == "chat").values
    lo, hi = np.quantile(rows.t_plan, [0.2, 0.8])
    mid = ((rows.t_plan >= lo) & (rows.t_plan <= hi)).values
    c_on = ok.values & (ttft <= slo.values)
    b_on = ok.values & (e2e <= slo.values)
    m = lambda x, sel: float(np.mean(x[sel])) if sel.any() else float("nan")
    served_chat = chat & mid & ok.values
    out = dict(h)
    out.pop("header", None)
    out.update(
        file=os.path.basename(path),
        chat_ontime_mid=m(c_on, chat & mid),
        chat_ontime_tpot_mid=m(c_on & (tpot <= TPOT_OK), chat & mid),
        batch_ontime_mid=m(b_on, ~chat & mid),
        chat_rejected_mid=m(rows.rejected.values, chat & mid),
        batch_rejected_mid=m(rows.rejected.values, ~chat & mid),
        errors=int(rows.error.notna().sum()),
        p99_chat_ttft_served=float(np.quantile(ttft[served_chat], 0.99)) if served_chat.any() else float("nan"),
        median_tpot_ms=float(np.median(tpot[ok.values & np.isfinite(tpot)]) * 1000) if ok.any() else float("nan"),
        throughput=float(ok.sum() / rows.t_done.max()) if ok.any() else float("nan"),
    )
    # first / last third of arrivals (Tab. long), for the long runs; extra columns only
    t1, t2 = np.quantile(rows.t_plan, [1 / 3, 2 / 3])
    for k, w in {"first3rd": (rows.t_plan <= t1).values, "last3rd": (rows.t_plan >= t2).values}.items():
        out[f"chat_ontime_{k}"] = m(c_on, chat & w)
        out[f"batch_ontime_{k}"] = m(b_on, ~chat & w)
        out[f"chat_rejected_{k}"] = m(rows.rejected.values, chat & w)
    return out


if __name__ == "__main__":
    files = [f for f in sys.argv[1:] if f.endswith(".jsonl")]
    df = pd.DataFrame([score(f) for f in sorted(files)])
    here = os.path.dirname(os.path.abspath(__file__))
    df.to_csv(os.environ.get("SCORE_CSV", os.path.join(here, "results", "real_summary.csv")), index=False)
    cols = ["policy", "load", "seed", "arrivals", "chat_ontime_mid", "chat_ontime_tpot_mid", "batch_ontime_mid",
            "chat_rejected_mid", "p99_chat_ttft_served", "median_tpot_ms", "throughput", "errors",
            "chat_ontime_first3rd", "chat_ontime_last3rd", "batch_ontime_first3rd", "batch_ontime_last3rd"]
    pd.set_option("display.width", 200)
    print(df[[c for c in cols if c in df]].round(3).to_string(index=False))
    if len(df) > 1:
        g = df.groupby(["arrivals", "policy", "load"])[["chat_ontime_mid", "batch_ontime_mid", "chat_rejected_mid"]]
        print("\naverage over runs:\n", g.mean().round(3).unstack("load").to_string())
