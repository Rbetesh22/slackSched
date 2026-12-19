"""Vidur's predicted time for each real engine step, on the same batch shape (run locally, not on the pod).

    VIDUR_PY steps_for_vidur.csv vidur_pred.csv --repo path/to/slackSched-main
    (VIDUR_PY: the Python env that runs slacksim/Vidur; steps_for_vidur.csv comes from analyze_r9.py)

Builds the chunked-prefill (Sarathi, 512-token, 128-request) replica exactly as slacksim.py does, then asks
its execution-time predictor for a Batch made of: one request per prompt chunk (chunk size, tokens already
computed) and one decoding request per decode slot at the step's mean decode context (Vidur's decode
attention model only uses the batch size and the mean context). Output: run,i,vidur_ms.
Vidur's time is the model step only (CPU overheads are not modelled with Vidur's default config); the
real time is the interval between consecutive step completions, so it also includes engine CPU time.
"""
import argparse
import json
import os
import sys

import pandas as pd


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("steps_csv")
    ap.add_argument("out_csv")
    ap.add_argument("--repo", required=True, help="slackSched-main (holds slacksim.py and vidur/)")
    a = ap.parse_args()
    steps = pd.read_csv(os.path.abspath(a.steps_csv))
    out_csv = os.path.abspath(a.out_csv)
    repo = os.path.abspath(a.repo)
    sys.path.insert(0, repo)
    sys.path.insert(0, os.path.join(repo, "vidur"))
    os.chdir(os.path.join(repo, "vidur"))          # Vidur reads its profiling data by relative path
    import slacksim
    from vidur.entities import Batch, Request
    from vidur.simulator import Simulator
    cfg = slacksim._build_config(out_dir=os.path.join(os.path.dirname(out_csv), "vidur_tmp"), sched="sarathi")
    pred = Simulator(cfg)._scheduler._replica_schedulers[0]._replica_stage_schedulers[0]._execution_time_predictor
    cache, out, bad = {}, [], 0
    for row in steps.itertuples(index=False):
        pf = [tuple(x) for x in json.loads(row.pf)]
        nd, ctx = int(row.nd), int(round(row.dctx_mean))
        key = (tuple(pf), nd, ctx)
        if key not in cache:
            reqs, ntok = [], []
            for c, b in pf:
                reqs.append(Request(0.0, int(b + c), 1, num_processed_tokens=int(b)))
                ntok.append(int(c))
            for _ in range(nd):
                r = Request(0.0, max(ctx, 1), 1000, num_processed_tokens=max(ctx, 1))
                r._is_prefill_complete = True
                reqs.append(r)
                ntok.append(1)
            try:
                cache[key] = pred.get_execution_time(Batch(0, reqs, ntok), 0).total_time * 1000 if reqs else float("nan")
            except (KeyError, IndexError, ValueError):   # shape outside Vidur's prediction grid
                cache[key] = float("nan")
                bad += 1
        out.append((row.run, row.i, cache[key]))
    pd.DataFrame(out, columns=["run", "i", "vidur_ms"]).to_csv(out_csv, index=False)
    print(f"wrote {out_csv}: {len(out)} steps, {len(cache)} distinct shapes, {bad} outside Vidur's grid")


if __name__ == "__main__":
    main()
