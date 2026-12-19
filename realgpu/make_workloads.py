"""Export the exact simulator requests (same sizes, chat/batch labels, timing) for the real-GPU runs.

Times are saved at 1 request/s; the load sender divides them by the real request rate.
(Both "poisson" and "trace_conv" timing in slacksim scale exactly like this.)
Run here, where slacksim and the Vidur trace exist; copy realgpu/ to the GPU machine.

Default (unchanged; this is how the shipped workloads/*.npz were made):
    N=2500 python3 make_workloads.py                  -> workloads/{poisson,trace_conv}_s{1..5}.npz
    N=4000 SUFFIX=_n4000 python3 make_workloads.py    -> ..._n4000.npz
Note: gen_workload draws sizes, then gaps, then labels, each for all N requests, so these files share
only the request *sizes* with the n=8000 simulator runs, not arrival times or chat/batch labels.

Experiment pack: PREFIX_OF=8000 exports the first N requests of the n=8000 simulator draw, so the real
GPU replays exactly the simulator's requests (sizes, labels and arrival times):
    PREFIX_OF=8000 N=1500 python3 make_workloads.py   -> workloads/..._s{seed}_pre8000_n1500.npz
    PREFIX_OF=8000 N=4000 python3 make_workloads.py   -> workloads/..._s{seed}_pre8000_n4000.npz
then pass e.g. --workload_suffix _pre8000_n4000 --n 4000 to loadgen.py. Existing files are never
overwritten (set FORCE=1 to allow it).
"""
import sys, os, numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import slacksim

N = int(os.environ.get("N", 2500))
PREFIX_OF = int(os.environ.get("PREFIX_OF", 0))
if PREFIX_OF and PREFIX_OF < N:
    raise SystemExit("PREFIX_OF must be >= N")
SUFFIX = os.environ.get("SUFFIX", f"_pre{PREFIX_OF}_n{N}" if PREFIX_OF else "")
SEEDS = [int(s) for s in os.environ.get("SEEDS", "1 2 3 4 5").split()]
out = os.environ.get("OUT", os.path.join(os.path.dirname(__file__), "workloads"))
os.makedirs(out, exist_ok=True)
for arr in ["poisson", "trace_conv"]:
    for seed in SEEDS:
        p = dict(n=N, qps=1.0, seed=seed, arrivals=arr, chat_frac=0.5)
        if PREFIX_OF:
            p["draw_n"] = PREFIX_OF     # same code path the simulator uses for draw_n
        t, P, D, is_chat, _ = slacksim.gen_workload(p, np.random.default_rng(seed))
        path = os.path.join(out, f"{arr}_s{seed}{SUFFIX}.npz")
        if os.path.exists(path) and os.environ.get("FORCE") != "1":
            raise SystemExit(f"{path} exists; not overwriting (FORCE=1 to allow)")
        np.savez(path, t=t, P=P, D=D, is_chat=is_chat)
        print(arr, seed, "chat share %.2f" % is_chat.mean(), "mean prompt %.0f answer %.0f" % (P.mean(), D.mean()))
