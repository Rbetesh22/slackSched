"""Turn the returned r9_results.tgz into the numbers the paper needs.

    python analyze_r9.py r9_results.tgz --old RAW_DIR [--out r9_analysis] [--vidur-pred vidur_pred.csv]

RAW_DIR: the unpacked earlier real-GPU results (searched recursively for *.jsonl; e.g. the folder holding
slacksched_realgpu_{results,extra,slack,slack_run3}/), needed for the paired comparisons with earlier runs.
Writes CSVs and r9_summary.txt to --out. Sections:
  A  every new run, scored like score.py
  B  step log: step time vs batch shape, a linear fit, scheduler overhead vs queue length, engine vs client
     first-token time, and steps_for_vidur.csv (input for vidur_hook.py; its output goes back in via --vidur-pred)
  C  matched-load control: EDF-Reject at the load the cap delivered vs EDF-Reject+Cap, paired by seed
  D  EDF-Late vs EDF-Triage (earlier runs), paired by seed
  E  long runs: first / last third
  F  calibration on this machine vs the shipped one
"""
import argparse
import glob
import io
import json
import math
import os
import sys
import tarfile
from contextlib import redirect_stdout

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))   # realgpu/, for score.py
import score as scorer  # noqa: E402

T975 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776}
pd.set_option("display.width", 220)
pd.set_option("display.max_columns", 40)


def header(path):
    with open(path) as f:
        return json.loads(f.readline())


def load_rows(path):
    with open(path) as f:
        lines = [json.loads(l) for l in f]
    return lines[0], pd.DataFrame(lines[1:])


def key_of(h):
    return (h["policy"], round(float(h["load"]), 3), int(h["seed"]), int(h["n"]))


def score_files(files, source):
    out = []
    for f in sorted(files):
        try:
            s = scorer.score(f)
        except Exception as e:  # noqa
            print(f"  could not score {f}: {e!r}")
            continue
        s["path"], s["source"] = f, source(f)
        s.update(received_share(f))
        out.append(s)
    return pd.DataFrame(out)


def received_share(path):
    """Share of the tokens offered in the scored window (middle 60% by arrival) that were sent to the engine
    inside that window, as used for the cap's 91-94%; plus the sent token rate in tokens/s."""
    h, d = load_rows(path)
    tok = d.P + d.D
    lo, hi = np.quantile(d.t_plan, [0.2, 0.8])
    mid = (d.t_plan >= lo) & (d.t_plan <= hi)
    sent_in = d.t_sent.notna() & (d.t_sent >= lo) & (d.t_sent <= hi)
    served_in = sent_in & ~d.rejected.astype(bool)
    span = max(hi - lo, 1e-9)
    return {"recv_share": tok[sent_in].sum() / tok[mid].sum(), "recv_tok_s": tok[sent_in].sum() / span,
            "offered_tok_s": tok[mid].sum() / span, "served_share": tok[served_in].sum() / tok[mid].sum()}


def paired(a, b, cols, label_a, label_b):
    """a, b: DataFrames indexed by seed. Prints per-seed differences (points) and a paired t interval."""
    seeds = sorted(set(a.index) & set(b.index))
    if not seeds:
        print(f"  (no seeds in common for {label_a} vs {label_b})")
        return None
    rows = []
    for c in cols:
        d = [(a.loc[s, c] - b.loc[s, c]) * 100 for s in seeds]
        m = float(np.mean(d))
        if len(d) > 1:
            half = T975.get(len(d) - 1, 2.0) * float(np.std(d, ddof=1)) / math.sqrt(len(d))
            ci = f"{m - half:+.1f} to {m + half:+.1f}"
        else:
            ci = "n/a (one seed)"
        rows.append({"metric": c, **{f"s{s}": round(x, 1) for s, x in zip(seeds, d)}, "mean": round(m, 1), "95% CI": ci})
    t = pd.DataFrame(rows)
    print(f"  {label_a} minus {label_b}, points:")
    print("  " + t.to_string(index=False).replace("\n", "\n  "))
    return t


