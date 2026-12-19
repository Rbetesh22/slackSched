"""Send the SlackSched workload to a real vLLM server and record what happened to every request.

One run = one policy, one load, one workload file. Requests are sent at their planned times
(open loop: we never wait for the server before sending the next one).

Policies (the vLLM server runs with --scheduling-policy priority; lower priority number goes first):
  fcfs        every request priority 0 -> first come, first served
  class       chat 0, batch 1           -> vLLM's own priority mode, same as "class" in the simulator
  edf         priority = deadline in ms -> earliest deadline first
  edf_reject_cap  edf_reject + at most --batch_cap batch requests in flight; the rest wait here, earliest deadline first
  edf_reject  edf + this program cancels a request that has not shown its first word yet and can no
              longer make its deadline (slack < 0), like "edf_reject" in the simulator

Deadlines, as in the simulator: chat must show its first word within max(CHAT_SLO, 5 x the time to read
its prompt on an idle GPU); batch must finish within BATCH_DDL seconds. The idle prompt-reading time comes
from calibrate.py (calib.json).

Output: one JSON line per request (times in seconds from the start of the run), plus a header line.
"""
import argparse, asyncio, json, os, random, statistics, sys, time

import aiohttp
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
CHAT_SLO = 0.5
BATCH_DDL = 120.0
SLO_MULT = 5.0
VOCAB_LO, VOCAB_HI = 1000, 100000
# policies applied inside vLLM by slack_scheduler.py (server started with --scheduler-cls slack_scheduler.SlackScheduler)
INSERVER = {"slack_edf": "edf", "edf_triage": "edf_triage", "edf_late": "edf_late", "llf": "llf", "tiers": "tiers"}   # plain token ids, well inside Llama-3's vocabulary


def load_calib(path):
    c = json.load(open(path))
    a, b, q = c["prefill_fit"]          # prefill time = a + b*P + q*P^2 (seconds)
    return (lambda P: a + b * P + q * P * P), c.get("decode_s_per_tok", 0.015)


class Req:
    __slots__ = ("i", "cls", "P", "D", "t_plan", "ddl", "prio", "prefill_est", "t_sent", "t_first",
                 "t_done", "ntok", "rejected", "error", "task")

    def __init__(self, **k):
        for s in self.__slots__:
            setattr(self, s, k.get(s))
        self.ntok = 0
        self.rejected = False


async def send(session, url, model, r, t0, args):
    rng = random.Random(r.i * 7919 + args.seed)
    prompt = [rng.randrange(VOCAB_LO, VOCAB_HI) for _ in range(int(r.P))]
    body = {"model": model, "prompt": prompt, "max_tokens": int(r.D), "min_tokens": int(r.D),
            "ignore_eos": True, "temperature": 0.0, "stream": True}
    if args.policy in INSERVER:
        body["vllm_xargs"] = {"budget_ms": int(round((r.ddl - r.t_plan) * 1000)), "cls": r.cls}
    else:
        body["priority"] = int(r.prio)
    if args.tag_rid:     # lets slack_scheduler.py's step log name the request; ignored by everything else
        body.setdefault("vllm_xargs", {})["rid"] = int(r.i)
    r.t_sent = time.perf_counter() - t0
    try:
        async with session.post(url, json=body) as resp:
            if resp.status != 200:
                r.error = f"http {resp.status}: {(await resp.text())[:200]}"
                return
            async for raw in resp.content:
                line = raw.strip()
                if not line.startswith(b"data:"):
                    continue
                data = line[5:].strip()
                if data == b"[DONE]":
                    break
                ch = json.loads(data)
                if not ch.get("choices"):
                    continue
                if r.t_first is None:
                    r.t_first = time.perf_counter() - t0
                r.ntok += 1
            r.t_done = time.perf_counter() - t0
    except asyncio.CancelledError:      # turned away by the edf_reject watcher; closing the connection aborts it in vLLM
        raise
    except Exception as e:  # noqa
        r.error = repr(e)[:200]


async def reject_watcher(reqs, t0, pace_default, stop):
    """edf_reject: every 50 ms, cancel waiting requests (no first word yet) whose slack is negative."""
    while not stop.is_set():
        now = time.perf_counter() - t0
        running = [r for r in reqs if r.t_first is not None and r.t_done is None and r.ntok >= 8]
        pace = statistics.median((now - r.t_first) / r.ntok for r in running) if running else pace_default
        for r in reqs:
            held = r.task is None and r.t_plan <= now      # arrived, kept back by the batch cap
            if r.t_first is not None or r.rejected or (r.task is None and not held) or (r.task is not None and r.task.done()):
                continue
            left = r.prefill_est + (0 if r.cls == "chat" else r.D * pace)
            if r.ddl - now - left < 0:
                r.rejected = True
                if r.task is not None:
                    r.task.cancel()
        await asyncio.sleep(0.05)


