"""
slacksim.py -- independent re-implementation of the SlackSched experiments
on top of microsoft/vidur (cloned at ./vidur by setup.sh, commit abae7f6).

Hook point: VLLMReplicaScheduler._get_next_batch. Before each call we re-sort the
waiting queue (self._request_queue) with a strategy-specific key. Batching, memory
accounting and preemption are Vidur's vLLM(v0) logic, untouched.

Workload: request sizes sampled from Vidur's bundled Azure 2023 conversation trace
(data/processed_traces/splitwise_conv.csv), clipped to 4096 total tokens exactly as
Vidur does; class chat/batch assigned i.i.d. with P(chat)=chat_frac; arrivals Poisson
(optionally Vidur-style truncated at 3/qps, or Gamma for burstiness).

Usage: run_one(dict(...)) -> dict of metrics. See sweep.py.
CLI:   python slacksim.py '{"strategy": "edf_triage", "qps": 9, "n": 3000, "seed": 1}'
"""
import math
import os
import sys
import time as _time

import numpy as np
import pandas as pd

VIDUR_DIR = os.environ.get("VIDUR_DIR", os.path.join(os.path.dirname(os.path.abspath(__file__)), "vidur"))
sys.path.insert(0, VIDUR_DIR)

TYPICAL_LEN = 129          # median decode length of splitwise_conv (verified)
DECODE_S_PER_TOK = 0.015   # deck's ~15 ms/token
MAX_TOKENS = 4096

_TRACE = None


def _trace():
    global _TRACE
    if _TRACE is None:
        df = pd.read_csv(os.path.join(VIDUR_DIR, "data/processed_traces/splitwise_conv.csv"))
        p = df.num_prefill_tokens.values.astype(int)
        d = df.num_decode_tokens.values.astype(int)
        tot = p + d
        diff = np.clip(tot - MAX_TOKENS, 0, None)
        p = p - np.ceil(diff * p / tot).astype(int)
        d = d - np.ceil(diff * d / tot).astype(int)
        _TRACE = (np.clip(p, 1, None), np.clip(d, 1, None))
    return _TRACE


def _build_config(num_blocks=None, out_dir="/tmp/vidur_out", sched="vllm", num_replicas=1, gsched="round_robin"):
    from vidur.config import SimulationConfig
    argv = [
        "x",
        "--replica_config_device", "a100",
        "--replica_config_model_name", "meta-llama/Meta-Llama-3-8B",
        "--cluster_config_num_replicas", str(num_replicas),
        "--global_scheduler_config_type", gsched,
        "--replica_scheduler_config_type", "vllm",
        "--request_generator_config_type", "synthetic",
        "--synthetic_request_generator_config_num_requests", "50",
        "--length_generator_config_type", "trace",
        "--trace_request_length_generator_config_trace_file", "./data/processed_traces/splitwise_conv.csv",
        "--interval_generator_config_type", "poisson",
        "--poisson_request_interval_generator_config_qps", "2",
        "--no-metrics_config_write_metrics",
        "--no-metrics_config_enable_chrome_trace",
        "--metrics_config_output_dir", out_dir,
        "--log_level", "warning",
    ]
    if sched == "sarathi":  # chunked prefill (vLLM V1-like); strategies hooked too since final-experiments
        argv[argv.index("vllm")] = "sarathi"
        argv += ["--sarathi_scheduler_config_chunk_size", "512",
                 "--sarathi_scheduler_config_batch_size_cap", "128"]
    if num_blocks:   # GPU memory for request notes; the flag is per scheduler type (was vllm-only before)
        argv += [f"--{sched}_scheduler_config_num_blocks", str(num_blocks)]
    old = sys.argv
    sys.argv = argv
    try:
        cfg = SimulationConfig.create_from_cli_args()
    finally:
        sys.argv = old
    return cfg


