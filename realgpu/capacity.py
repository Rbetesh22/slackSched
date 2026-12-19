"""Measure capacity: send requests much faster than the server can handle and count how many it finishes per
second. Same idea as the simulator's capacity runs. Prints the number to pass as --cap to loadgen.py.
"""
import argparse, os, subprocess, sys, json
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8000")
    ap.add_argument("--model", default="meta-llama/Meta-Llama-3-8B")
    ap.add_argument("--n", type=int, default=1500)
    ap.add_argument("--flood_qps", type=float, default=40.0, help="sending rate, far above capacity")
    ap.add_argument("--seeds", type=int, nargs="+", default=[1, 2])
    a = ap.parse_args()
    caps = []
    for s in a.seeds:
        out = os.path.join(HERE, "results", f"cap_s{s}.jsonl")
        subprocess.run([sys.executable, os.path.join(HERE, "loadgen.py"), "--url", a.url, "--model", a.model,
                        "--policy", "fcfs", "--load", "1", "--cap", str(a.flood_qps), "--seed", str(s),
                        "--n", str(a.n), "--out", out], check=True)
        rows = [json.loads(l) for l in open(out)][1:]
        done = [r["t_done"] for r in rows if r["t_done"] is not None and r["error"] is None]
        caps.append(len(done) / max(done))
        print(f"seed {s}: {caps[-1]:.3f} requests/s", file=sys.stderr)
    cap = float(np.mean(caps))
    json.dump({"cap": cap, "per_seed": caps, "n": a.n}, open(os.path.join(HERE, "results", "capacity.json"), "w"))
    print(f"{cap:.3f}")
