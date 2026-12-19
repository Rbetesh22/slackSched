"""Stand-in server for the LOCAL dry run only (not vLLM, not for results): the streaming /v1/completions API
driven by realgpu/slack_scheduler.SlackScheduler on top of the test double in tests/fakevllm, so the dry run
exercises the real scheduler class, the step-log control file, rid tagging and the analysis end to end.

Engine loop like vLLM's async engine core: up to two steps in flight; a step "runs" for
(0.010 + 0.00004 * tokens) / speed seconds. --mode priority orders new requests by `priority` (lower first),
--mode fcfs leaves ordering to the scheduler class. Closing the connection aborts the request.
"""
import argparse
import asyncio
import json
import os
import sys
import time

from aiohttp import web

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "fakevllm"))
sys.path.insert(0, os.path.join(HERE, "..", ".."))
os.environ.setdefault("SLACK_CALIB", os.path.join(HERE, "..", "..", "results", "calib.json"))
from vllm.v1.core.sched.async_scheduler import Req  # noqa: E402
import slack_scheduler  # noqa: E402


class Engine:
    def __init__(self, speed, mode):
        self.speed, self.mode = speed, mode
        self.s = slack_scheduler.SlackScheduler()
        self.streams = {}            # request id -> asyncio.Queue of produced tokens
        self.n = 0
        self.wake = asyncio.Event()

    def add(self, P, D, prio, xargs):
        self.n += 1
        rid = f"cmpl-{self.n}-0"
        r = Req(rid, P, D, time.time(), xargs)
        r.prio = prio
        self.streams[rid] = asyncio.Queue()
        self.s.add_request(r)
        if self.mode == "priority":
            items = sorted(self.s.waiting, key=lambda x: (x.prio, x.arrival_time))
            self.s.waiting.clear()
            self.s.waiting.extend(items)
        self.wake.set()
        return rid

    def abort(self, rid):
        r = self.s.requests.pop(rid, None)
        if r is not None:
            if r in self.s.running:
                self.s.running.remove(r)
            try:
                self.s.waiting.remove(r)
            except ValueError:
                pass
        self.streams.pop(rid, None)

    async def loop(self):
        inflight = []
        while True:
            if not self.s.requests and not inflight:
                self.wake.clear()
                await self.wake.wait()
            so = None
            if len(inflight) < 2 and self.s.requests:
                so = self.s.schedule()
                if so.total_num_scheduled_tokens > 0:
                    dur = (0.010 + 0.00004 * so.total_num_scheduled_tokens) / self.speed
                    start = max(time.monotonic(), inflight[-1][1] if inflight else 0.0)
                    inflight.append((so, start + dur))
                else:
                    so = None
            if inflight and (len(inflight) >= 2 or so is None):
                so0, end = inflight.pop(0)
                await asyncio.sleep(max(0.0, end - time.monotonic()))
                before = {rid: r.num_output_tokens for rid, r in self.s.requests.items()}
                self.s.update_from_output(so0, None)
                for rid, n0 in before.items():
                    r = self.s.requests.get(rid)
                    n1 = r.num_output_tokens if r is not None else n0 + 1
                    q = self.streams.get(rid)
                    if q is not None:
                        for _ in range(n1 - n0):
                            q.put_nowait(1)
            else:
                await asyncio.sleep(0)


async def completions(request):
    eng = request.app["eng"]
    b = await request.json()
    rid = eng.add(len(b["prompt"]), b["max_tokens"], b.get("priority", 0), b.get("vllm_xargs"))
    q = eng.streams[rid]
    resp = web.StreamResponse(headers={"Content-Type": "text/event-stream"})
    await resp.prepare(request)
    try:
        for _ in range(b["max_tokens"]):
            await q.get()
            await resp.write(b'data: {"choices":[{"text":"x","index":0}]}\n\n')
        await resp.write(b"data: [DONE]\n\n")
    except (asyncio.CancelledError, ConnectionResetError):
        eng.abort(rid)
        raise
    finally:
        eng.streams.pop(rid, None)
    return resp


async def models(request):
    return web.json_response({"data": [{"id": "fake"}]})


async def start(app):
    app["eng"] = Engine(app["speed"], app["mode"])
    app["task"] = asyncio.create_task(app["eng"].loop())


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--speed", type=float, default=1.0)
    ap.add_argument("--mode", choices=["priority", "fcfs"], default="priority")
    a = ap.parse_args()
    app = web.Application(client_max_size=64 * 2**20)
    app["speed"], app["mode"] = a.speed, a.mode
    app.router.add_post("/v1/completions", completions)
    app.router.add_get("/v1/models", models)
    app.on_startup.append(start)
    web.run_app(app, port=a.port, print=None)