# ----------------------------------------------------------------------------
# strategies: key(request, now) -> sortable tuple. Lower = served first.
# Every request carries: cls ('chat'|'batch'), ddl (absolute deadline),
# prefill_s (no-load prefill time), pred (predicted decode len), est (decode len
# used for time math, depends on mode).
# Restarted (preempted) requests keep vLLM's behaviour of going first.
# ----------------------------------------------------------------------------
# Per-token decode pace used for batch "time left". "fixed" (default, midterm runs) uses
# DECODE_S_PER_TOK; "live" re-measures it before every scheduling step from the requests
# currently decoding (time since first token / tokens written so far, median).
_PACE = [DECODE_S_PER_TOK]


def _remaining(r):
    if r.cls == "chat":
        return r.prefill_s          # TTFT deadline only needs prefill
    return r.prefill_s + r.est * _PACE[0]


def _live_pace(running, now, min_tokens=8):
    xs = [(now - r._prefill_completed_at) / r.num_processed_decode_tokens
          for r in running
          if r.num_restarts == 0 and r.is_prefill_complete and r.num_processed_decode_tokens >= min_tokens]
    return float(np.median(xs)) if xs else None


def _slack(r, now):
    return r.ddl - now - _remaining(r)


def _late(r, now):
    """'Already late' hopeless test (x_late): past the deadline, remaining work ignored."""
    return r.ddl - now < 0


def _margin(margin_s, chat_margin_s=None):
    """Fixed-margin hopeless test (x_margin): hopeless if d_r - t < m, one constant m for every batch request
    (margin_s), i.e. look-ahead without slack's per-request work estimate. Chats: m = chat_margin_s if given,
    else the chat's own idle prefill time, which is exactly slack's chat test, so only the batch test changes.
    m = 0 is _late."""
    def f(r, now):
        if r.cls == "chat":
            return r.ddl - now < (r.prefill_s if chat_margin_s is None else chat_margin_s)
        return r.ddl - now < margin_s
    return f


def hopeless_fn(strategy, p=None):
    """The test the +Reject hook uses to turn a waiting request away (same test as the order's demotion)."""
    if strategy.startswith("edf_late"):
        return _late
    if strategy.startswith("edf_margin"):
        return _margin(float(p["margin_s"]), p.get("chat_margin_s"))
    return lambda r, now: _slack(r, now) < 0


STARVE_S = 30.0  # SlackSched tiers: batch with < 30 s slack counts as "starving" (our interpretation)


def key_fn(strategy, p=None):
    """p (run parameters) is read only by edf_margin* (margin_s, chat_margin_s) and tiers (tiers_starve_s)."""
    p = p or {}
    if strategy.endswith("_cap") and strategy != "edf_reject_cap":
        # any order + batch cap (experiment pack, x_cap): same order as the base strategy;
        # the cap itself is applied in the hook (run_one sets _batch_cap for every *_cap strategy)
        return key_fn(strategy[:-4], p)
    if strategy == "fcfs":
        return lambda r, now: (r.arrived_at,)
    if strategy == "class":
        return lambda r, now: (r.cls != "chat", r.arrived_at)
    if strategy == "class_triage":   # extra baseline (ours): chat-first FCFS, hopeless to back
        return lambda r, now: (_slack(r, now) < 0, r.cls != "chat", r.arrived_at)
    if strategy == "sjf_prefill":    # extra baseline (ours): shortest *prompt* first (what TTFT depends on)
        return lambda r, now: (r.orig_p, r.arrived_at)
    if strategy == "sjf":
        return lambda r, now: (r.pred, r.arrived_at)
    if strategy == "edf":
        return lambda r, now: (r.ddl,)
    if strategy in ("edf_triage", "edf_reject", "edf_reject_cap"):   # *_reject: same order, but hopeless requests are removed
        return lambda r, now: (_slack(r, now) < 0, r.ddl)
    if strategy in ("edf_late", "edf_late_reject"):   # experiment pack, x_late: QoServe-style "already late" test
        return lambda r, now: (_late(r, now), r.ddl)   # instead of s_r < 0; otherwise identical to edf_triage/edf_reject
    if strategy in ("edf_margin", "edf_margin_reject"):   # x_margin: d_r - t < fixed margin instead of s_r < 0
        h = hopeless_fn(strategy, p)
        return lambda r, now: (h(r, now), r.ddl)
    if strategy == "class_reject":   # vLLM priority mode (chat first) + turn away hopeless requests
        return lambda r, now: (_slack(r, now) < 0, r.cls != "chat", r.arrived_at)
    if strategy == "llf":  # least slack, hopeless to back
        def k(r, now):
            s = _slack(r, now)
            return (s < 0, s)
        return k
    if strategy == "tiers":
        starve = float(p.get("tiers_starve_s", STARVE_S))   # x_tiers_thr sweeps it; absent = 30 s

        def k(r, now):
            s = _slack(r, now)
            if s < 0:
                return (3, r.ddl)
            if r.cls == "chat":
                return (0, s)
            if s < starve:
                return (1, s)
            return (2, r.pred)
        return k
    raise ValueError(strategy)