# ------------------------------------------------------------------------------------------------ step logs
PF_BINS = [-1, 0, 128, 256, 384, 511, 10**9]
PF_LABELS = ["0", "1-128", "129-256", "257-384", "385-511", "512"]
ND_BINS = [-1, 0, 16, 32, 64, 96, 128]
ND_LABELS = ["0", "1-16", "17-32", "33-64", "65-96", "97-128"]
NW_BINS = [-1, 0, 15, 63, 255, 1023, 10**9]
NW_LABELS = ["0", "1-15", "16-63", "64-255", "256-1023", ">=1024"]


def load_steps(path):
    s, r = [], []
    with open(path) as f:
        for line in f:
            try:
                x = json.loads(line)
            except ValueError:
                continue          # a line cut off by a killed server
            if x.get("k") == "s":
                s.append(x)
            elif x.get("k") == "r":
                r.append(x)
            else:
                print(f"  {os.path.basename(path)}: scheduler reported {x}")
    s = pd.DataFrame(s)
    r = pd.DataFrame(r)
    if s.empty:
        return s, r
    s = s.sort_values("i").reset_index(drop=True)
    s["pf_tok"] = s.pf.apply(lambda p: sum(c for c, _ in p))
    s["n_pf"] = s.pf.apply(len)
    s["pf_ctx"] = s.pf.apply(lambda p: sum(b for _, b in p))
    s["sched_end"] = s.t + s.ts + s.tv
    tu = s.tu.astype(float)
    prev_tu = tu.shift(1)
    s["busy"] = s.sched_end <= prev_tu              # queued before the previous step finished: GPU had no gap
    s["step_ms"] = (tu - prev_tu) * 1000
    s.loc[~s.busy | (s.tok == 0) | tu.isna() | prev_tu.isna(), "step_ms"] = np.nan
    s["sched_gap_ms"] = s.t.diff() * 1000          # fallback when tu is missing
    return s, r


def step_tables(name, s):
    good = s[s.step_ms.notna()]
    print(f"\n  {name}: {len(s)} steps, {len(good)} back-to-back steps with a measured time "
          f"({100 * len(good) / max(len(s), 1):.0f}%), tu missing in {int(s.tu.isna().sum())}")
    if good.empty:
        if s.tu.isna().all():
            print("  no update times (update_from_output never matched); using time between schedule calls")
            good = s[(s.nr0 > 0) & (s.sched_gap_ms < 1000)].assign(step_ms=lambda d: d.sched_gap_ms)
        if good.empty:
            return None, None
    g = good.assign(pf_bin=pd.cut(good.pf_tok, PF_BINS, labels=PF_LABELS),
                    nd_bin=pd.cut(good.nd, ND_BINS, labels=ND_LABELS))
    tab = g.groupby(["pf_bin", "nd_bin"], observed=True).step_ms.agg(
        n="count", median="median", p10=lambda x: x.quantile(0.1), p90=lambda x: x.quantile(0.9)).round(2)
    print("  step time (ms) by prompt tokens in the step x decoding requests:")
    print("  " + tab.to_string().replace("\n", "\n  "))
    X = np.column_stack([np.ones(len(good)), good.pf_tok, good.nd, good.dctx / 1000.0, good.pf_ctx / 1000.0])
    coef, *_ = np.linalg.lstsq(X, good.step_ms.values, rcond=None)
    pred = X @ coef
    r2 = 1 - np.sum((good.step_ms - pred) ** 2) / max(np.sum((good.step_ms - good.step_ms.mean()) ** 2), 1e-12)
    fit = dict(zip(["ms_const", "ms_per_prompt_tok", "ms_per_decode_req", "ms_per_1k_decode_ctx", "ms_per_1k_prompt_ctx"],
                   [round(float(x), 5) for x in coef]), r2=round(float(r2), 3))
    print(f"  linear fit: {fit}")
    print(f"  all measured steps: median {good.step_ms.median():.1f} ms, mean {good.step_ms.mean():.1f}, "
          f"p90 {good.step_ms.quantile(0.9):.1f}; full-budget steps (512 tokens): median "
          f"{good[good.tok >= 512].step_ms.median():.1f} ms; decode-only steps: median {good[good.pf_tok == 0].step_ms.median():.1f} ms")
    if "kv" in s and s.kv.notna().any():
        print(f"  KV cache use: max {s.kv.max():.3f}; running requests: max {int(s.nr.max())}; waiting: max {int(s.nw0.max())}")
    return tab.reset_index().assign(run=name), dict(fit, run=name)


