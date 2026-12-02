"""Export the exact simulator requests (same sizes, chat/batch labels, timing) for the real-GPU runs.

Times are saved at 1 request/s; the load sender divides them by the real request rate.
(Both "poisson" and "trace_conv" timing in slacksim scale exactly like this.)
Run here, where slacksim and the Vidur trace exist; copy realgpu/ to the GPU machine.
"""
import sys, os, numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import slacksim

N = int(os.environ.get("N", 2500))
out = os.path.join(os.path.dirname(__file__), "workloads")
for arr in ["poisson", "trace_conv"]:
    for seed in range(1, 6):
        p = dict(n=N, qps=1.0, seed=seed, arrivals=arr, chat_frac=0.5)
        t, P, D, is_chat, _ = slacksim.gen_workload(p, np.random.default_rng(seed))
        np.savez(os.path.join(out, f"{arr}_s{seed}{os.environ.get('SUFFIX', '')}.npz"), t=t, P=P, D=D, is_chat=is_chat)
        print(arr, seed, "chat share %.2f" % is_chat.mean(), "mean prompt %.0f answer %.0f" % (P.mean(), D.mean()))