class _VictimList(list):
    """The scheduler's running list. Vidur picks the request to kick out (when memory runs
    out) with .pop(-1); this subclass lets us choose by a rule instead, and counts kick-outs
    and the work thrown away. Every other use of the list is untouched."""

    def __init__(self, items, rule, stats):
        super().__init__(items)
        self._rule, self._stats = rule, stats

    def _pick(self):
        if self._rule == "latest":            # vLLM default: list is in arrival order, take the last
            return len(self) - 1
        idx = list(range(len(self)))
        batch = [i for i in idx if self[i].cls == "batch"]
        cand = batch or idx                     # batch jobs first, chat only if no batch is running
        if self._rule == "batch_first":         # latest-arrived batch job
            return max(cand, key=lambda i: self[i].arrived_at)
        if self._rule == "cheapest":            # batch job with the least work done (least thrown away)
            return min(cand, key=lambda i: (self[i].num_processed_tokens, -self[i].arrived_at))
        raise ValueError(self._rule)

    def pop(self, i=-1):
        if i == -1 and len(self):
            v = super().pop(self._pick())
            self._stats["kickouts"] += 1
            self._stats["wasted_tokens"] += v.num_processed_tokens
            self._stats["kicked_chat"] += v.cls == "chat"
            return v
        return super().pop(i)


def _hook_scheduler(cls):
    """Re-sort the waiting queue before every scheduling step. Works for both Vidur's
    vLLM (v0, prefill-first) and Sarathi (chunked prefill) schedulers: both take new
    requests from self._request_queue and keep running ones in self._preempted_requests."""
    if getattr(cls, "_slack_hooked", False):
        return
    orig = cls._get_next_batch

    def patched(self):
        kf = getattr(self, "_slack_key", None)
        if kf is not None:
            now = self._slack_clock[0]
            if not isinstance(self._preempted_requests, _VictimList):  # Sarathi rebuilds the list each step
                self._preempted_requests = _VictimList(self._preempted_requests, self._victim_rule, self._victim_stats)
            # Pace first (fix, experiment pack): the rejection test below uses _PACE through _slack, so it must
            # see this GPU's pace, measured now. The old code loaded it after the rejection block, so +Reject
            # used the pace left in _PACE by the previous scheduling step (on two GPUs: often the other GPU's).
            if getattr(self, "_slack_live_pace", False):
                pace = _live_pace(self._preempted_requests, now)
                if pace is not None:
                    self._slack_pace[0] = pace
            _PACE[0] = self._slack_pace[0]   # each GPU uses its own measured pace
            if self._slack_reject and self._request_queue:
                hopeless = getattr(self, "_slack_hopeless", None) or (lambda r, t: _slack(r, t) < 0)
                keep = []
                for r in self._request_queue:
                    if r.num_restarts == 0 and hopeless(r, now):
                        r._rejected_at = now      # turned away: never runs, counts as missed
                    else:
                        keep.append(r)
                self._request_queue = keep
            if len(self._request_queue) > 1:
                self._request_queue.sort(key=lambda r: ((r.num_restarts == 0),) + kf(r, now))
            cap = getattr(self, "_batch_cap", 0)
            if cap:
                # batch cap: at most `cap` batch requests running; new batch requests beyond that wait
                # (hidden from the scheduler for this step, put back right after, still in deadline order)
                room = cap - sum(1 for r in self._preempted_requests if r.cls == "batch")
                keep, held = [], []
                for r in self._request_queue:
                    if r.cls == "batch" and r.num_restarts == 0:
                        if room > 0:
                            room -= 1
                            keep.append(r)
                        else:
                            held.append(r)
                    else:
                        keep.append(r)
                self._request_queue = keep
                out = orig(self)
                self._request_queue = self._request_queue + held
                return out
        return orig(self)

    cls._get_next_batch = patched
    cls._slack_hooked = True