def overhead_table(name, s):
    o = s.assign(nw_bin=pd.cut(s.nw0, NW_BINS, labels=NW_LABELS))
    o["ovh_ms"] = (o.ts + o.tl) * 1000
    tab = o.groupby("nw_bin", observed=True).agg(
        steps=("i", "count"), sort_ms_med=("ts", lambda x: 1000 * x.median()), sort_ms_p99=("ts", lambda x: 1000 * x.quantile(0.99)),
        vllm_sched_ms_med=("tv", lambda x: 1000 * x.median()), vllm_sched_ms_p99=("tv", lambda x: 1000 * x.quantile(0.99)),
        steplog_ms_med=("tl", lambda x: 1000 * x.median()), step_ms_med=("step_ms", "median")).round(3)
    tab["sort_share_of_step"] = (tab.sort_ms_med / tab.step_ms_med).round(4)
    print(f"  {name}: scheduler time vs waiting-queue length (ms per step):")
    print("  " + tab.to_string().replace("\n", "\n  "))
    big = s[s.nw0 > 0]
    if len(big) > 10 and big.ts.max() > 0:
        b, a = np.polyfit(big.nw0, big.ts * 1e6, 1)
        print(f"  sort time ~ {a:.1f} us + {b:.3f} us per waiting request (linear fit over steps with a queue)")
    return tab.reset_index().assign(run=name)


def ttft_split(name, s_req, run_path):
    if s_req.empty or "rid" not in s_req or s_req.rid.isna().all() or not os.path.exists(run_path):
        print(f"  {name}: no engine first-token records joined (no rid tags?)")
        return None
    h, d = load_rows(run_path)
    t0 = h.get("t0_unix")
    if t0 is None:
        print(f"  {name}: run header has no t0_unix")
        return None
    j = d.merge(s_req.dropna(subset=["rid"]).assign(i=lambda x: x.rid.astype(int)), on="i", how="inner")
    j = j[j.t_first.notna() & j.ft.notna()]
    if j.empty:
        return None
    j["ingest_ms"] = (j.arr - (t0 + j.t_sent)) * 1000          # client send -> engine arrival stamp
    j["queue_ms"] = (j.s1 - j.arr) * 1000                       # arrival -> first scheduled
    j["prefill_ms"] = (j.ft - j.s1) * 1000                      # first scheduled -> first token in the engine
    j["stream_ms"] = ((t0 + j.t_first) - j.ft) * 1000           # engine first token -> client sees it
    j["server_ttft_on"] = (j.ft - (t0 + j.t_plan)) <= (j.ddl - j.t_plan)
    j["client_ttft_on"] = (j.t_first - j.t_plan) <= (j.ddl - j.t_plan)
    chat = j[j.cls == "chat"]
    q = lambda c: f"{chat[c].median():.1f} / {chat[c].quantile(0.9):.1f} / {chat[c].quantile(0.99):.1f}"  # noqa: E731
    print(f"  {name}: {len(j)} requests joined ({len(chat)} chats). Chats, median / p90 / p99 ms:")
    print(f"    send->engine arrival {q('ingest_ms')}; waiting {q('queue_ms')}; scheduled->first token "
          f"{q('prefill_ms')}; engine first token->client {q('stream_ms')}")
    flips = int((chat.server_ttft_on & ~chat.client_ttft_on).sum())
    print(f"    chats on time by engine clock {chat.server_ttft_on.mean():.3f} vs client clock {chat.client_ttft_on.mean():.3f} "
          f"(among served chats; {flips} chats late at the client but on time in the engine)")
    return j.assign(run=name)


# ------------------------------------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("results", help="r9_results.tgz or an unpacked r9_results folder")
    ap.add_argument("--old", nargs="*", default=[], help="folders with the earlier real-GPU runs (*.jsonl)")
    ap.add_argument("--out", default="r9_analysis")
    ap.add_argument("--vidur-pred", default=None, help="CSV with run,i,vidur_ms from vidur_hook.py")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    root = a.results
    if os.path.isfile(root):
        dest = os.path.join(a.out, "unpacked")
        with tarfile.open(root) as t:
            kw = {"filter": "data"} if sys.version_info >= (3, 12) else {}
            t.extractall(dest, **kw)
        found = glob.glob(os.path.join(dest, "**", "progress.log"), recursive=True)
        root = os.path.dirname(found[0]) if found else dest
    buf = io.StringIO()

    class Tee(io.TextIOBase):
        def write(self, s):
            sys.__stdout__.write(s)
            buf.write(s)
            return len(s)

    with redirect_stdout(Tee()):
        run(root, a)
    with open(os.path.join(a.out, "r9_summary.txt"), "w") as f:
        f.write(buf.getvalue())
    print(f"\nwrote {a.out}/r9_summary.txt and CSVs")


