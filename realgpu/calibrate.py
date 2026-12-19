"""Measure, on an idle server, how long it takes to read a prompt (time to first word) for several prompt
lengths, and the time per word when one request runs alone. Writes results/calib.json, which loadgen.py
uses to set chat deadlines and estimate time left (same role as Vidur's prediction models in the simulator).
"""
import argparse, json, os, random, statistics, time
import numpy as np
import requests

HERE = os.path.dirname(os.path.abspath(__file__))


def one(url, model, P, D):
    rng = random.Random(P * 31 + D + time.time_ns() % 1000)
    body = {"model": model, "prompt": [rng.randrange(1000, 100000) for _ in range(P)], "max_tokens": D,
            "min_tokens": D, "ignore_eos": True, "temperature": 0.0, "stream": True}
    t0 = time.perf_counter()
    first, n = None, 0
    with requests.post(url, json=body, stream=True, timeout=600) as r:
        r.raise_for_status()
        for line in r.iter_lines():
            if not line.startswith(b"data:"):
                continue
            d = line[5:].strip()
            if d == b"[DONE]":
                break
            if json.loads(d).get("choices"):
                first = first or time.perf_counter() - t0
                n += 1
    return first, time.perf_counter() - t0, n


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8000")
    ap.add_argument("--model", default="meta-llama/Meta-Llama-3-8B")
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--out", default=os.path.join(HERE, "results", "calib.json"))
    a = ap.parse_args()
    url = a.url.rstrip("/") + "/v1/completions"
    one(url, a.model, 64, 4)  # warm-up
    Ps = [32, 128, 256, 512, 1024, 2048, 3072, 4000]
    ttft = {P: statistics.median(one(url, a.model, P, 1)[0] for _ in range(a.reps)) for P in Ps}
    q, b, c = np.polyfit(Ps, [ttft[P] for P in Ps], 2)
    dec = []
    for _ in range(a.reps):
        f, tot, n = one(url, a.model, 128, 257)
        dec.append((tot - f) / (n - 1))
    out = {"prompt_lens": Ps, "ttft_s": [ttft[P] for P in Ps], "prefill_fit": [float(c), float(b), float(q)],
           "decode_s_per_tok": statistics.median(dec), "model": a.model}
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    json.dump(out, open(a.out, "w"), indent=1)
    print(json.dumps(out, indent=1))
