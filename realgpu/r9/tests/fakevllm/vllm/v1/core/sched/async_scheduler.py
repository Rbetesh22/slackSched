"""Test double for vllm.v1.core.sched.async_scheduler.AsyncScheduler (NOT vLLM). Only what slack_scheduler.py
touches: waiting (deque-like), running (list), requests (dict), kv_cache_manager.usage, schedule() returning an
object with num_scheduled_tokens / total_num_scheduled_tokens, update_from_output(). Like vLLM V1, schedule()
advances num_computed_tokens at schedule time; running requests go first (decode, then unfinished prompt
chunks), then new requests from the waiting line, within a 512-token budget and 128 seats."""
import collections
import enum
import types


class Status(enum.Enum):
    WAITING = 1
    RUNNING = 2
    PREEMPTED = 3


class Req:
    def __init__(self, rid, P, D, arrival, xargs=None):
        self.request_id = rid
        self.num_prompt_tokens = P
        self.max_tokens = D
        self.arrival_time = arrival
        self.num_computed_tokens = 0
        self.num_output_tokens = 0
        self.status = Status.WAITING
        self.sampling_params = types.SimpleNamespace(extra_args=xargs)


class AsyncScheduler:
    BUDGET, SEATS = 512, 128

    def __init__(self, *args, **kwargs):
        self.waiting = collections.deque()
        self.running = []
        self.requests = {}
        self.kv_cache_manager = types.SimpleNamespace(usage=0.25)

    def add_request(self, r):
        self.requests[r.request_id] = r
        self.waiting.append(r)

    def schedule(self):
        budget, nst = self.BUDGET, {}
        for r in self.running:
            if r.num_computed_tokens >= r.num_prompt_tokens and budget > 0:
                nst[r.request_id] = 1
                budget -= 1
        for r in self.running:
            left = r.num_prompt_tokens - r.num_computed_tokens
            if left > 0 and budget > 0:
                take = min(left, budget)
                nst[r.request_id] = take
                budget -= take
        while self.waiting and budget > 0 and len(self.running) < self.SEATS:
            r = self.waiting.popleft()
            take = min(r.num_prompt_tokens, budget)
            nst[r.request_id] = take
            budget -= take
            r.status = Status.RUNNING
            self.running.append(r)
        produces = set()
        for rid, n in nst.items():
            r = self.requests[rid]
            r.num_computed_tokens += n
            if r.num_computed_tokens >= r.num_prompt_tokens:      # this step samples a token for r
                produces.add(rid)
        return types.SimpleNamespace(num_scheduled_tokens=nst, total_num_scheduled_tokens=sum(nst.values()),
                                     _produces=produces)

    def update_from_output(self, scheduler_output, model_runner_output):
        done = []
        for rid in scheduler_output._produces:
            r = self.requests.get(rid)
            if r is None:
                continue
            r.num_output_tokens += 1
            if r.num_output_tokens >= r.max_tokens:
                done.append(r)
        for r in done:
            self.running.remove(r)
            del self.requests[r.request_id]
        return {}