def run(root, a):
    print(f"results: {root}")
    if os.path.exists(os.path.join(root, "STATUS")):
        print("STATUS:", open(os.path.join(root, "STATUS")).read().strip())
    runs = [f for f in glob.glob(os.path.join(root, "*", "poisson_*.jsonl")) if not f.endswith(".steps.jsonl")]
    new = score_files(runs, lambda f: os.path.basename(os.path.dirname(f)))
    if new.empty:
        print("no finished runs found")
        return
    new["key"] = [key_of(header(p)) for p in new.path]
    cols = ["source", "policy", "load", "seed", "n", "chat_ontime_mid", "chat_ontime_tpot_mid", "batch_ontime_mid",
            "chat_rejected_mid", "p99_chat_ttft_served", "median_tpot_ms", "throughput", "errors", "recv_share",
            "chat_ontime_first3rd", "chat_ontime_last3rd", "batch_ontime_first3rd", "batch_ontime_last3rd"]
    print("\n== A. new runs ==")
    print(new[cols].round(3).to_string(index=False))
    new.drop(columns=["key"]).to_csv(os.path.join(a.out, "new_runs.csv"), index=False)

    old = pd.DataFrame()
    files = sorted({f for d in a.old for f in glob.glob(os.path.join(d, "**", "*.jsonl"), recursive=True)
                    if not f.endswith(".steps.jsonl") and "/cap_s" not in f})
    if files:
        old = score_files(files, lambda f: os.path.basename(os.path.dirname(f)))
        old["key"] = [key_of(header(p)) for p in old.path]
        print(f"\nearlier runs found: {len(old)} (from {', '.join(sorted(old.source.unique()))})")
    else:
        print("\n(no --old folders: sections C-E compare only new runs)")

    def pick(df, policy, load=None, n=None, source=None):
        if df.empty:
            return df
        m = df.policy == policy
        if load is not None:
            m &= (df.load.astype(float) - load).abs() < 1e-6
        if n is not None:
            m &= df.n == n
        if source is not None:
            m &= df.source == source
        return df[m].drop_duplicates("seed").set_index("seed")

    # ---------------------------------------------------------------- B
    print("\n== B. step log ==")
    shape_tabs, fits, ovh, joins, vid = [], [], [], [], []
    for f in sorted(glob.glob(os.path.join(root, "*", "*.steps.jsonl"))):
        name = os.path.basename(f).replace(".steps.jsonl", "")
        s, r = load_steps(f)
        if s.empty:
            print(f"\n  {name}: empty step log")
            continue
        tab, fit = step_tables(name, s)
        if tab is not None:
            shape_tabs.append(tab)
            fits.append(fit)
        ovh.append(overhead_table(name, s))
        j = ttft_split(name, r, f.replace(".steps.jsonl", ".jsonl"))
        if j is not None:
            joins.append(j)
        g = s[s.step_ms.notna()]
        vid.append(pd.DataFrame({"run": name, "i": g.i, "step_ms": g.step_ms, "pf": g.pf.apply(json.dumps),
                                 "nd": g.nd, "dctx_mean": np.where(g.nd > 0, g.dctx / g.nd.clip(lower=1), 0),
                                 "pf_tok": g.pf_tok, "tok": g.tok}))
    if shape_tabs:
        pd.concat(shape_tabs).to_csv(os.path.join(a.out, "step_time_by_shape.csv"), index=False)
        pd.DataFrame(fits).to_csv(os.path.join(a.out, "step_time_fit.csv"), index=False)
    if ovh:
        pd.concat(ovh).to_csv(os.path.join(a.out, "sched_overhead_by_queue.csv"), index=False)
    if joins:
        pd.concat(joins).to_csv(os.path.join(a.out, "ttft_engine_vs_client.csv"), index=False)
    if vid:
        v = pd.concat(vid)
        v.to_csv(os.path.join(a.out, "steps_for_vidur.csv"), index=False)
        print(f"\n  wrote steps_for_vidur.csv ({len(v)} steps); run vidur_hook.py on it, then pass --vidur-pred")
        if a.vidur_pred and os.path.exists(a.vidur_pred):
            p = pd.read_csv(a.vidur_pred)
            m = v.merge(p, on=["run", "i"], how="inner").dropna(subset=["vidur_ms"])
            m["ratio"] = m.step_ms / m.vidur_ms
            m = m.assign(pf_bin=pd.cut(m.pf_tok, PF_BINS, labels=PF_LABELS), nd_bin=pd.cut(m.nd, ND_BINS, labels=ND_LABELS))
            t = m.groupby(["run", "pf_bin", "nd_bin"], observed=True).agg(
                n=("ratio", "count"), real_ms=("step_ms", "median"), vidur_ms=("vidur_ms", "median"),
                ratio_med=("ratio", "median")).round(3)
            print("\n  real / Vidur step time, same batch shapes:")
            print("  " + t.to_string().replace("\n", "\n  "))
            for run_name, g in m.groupby("run"):
                print(f"  {run_name}: median ratio {g.ratio.median():.3f}, real total {g.step_ms.sum() / 1000:.1f} s vs "
                      f"Vidur {g.vidur_ms.sum() / 1000:.1f} s ({g.step_ms.sum() / g.vidur_ms.sum():.3f}x) over {len(g)} steps")
            t.reset_index().to_csv(os.path.join(a.out, "real_vs_vidur.csv"), index=False)

    # ---------------------------------------------------------------- C
    print("\n== C. matched-load control (EDF-Reject without the cap at the load the cap delivered) ==")
    matched = new[(new.source == "matched") & (new.policy == "edf_reject")].drop_duplicates("seed").set_index("seed")
    anchor = pick(new[new.source == "matched"], "edf_reject_cap", 1.2)
    old_cap = pick(old, "edf_reject_cap", 1.2, 1500)
    old_rej_extra = pick(old, "edf_reject", 1.2, 1500, source="extra")
    old_rej_first = pick(old, "edf_reject", 1.2, 1500, source="runs")
    mcols = ["chat_ontime_mid", "chat_ontime_tpot_mid", "chat_rejected_mid", "batch_ontime_mid"]
    show = ["load", "chat_ontime_mid", "chat_ontime_tpot_mid", "chat_rejected_mid", "batch_ontime_mid", "median_tpot_ms",
            "recv_share", "recv_tok_s", "offered_tok_s"]
    for label, df in [("new: EDF-Reject at matched load", matched), ("new: EDF-Reject+Cap 120% (this machine)", anchor),
                      ("earlier: EDF-Reject+Cap 120% (cap machine)", old_cap),
                      ("earlier: EDF-Reject 120% (cap machine)", old_rej_extra), ("earlier: EDF-Reject 120% (first machine)", old_rej_first)]:
        if len(df):
            print(f"  {label}:")
            print("  " + df[show].round(3).to_string().replace("\n", "\n  "))
    if len(matched) and len(old_cap):
        print("  -- does the cap's gain survive at matched load? (earlier cap runs vs new matched-load runs)")
        t = paired(old_cap, matched, mcols, "Cap 120% (earlier)", "EDF-Reject matched load (new)")
        if t is not None:
            t.to_csv(os.path.join(a.out, "matched_vs_cap_paired.csv"), index=False)
    if len(matched) and len(anchor):
        print("  -- same machine, seed 1 only:")
        paired(anchor, matched, mcols, "Cap 120% (new)", "EDF-Reject matched (new)")
    if len(anchor) and len(old_cap):
        print("  -- machine check (same cap run on both machines):")
        paired(anchor, old_cap, mcols, "Cap 120% (new)", "Cap 120% (earlier)")
    if len(matched) and len(old_rej_first):
        print("  -- how much the lower load alone helps EDF-Reject (vs earlier 120% runs, first machine):")
        paired(matched, old_rej_first, mcols, "EDF-Reject matched (new)", "EDF-Reject 120% (first machine)")
    if len(matched) and len(old_cap):
        print("  engine-received token rate, tokens/s in the scored window (cap 120% vs matched no-cap):")
        for sd in sorted(set(matched.index) & set(old_cap.index)):
            print(f"    seed {sd}: cap {old_cap.loc[sd, 'recv_tok_s']:.0f}, matched {matched.loc[sd, 'recv_tok_s']:.0f} "
                  f"({matched.loc[sd, 'recv_tok_s'] / old_cap.loc[sd, 'recv_tok_s']:.3f}x)")

    # ---------------------------------------------------------------- D
    print("\n== D. EDF-Late vs EDF-Triage at 120% ==")
    late = pick(new[new.source == "late"], "edf_late", 1.2)
    tri_old = pick(old, "edf_triage", 1.2, 1500)
    tri_new = pick(new[new.source == "diag"], "edf_triage", 1.2)
    dcols = ["chat_ontime_mid", "batch_ontime_mid", "chat_ontime_first3rd", "chat_ontime_last3rd",
             "batch_ontime_first3rd", "batch_ontime_last3rd"]
    for label, df in [("new: EDF-Late", late), ("earlier: EDF-Triage", tri_old), ("new: EDF-Triage (step-log run)", tri_new)]:
        if len(df):
            print(f"  {label}:")
            print("  " + df[dcols + ["p99_chat_ttft_served", "median_tpot_ms"]].round(3).to_string().replace("\n", "\n  "))
    if len(late) and len(tri_old):
        t = paired(tri_old, late, dcols, "EDF-Triage (earlier machines)", "EDF-Late (new)")
        if t is not None:
            t.to_csv(os.path.join(a.out, "triage_vs_late_paired.csv"), index=False)
    if len(late) and len(tri_new):
        print("  -- same machine, seed 1:")
        paired(tri_new, late, dcols, "EDF-Triage (new)", "EDF-Late (new)")
    if len(tri_new) and len(tri_old):
        print("  -- machine check, EDF-Triage seed 1 (new step-log run vs earlier):")
        paired(tri_new, tri_old, ["chat_ontime_mid", "batch_ontime_mid"], "EDF-Triage (new)", "EDF-Triage (earlier)")

    # ---------------------------------------------------------------- E
    print("\n== E. long runs (4,000 requests, 120%): first / last third ==")
    lcols = ["source", "policy", "chat_ontime_mid", "chat_ontime_first3rd", "chat_ontime_last3rd", "batch_ontime_first3rd",
             "batch_ontime_last3rd", "chat_rejected_mid", "p99_chat_ttft_served", "median_tpot_ms", "wall_s"]
    longs = [new[new.source == "long"]] + ([old[old.n >= 3000]] if len(old) else [])
    if longs:
        L = pd.concat(longs)
        if len(L):
            print(L[lcols].round(3).to_string(index=False))
            L[lcols].to_csv(os.path.join(a.out, "long_runs.csv"), index=False)
            for _, r in L[L.source == "long"].iterrows():
                h, d = load_rows(r.path)
                b = d[d.cls == "batch"]
                e2e = (b.t_done - b.t_plan).dropna()
                print(f"  {r.policy}: slowest batch {e2e.max():.0f} s, batch late or missed {(~((b.t_done - b.t_plan) <= 120)).sum()} "
                      f"of {len(b)}; drain after last arrival {h['wall_s'] - d.t_plan.max():.0f} s")

    # ---------------------------------------------------------------- F
    print("\n== F. calibration on this machine vs shipped (first A100) ==")
    ship = json.load(open(os.path.join(HERE, "..", "results", "calib.json")))
    for fn in ["calib_r9.json", "calib_r9_F.json"]:
        p = os.path.join(root, fn)
        if os.path.exists(p):
            c = json.load(open(p))
            ratio = [x / y for x, y in zip(c["ttft_s"], ship["ttft_s"])]
            print(f"  {fn}: idle TTFT ratio new/shipped by prompt length {dict(zip(c['prompt_lens'], [round(float(x), 3) for x in ratio]))}; "
                  f"decode {c['decode_s_per_tok'] * 1000:.2f} ms/token vs {ship['decode_s_per_tok'] * 1000:.2f}")
    env = os.path.join(root, "env.txt")
    if os.path.exists(env):
        gpu = [l.strip() for l in open(env) if "A100" in l or "H100" in l or l.startswith("vllm")]
        print("  " + "\n  ".join(gpu[:4]))


if __name__ == "__main__":
    main()