def _install_hook():
    from vidur.scheduler.replica_scheduler.vllm_replica_scheduler import VLLMReplicaScheduler
    from vidur.scheduler.replica_scheduler.sarathi_replica_scheduler import SarathiReplicaScheduler
    if getattr(_install_hook, "_done", False):
        return
    _install_hook._done = True
    _hook_scheduler(VLLMReplicaScheduler)
    _hook_scheduler(SarathiReplicaScheduler)

    # keep a clock the scheduler can read
    from vidur.events.replica_schedule_event import ReplicaScheduleEvent
    orig_h = ReplicaScheduleEvent.handle_event

    def h(self, scheduler, metrics_store):
        rs = scheduler.get_replica_scheduler(self._replica_id)
        if hasattr(rs, "_slack_clock"):
            rs._slack_clock[0] = self.time
        return orig_h(self, scheduler, metrics_store)

    ReplicaScheduleEvent.handle_event = h


# Step-time calibration (x_calib): real vLLM / A100 step time (ms) as a function of Vidur's predicted step time v (ms)
# and the step's decode count nd, fitted on 37.5k back-to-back hardware steps (r9 step logs; steps > 3x Vidur, 1.6%
# of engine time, dropped as stalls). Steps with prompt tokens: a + b*v + c*nd; decode-only steps: a + b*v.
STEP_CALIB = {
    "a100_r9": dict(mixed=(6.4288, 0.7611, 0.3478), decode=(-1.9877, 1.2539)),
}


class _CalibTime:
    """Vidur's ExecutionTime for one step with total and model time scaled to the calibrated step time."""

    def __init__(self, et, f):
        self._et, self._f = et, f

    def __getattr__(self, k):
        return getattr(self._et, k)

    @property
    def total_time(self):
        return self._et.total_time * self._f

    @property
    def model_time(self):
        return self._et.model_time * self._f

    @property
    def model_time_ms(self):
        return self.model_time * 1e3


class _CalibPredictor:
    def __init__(self, pred, coef):
        self._pred, self._c = pred, coef

    def __getattr__(self, k):
        return getattr(self._pred, k)

    def get_execution_time(self, batch, stage):
        et = self._pred.get_execution_time(batch, stage)
        v = et.total_time * 1e3
        if batch.num_prefill_tokens > 0:
            a, b, c = self._c["mixed"]
            ms = a + b * v + c * batch.num_decode_tokens
        else:
            a, b = self._c["decode"]
            ms = a + b * v
        return _CalibTime(et, max(ms, 0.5 * v) / v)


