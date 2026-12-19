"""A tiny stand-in for a vLLM server, ONLY for testing the scripts without a GPU. Not used for results.

Speaks the streaming /v1/completions protocol, honours `priority` (lower first, ties by arrival), runs at most
MAX_SEQS requests at once, reads prompts in 512-token pieces, then makes one word per step for every running
request. Closing the connection aborts the request, like vLLM. Speed is set with --speed (1 = roughly an A100
running an 8B model).
"""
import argparse, asyncio, heapq, itertools, json
from aiohttp import web

MAX_SEQS, CHUNK = 128, 512


class Engine:
    def __init__(self, speed):
        self.speed = speed
        self.waiting, self.running, self.cnt = [], [], itertools.count()

    async def loop(self):
        # like vLLM V1 / Sarathi: each step has a 512-token budget. Running requests go first (1 token per
        # answering request, then unfinished prompt pieces); new requests are let in from the waiting line,
        # lowest priority number first, only while budget and seats are left.
        while True:
            self.running = [r for r in self.running if not r["aborted"]]
            budget = CHUNK
            decoding = [r for r in self.running if r["left_p"] == 0]
            budget -= len(decoding)
            for r in self.running:
                if r["left_p"] > 0 and budget > 0:
                    take = min(budget, r["left_p"]); r["left_p"] -= take; budget -= take
            while self.waiting and budget > 0 and len(self.running) < MAX_SEQS:
                _, _, r = heapq.heappop(self.waiting)
                if r["aborted"]:
                    continue
                take = min(budget, r["left_p"]); r["left_p"] -= take; budget -= take
                self.running.append(r)
            if not self.running:
                await asyncio.sleep(0.002)
                continue
            step = (0.010 + 0.00004 * (CHUNK - budget)) / self.speed
            await asyncio.sleep(step)
            for r in decoding:
                r["q"].put_nowait(1)
                r["left_d"] -= 1
            self.running = [r for r in self.running if r["left_d"] > 0 and not r["aborted"]]

    def add(self, P, D, prio):
        r = {"left_p": P, "left_d": D, "q": asyncio.Queue(), "aborted": False}
        heapq.heappush(self.waiting, (prio, next(self.cnt), r))
        return r


async def completions(request):
    eng = request.app["eng"]
    b = await request.json()
    r = eng.add(len(b["prompt"]), b["max_tokens"], b.get("priority", 0))
    resp = web.StreamResponse(headers={"Content-Type": "text/event-stream"})
    await resp.prepare(request)
    try:
        for _ in range(b["max_tokens"]):
            await r["q"].get()
            await resp.write(b'data: {"choices":[{"text":"x","index":0}]}\n\n')
        await resp.write(b"data: [DONE]\n\n")
    except (asyncio.CancelledError, ConnectionResetError):
        r["aborted"] = True
        raise
    finally:
        r["aborted"] = True if r["left_d"] > 0 else r["aborted"]
    return resp


async def models(request):
    return web.json_response({"data": [{"id": "fake"}]})


async def start(app):
    app["task"] = asyncio.create_task(app["eng"].loop())


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--speed", type=float, default=1.0)
    a = ap.parse_args()
    app = web.Application(client_max_size=64 * 2**20)
    app["eng"] = Engine(a.speed)
    app.router.add_post("/v1/completions", completions)
    app.router.add_get("/v1/models", models)
    app.on_startup.append(start)
    web.run_app(app, port=a.port, print=None)