async def main(a):
    w = np.load(os.path.join(HERE, "workloads", f"{a.arrivals}_s{a.seed}{a.workload_suffix}.npz"))
    prefill, pace0 = load_calib(a.calib)
    qps = a.load * a.cap
    n = min(a.n, len(w["t"]))
    reqs = []
    for i in range(n):
        cls = "chat" if w["is_chat"][i] else "batch"
        t_plan = float(w["t"][i]) / qps
        pe = prefill(float(w["P"][i]))
        ddl = t_plan + (max(CHAT_SLO, SLO_MULT * pe) if cls == "chat" else BATCH_DDL)
        prio = {"fcfs": 0, "class": 0 if cls == "chat" else 1}.get(a.policy, int(ddl * 1000))
        reqs.append(Req(i=i, cls=cls, P=int(w["P"][i]), D=int(w["D"][i]), t_plan=t_plan, ddl=ddl,
                        prio=prio, prefill_est=pe))

    try:   # tell slack_scheduler.py (if the server uses it) which order to apply; "none" leaves vLLM's own order
        with open(a.policy_file, "w") as f:
            f.write(INSERVER.get(a.policy, "none"))
        time.sleep(1.0)
    except OSError:
        pass
    url = a.url.rstrip("/") + "/v1/completions"
    conn = aiohttp.TCPConnector(limit=0)
    timeout = aiohttp.ClientTimeout(total=None, sock_read=None)
    async with aiohttp.ClientSession(connector=conn, timeout=timeout) as session:
        t0 = time.perf_counter()
        t0_unix = time.time()
        stop = asyncio.Event()
        watcher = asyncio.create_task(reject_watcher(reqs, t0, pace0, stop)) if a.policy.startswith("edf_reject") else None
        cap = a.batch_cap if a.policy == "edf_reject_cap" else 0
        held = []        # batch requests kept back by the cap, sent earliest deadline first
        arrivals_done = asyncio.Event()

        def inflight_batch():
            return sum(1 for r in reqs if r.cls == "batch" and r.task is not None and not r.task.done())

        async def dispatcher():
            while not (arrivals_done.is_set() and not held):
                held.sort(key=lambda r: r.ddl)
                while held and inflight_batch() < cap:
                    r = held.pop(0)
                    if not r.rejected:
                        r.task = asyncio.create_task(send(session, url, a.model, r, t0, a))
                held[:] = [r for r in held if not r.rejected]
                await asyncio.sleep(0.02)

        disp = asyncio.create_task(dispatcher()) if cap else None
        for r in reqs:
            d = r.t_plan - (time.perf_counter() - t0)
            if d > 0:
                await asyncio.sleep(d)
            if r.rejected:
                continue
            if cap and r.cls == "batch":
                held.append(r)
            else:
                r.task = asyncio.create_task(send(session, url, a.model, r, t0, a))
            if a.progress and r.i % 250 == 0:
                print(f"sent {r.i}/{n} at {time.perf_counter() - t0:.0f}s", file=sys.stderr)
        arrivals_done.set()
        if disp:
            await disp
        await asyncio.gather(*(r.task for r in reqs if r.task is not None), return_exceptions=True)
        stop.set()
        if watcher:
            await watcher
        wall = time.perf_counter() - t0

    with open(a.out, "w") as f:
        f.write(json.dumps({"header": True, "policy": a.policy, "load": a.load, "cap": a.cap, "qps": qps,
                            "seed": a.seed, "arrivals": a.arrivals, "batch_cap": a.batch_cap if a.policy == "edf_reject_cap" else None, "n": n, "model": a.model, "wall_s": wall,
                            "chat_slo": CHAT_SLO, "slo_mult": SLO_MULT, "batch_ddl": BATCH_DDL, "t0_unix": t0_unix}) + "\n")
        for r in reqs:
            f.write(json.dumps({k: getattr(r, k) for k in Req.__slots__ if k != "task"}) + "\n")
    errs = sum(r.error is not None for r in reqs)
    print(f"done {a.out}: {n} requests in {wall:.0f}s, {sum(r.rejected for r in reqs)} turned away, {errs} errors",
          file=sys.stderr)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8000")
    ap.add_argument("--model", default="meta-llama/Meta-Llama-3-8B")
    ap.add_argument("--policy", required=True, choices=["fcfs", "class", "edf", "edf_reject", "edf_reject_cap", "slack_edf", "edf_triage", "edf_late", "llf", "tiers"])
    ap.add_argument("--policy_file", default="/tmp/slack_policy", help="read by slack_scheduler.py inside vLLM")
    ap.add_argument("--workload_suffix", default="", help="e.g. _n4000 for the long-run workload files")
    ap.add_argument("--batch_cap", type=int, default=32, help="edf_reject_cap: most batch requests in flight at once")
    ap.add_argument("--load", type=float, required=True, help="share of capacity, e.g. 0.85")
    ap.add_argument("--cap", type=float, required=True, help="measured capacity in requests/s (capacity.py)")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--arrivals", default="poisson", choices=["poisson", "trace_conv"])
    ap.add_argument("--n", type=int, default=2500)
    ap.add_argument("--calib", default=os.path.join(HERE, "results", "calib.json"))
    ap.add_argument("--out", required=True)
    ap.add_argument("--progress", action="store_true")
    ap.add_argument("--tag_rid", action="store_true", help="send each request's index in vllm_xargs (for the step log)")
    asyncio.run(main(ap.parse_args()))