def gen_workload(p, rng):
    """Optional keys (experiment pack; absent = old behaviour, bit-for-bit):
      draw_n        draw the workload for draw_n requests, keep the first n (draw_n >= n). Because sizes,
                    gaps and labels are drawn one block after the other, a workload is a prefix of a longer
                    one only if it is drawn with the longer one's n. draw_n=2500, n=1500 reproduces the
                    shipped real-GPU workloads; draw_n=8000 gives prefixes of the n=8000 simulator runs.
      batch_long_q  e.g. 0.9: every batch request gets its output length resampled from the top
                    (1 - batch_long_q) of the trace's output lengths (clipped so prompt+output <= 4096);
                    prompts, chats, labels and arrival times are unchanged (separate random stream).
    """
    n = p["n"]
    nd = p.get("draw_n")
    if nd and int(nd) != n:
        if int(nd) < n:
            raise ValueError("draw_n must be >= n")
        q = dict(p, n=int(nd))
        q.pop("draw_n")
        t, P, D, is_chat, z = gen_workload(q, rng)
        return t[:n], P[:n], D[:n], is_chat[:n], z[:n]
    P, D = _trace()
    idx = rng.integers(0, len(P), n)
    qps = p["qps"]
    arr = p.get("arrivals", "vidur_poisson")
    if arr == "vidur_poisson":     # what Vidur's PoissonRequestIntervalGenerator does: clip at 3/qps
        gaps = np.minimum(rng.exponential(1 / qps, n), 3 / qps)
    elif arr == "poisson":
        gaps = rng.exponential(1 / qps, n)
    elif arr.startswith("gamma"):   # gamma_cv2 => CV=2 bursty arrivals
        cv = float(arr.split("cv")[1])
        k = 1 / cv ** 2
        gaps = rng.gamma(k, (1 / qps) / k, n)
    elif arr.startswith("trace"):
        # real arrival times: "trace_conv" or "trace_code" (Splitwise traces shipped with Vidur).
        # Draw the Poisson gaps anyway (and discard them) so sizes, chat/batch labels and noise
        # stay identical to the "poisson" run with the same seed; only the timing changes.
        rng.exponential(1 / qps, n)
        name = {"trace_conv": "splitwise_conv", "trace_code": "splitwise_code"}[arr]
        a = pd.read_csv(os.path.join(VIDUR_DIR, f"data/processed_traces/{name}.csv")).arrived_at.values
        g = np.diff(a)
        start = np.random.default_rng(1000 + p.get("seed", 0)).integers(0, len(g))
        gaps = np.concatenate([[0.0], np.take(g, np.arange(start, start + n - 1), mode="wrap")])
        gaps *= (n - 1) / qps / gaps.sum()   # stretch so the average rate is exactly qps
    else:
        raise ValueError(arr)
    t = np.cumsum(gaps)
    t -= t[0]
    is_chat = rng.random(n) < p.get("chat_frac", 0.5)
    z = rng.standard_normal(n)
    Pw, Dw = P[idx], D[idx]
    bq = p.get("batch_long_q")
    if bq:   # long batch outputs (x_longbatch); own random stream so everything else stays identical
        pool = np.flatnonzero(D >= np.quantile(D, float(bq)))
        lrng = np.random.default_rng(10_000 + int(p.get("seed", 0)))
        long_d = D[pool[lrng.integers(0, len(pool), n)]]
        b = ~is_chat
        Dw = Dw.copy()
        Dw[b] = np.clip(np.minimum(long_d[b], MAX_TOKENS - Pw[b]), 1, None)
    return t, Pw, Dw, is_chat, z


def run_one(p):
    """p keys: strategy, qps, n, seed, sigma, mode(rank|point|upper), chat_frac,
    batch_ddl, arrivals, num_blocks, sched(vllm|sarathi), pace(fixed|live), chat_slo_s,
    victim(latest|batch_first|cheapest), route(None|shared|separate),
    batch_cap (with any *_cap strategy), draw_n, batch_long_q (see gen_workload),
    margin_s / chat_margin_s (edf_margin*), tiers_starve_s (tiers)."""
    t0 = _time.time()
    from vidur.config import SimulationConfig  # noqa
    from vidur.entities import Request, Batch
    from vidur.simulator import Simulator
    from vidur.utils.random import set_seeds
    _install_hook()

    # Vidur uses class-level id counters; reset so replica id == 0 in every run
    from vidur.entities import Replica, Cluster
    for C in (Request, Batch, Replica, Cluster):
        C._id = -1
    from vidur.entities.batch_stage import BatchStage
    BatchStage._id = -1

    seed = p.get("seed", 0)
    set_seeds(seed)
    rng = np.random.default_rng(seed)
    # route: None = one GPU; "shared" = 2 GPUs, each request to the GPU with the shortest
    # waiting line (Vidur's LOR splitter); "separate" = 2 GPUs, chat always on GPU 0, batch on GPU 1
    route = p.get("route")
    cfg = _build_config(p.get("num_blocks"), out_dir=p.get("out_dir", "/tmp/vidur_out"),
                        sched=p.get("sched", "vllm"), num_replicas=1 if route is None else 2,
                        gsched="lor" if route == "shared" else "round_robin")
    t, P, D, is_chat, z = gen_workload(p, rng)
    sigma = p.get("sigma", 0.0)
    mode = p.get("mode", "point")
    batch_ddl = p.get("batch_ddl", 120.0)

    holder = {}

    def init_q(self):
        pred_tp = self._scheduler._replica_schedulers[0]._replica_stage_schedulers[0]._execution_time_predictor
        cache = {}

        def prefill_s(n):
            b = (n + 15) // 16 * 16
            if b not in cache:
                rr = Request(0.0, int(b), 1)
                cache[b] = pred_tp.get_execution_time(Batch(0, [rr], [int(b)]), 0).total_time
            return cache[b]

        reqs = []
        import heapq
        from vidur.events import RequestArrivalEvent
        for i in range(len(t)):
            r = Request(float(t[i]), int(P[i]), int(D[i]))
            r.cls = "chat" if is_chat[i] else "batch"
            r.orig_p, r.orig_d = int(P[i]), int(D[i])
            r.prefill_s = prefill_s(int(P[i]))
            r.pred = D[i] * math.exp(sigma * z[i])
            if mode == "rank":
                r.est = TYPICAL_LEN
            elif mode == "point":
                r.est = r.pred
            elif mode == "upper":
                r.est = r.pred * math.exp(1.28 * sigma)
            elif mode.startswith("inflate"):   # pure pessimism control: guess x k, no extra information
                r.est = r.pred * float(mode[7:])
            if r.cls == "chat":
                r.slo = max(p.get("chat_slo_s", 0.5), 5 * r.prefill_s)
                r.ddl = r.arrived_at + r.slo
            else:
                r.slo = batch_ddl
                r.ddl = r.arrived_at + batch_ddl
            reqs.append(r)
            self._add_event(RequestArrivalEvent(r.arrived_at, r))
        holder["reqs"] = reqs

    Simulator._init_event_queue = init_q
    sim = Simulator(cfg)
    # Wrapped after init_q ran, so prefill_s (chat targets, slack) keeps Vidur's idle estimate, as on the hardware.
    if p.get("step_calib"):
        coef = STEP_CALIB[p["step_calib"]]
        for rs in sim._scheduler._replica_schedulers.values():
            for ss in rs._replica_stage_schedulers.values():
                ss._execution_time_predictor = _CalibPredictor(ss._execution_time_predictor, coef)
    step_ends = []
    if p.get("ft_delay_steps"):
        from vidur.entities import Batch as _B
        orig_end = _B.on_batch_end

        def on_end(self, time):
            step_ends.append((self.replica_id, time))
            return orig_end(self, time)
        _B.on_batch_end = on_end
    stats = dict(kickouts=0, wasted_tokens=0, kicked_chat=0)   # summed over GPUs
    for rs in sim._scheduler._replica_schedulers.values():      # same policy on every GPU
        rs._slack_key = key_fn(p["strategy"], p)
        rs._slack_clock = [0.0]
        rs._slack_live_pace = p.get("pace", "fixed") == "live"
        rs._slack_pace = [DECODE_S_PER_TOK]
        rs._slack_reject = "_reject" in p["strategy"]
        rs._slack_hopeless = hopeless_fn(p["strategy"], p)
        rs._batch_cap = p.get("batch_cap", 32) if p["strategy"].endswith("_cap") else 0
        rs._victim_rule = p.get("victim", "latest")
        rs._victim_stats = stats
    _PACE[0] = DECODE_S_PER_TOK
    if route == "separate":
        gs = sim._scheduler

        def split_by_class():
            gs.sort_requests()
            out = []
            while gs._request_queue:
                r = gs._request_queue.pop(0)
                out.append((0 if r.cls == "chat" else 1, r))
            return out
        gs.schedule = split_by_class
    sim.run()
    reqs = holder["reqs"]
    k = int(p.get("ft_delay_steps") or 0)
    if k:
        # first token delivered k engine steps after the step that wrote it (vLLM's async output queue); scoring only
        # shortcut: one GPU only (step ends are not split by replica), upgrade if a routed grid needs it
        if route is not None:
            raise ValueError("ft_delay_steps needs one GPU")
        ends = np.array(sorted(t for _, t in step_ends))
        for r in reqs:
            if not hasattr(r, "_rejected_at"):
                j = np.searchsorted(ends, r._prefill_completed_at, side="right") + k - 1
                r._ft_shift_at = float(ends[min(j, len(ends) - 1)])
    out = summarize(reqs, p, _time.time() - t0)
    out.update(stats)
    return out


def summarize(reqs, p, wall):
    rows = []
    for r in reqs:
        rej = hasattr(r, "_rejected_at")
        if rej:   # turned away: never served, so it misses every target
            ttft = e2e = tpot = np.inf
            done_t = np.nan
        else:
            ttft = getattr(r, "_ft_shift_at", r._prefill_completed_at) - r.arrived_at
            e2e = r._completed_at - r.arrived_at
            tpot = (r._completed_at - r._prefill_completed_at) / max(r.orig_d - 1, 1)
            done_t = r._completed_at
        rows.append((r.cls == "chat", ttft, e2e, tpot, r.slo, r.arrived_at, done_t, r.num_restarts,
                     r.prefill_s, rej))
    a = np.array(rows, dtype=float)
    chat = a[:, 0] == 1
    bat = ~chat
    ttft, e2e, tpot, slo, arr, done = a[:, 1], a[:, 2], a[:, 3], a[:, 4], a[:, 5], a[:, 6]
    rej = a[:, 9] == 1
    served_chat = chat & ~rej
    chat_ok = (ttft <= slo) & chat
    chat_ok_tpot = chat_ok & (tpot <= 0.050)
    bat_ok = (e2e <= slo) & bat
    span = arr.max()
    makespan = np.nanmax(done)
    # steady-state window: drop first and last 20% of arrivals
    lo, hi = np.quantile(arr, [0.2, 0.8])
    mid = (arr >= lo) & (arr <= hi)
    out = dict(p)
    out.update(
        chat_ontime=chat_ok.sum() / chat.sum(),
        chat_ontime_tpot=chat_ok_tpot.sum() / chat.sum(),
        chat_tpot_ok=((tpot <= 0.05) & chat).sum() / chat.sum(),
        chat_ttft_le1=((ttft <= 1.0) & chat).sum() / chat.sum(),
        chat_ttft_le2=((ttft <= 2.0) & chat).sum() / chat.sum(),
        chat_ttft_le5=((ttft <= 5.0) & chat).sum() / chat.sum(),
        chat_ttft_le30=((ttft <= 30.0) & chat).sum() / chat.sum(),
        p999_chat_ttft=np.quantile(ttft[chat], 0.999),
        chat_short_ontime=(chat_ok & (slo <= 0.5)).sum() / (chat & (slo <= 0.5)).sum(),
        chat_long_ontime=(chat_ok & (slo > 0.5)).sum() / max((chat & (slo > 0.5)).sum(), 1),
        batch_ontime=bat_ok.sum() / bat.sum(),
        goodput_span=(chat_ok.sum() + bat_ok.sum()) / span,
        goodput_makespan=(chat_ok.sum() + bat_ok.sum()) / makespan,
        eff_qps=len(arr) / span,
        p99_chat_ttft=np.quantile(ttft[chat], 0.99),     # inf if over 1% of chats were turned away
        p50_chat_ttft=np.quantile(ttft[chat], 0.50),
        p99_chat_ttft_served=np.quantile(ttft[served_chat], 0.99) if served_chat.any() else np.nan,
        max_batch_e2e=e2e[bat].max(),
        chat_rejected=(rej & chat).sum() / chat.sum(),
        batch_rejected=(rej & bat).sum() / bat.sum(),
        chat_rejected_mid=(rej & chat & mid).sum() / (chat & mid).sum(),
        batch_rejected_mid=(rej & bat & mid).sum() / (bat & mid).sum(),
        chat_ontime_mid=(chat_ok & mid).sum() / (chat & mid).sum(),
        batch_ontime_mid=(bat_ok & mid).sum() / (bat & mid).sum(),
        chat_ontime_first1k=(chat_ok[:1000]).sum() / chat[:1000].sum(),
        chat_ontime_last1k=(chat_ok[-1000:]).sum() / chat[-1000:].sum(),
        restarts=a[:, 7].sum(),
        makespan=makespan,
        frac_chat_slo_gt_05=(slo[chat] > 0.5).mean(),
        median_prefill_s=np.median(a[:, 8]),
        wall=wall,
    )
    out.update(_windowed(chat, bat, chat_ok, chat_ok_tpot, bat_ok, rej, ttft, e2e, slo, arr, mid))
    out.update(_timing(reqs, a, mid))
    return out


def _timing(reqs, a, mid):
    """x_calib diagnostics (new keys only). TPOT as the hardware rescore computes it: served requests with > 1 output
    token, middle 60%. Chat waits: arrival -> first scheduled -> first token, served chats, middle 60%."""
    chat, rej = a[:, 0] == 1, a[:, 9] == 1
    d = np.array([r.orig_d for r in reqs])
    ok = ~rej & (d > 1)
    sc = chat & ~rej & mid
    wait = np.array([np.nan if hasattr(r, "_rejected_at") else r._scheduled_at - r.arrived_at for r in reqs])
    to_ft = np.array([np.nan if hasattr(r, "_rejected_at") else r._prefill_completed_at - r._scheduled_at for r in reqs])
    return dict(
        median_tpot_ms_mid=float(np.median(a[ok & mid, 3]) * 1e3) if (ok & mid).any() else np.nan,
        median_tpot_ms_all=float(np.median(a[ok, 3]) * 1e3) if ok.any() else np.nan,
        chat_wait_med_ms_mid=float(np.median(wait[sc]) * 1e3) if sc.any() else np.nan,
        chat_sched_to_ft_med_ms_mid=float(np.median(to_ft[sc]) * 1e3) if sc.any() else np.nan,
    )


def _q(x, q):
    """np.quantile, but inf (turned-away requests) stays inf instead of turning into nan."""
    if not len(x):
        return np.nan
    with np.errstate(invalid="ignore"):
        v = float(np.quantile(x, q))
    return np.inf if np.isnan(v) and np.isinf(x).any() else v


def _frac(num, den):
    return num.sum() / den.sum() if den.any() else np.nan


def _windowed(chat, bat, chat_ok, chat_ok_tpot, bat_ok, rej, ttft, e2e, slo, arr, mid):
    """Experiment-pack metrics (new keys only; every older key above is unchanged).
    *_mid: middle 60% of arrivals, the same window as chat_ontime_mid (audit M1/F1).
    *_first3rd / *_last3rd: arrivals in the first / last third of the arrival span, like Tab. long on hardware."""
    served_chat = chat & ~rej
    t1, t2 = np.quantile(arr, [1 / 3, 2 / 3])
    th = {"first3rd": arr <= t1, "last3rd": arr >= t2}
    o = dict(
        chat_ontime_tpot_mid=_frac(chat_ok_tpot & mid, chat & mid),       # "fully on time", middle 60%
        p99_chat_ttft_mid=_q(ttft[chat & mid], 0.99),                     # rejected chats count as inf
        p99_chat_ttft_served_mid=_q(ttft[served_chat & mid], 0.99),
        p50_chat_ttft_mid=_q(ttft[chat & mid], 0.50),
        chat_within2x_mid=_frac((ttft <= 2 * slo) & chat & mid, chat & mid),   # soft metric (audit N6)
    )
    for k, w in th.items():
        o[f"chat_ontime_{k}"] = _frac(chat_ok & w, chat & w)
        o[f"chat_ontime_tpot_{k}"] = _frac(chat_ok_tpot & w, chat & w)
        o[f"batch_ontime_{k}"] = _frac(bat_ok & w, bat & w)
        o[f"chat_rejected_{k}"] = _frac(rej & chat & w, chat & w)
        o[f"batch_rejected_{k}"] = _frac(rej & bat & w, bat & w)
        served_b = e2e[bat & w & ~rej]
        o[f"max_batch_e2e_served_{k}"] = float(served_b.max()) if len(served_b) else np.nan
        o[f"p90_batch_e2e_served_{k}"] = _q(served_b, 0.90)
    return o


if __name__ == "__main__":
    os.chdir(VIDUR_DIR)
    import json
    p = json.loads(sys.argv[1])
    print(json.dumps(run_one(p), default=float))
