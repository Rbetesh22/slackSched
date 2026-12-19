"""Unit-style tests for realgpu/slack_scheduler.py against a test double of vLLM's AsyncScheduler.

    python tests/test_slack_scheduler.py [path/to/slackSched-main]   (the repo path enables the slacksim checks)

What this can check: the sort keys match slacksim.key_fn (incl. edf_late), the default-off path schedules
exactly like the base class, and the step log's records are consistent with what was scheduled. What it
cannot check: that vLLM 0.34's real Scheduler has the attributes and call order the double imitates.
"""
import json
import os
import random
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "fakevllm"))
sys.path.insert(0, os.path.join(HERE, "..", ".."))
TMP = tempfile.mkdtemp(prefix="r9test_")
CALIB = os.path.join(HERE, "..", "..", "results", "calib.json")
os.environ["SLACK_CALIB"] = CALIB
os.environ["SLACK_POLICY_FILE"] = os.path.join(TMP, "policy")

from vllm.v1.core.sched.async_scheduler import AsyncScheduler, Req, Status  # noqa: E402  (the test double)
import slack_scheduler as ss  # noqa: E402

FAILS = []


def check(cond, msg):
    if not cond:
        FAILS.append(msg)
        print("FAIL:", msg)


def set_policy(p):
    with open(os.environ["SLACK_POLICY_FILE"], "w") as f:
        f.write(p)
    t = time.time() + random.random()        # force a new mtime even within one clock tick
    os.utime(os.environ["SLACK_POLICY_FILE"], (t, t))


def write_ctl(ctl, path):
    with open(ctl, "w") as f:
        f.write(path)
    t = time.time() + random.random()
    os.utime(ctl, (t, t))


def make_reqs(n, seed, t0, spread=2.0, tag=True):
    rng = random.Random(seed)
    out = []
    for i in range(n):
        chat = rng.random() < 0.5
        P, D = rng.randint(20, 1500), rng.randint(2, 40)
        arr = t0 + rng.random() * spread
        budget = int(rng.uniform(300, 3000)) if chat else 120000
        xa = {"budget_ms": budget, "cls": "chat" if chat else "batch"}
        if tag:
            xa["rid"] = i
        out.append(Req(f"cmpl-{seed}-{i}", P, D, arr, xa))
    return out


def run_engine(sched, reqs, depth=2, step_s=0.0005, trace=None):
    """Engine-core loop with a batch queue (async scheduling): schedule ahead while fewer than `depth` steps
    are in flight, otherwise wait for the oldest step and call update_from_output."""
    for r in reqs:
        sched.add_request(r)
    q = []
    steps = 0
    while sched.requests or q:
        so = None
        if len(q) < depth and sched.requests:
            so = sched.schedule()
            if trace is not None:
                trace.append({k: v for k, v in so.num_scheduled_tokens.items()})
            if so.total_num_scheduled_tokens > 0:
                q.append(so)
                steps += 1
            else:
                so = None
        if q and (len(q) >= depth or so is None):
            time.sleep(step_s)
            sched.update_from_output(q.pop(0), None)
        if steps > 100000:
            raise RuntimeError("engine loop did not finish")
    return steps


# ---------------------------------------------------------------- 1. keys mirror slacksim.key_fn
def test_keys_match_slacksim(repo):
    if not repo:
        print("skip: slacksim key comparison (no repo path given)")
        return
    sys.path.insert(0, repo)
    import slacksim
    c = json.load(open(CALIB))
    a, b, q = c["prefill_fit"]
    pest = lambda P: a + b * P + q * P * P  # noqa: E731
    pace = 0.02
    slacksim._PACE[0] = pace
    for seed in range(5):
        now = 1000.0
        reqs = make_reqs(300, seed, now - 60, spread=60)
        for r in reqs:                       # mix of hopeless, late and fine requests
            r.arrival_time = now - random.Random(hash(r.request_id)).uniform(0, 130)
            r.status = Status.WAITING

        class Sim:
            def __init__(self, r):
                ddl, cls = ss._info(r)
                self.cls, self.ddl, self.prefill_s = cls, ddl, pest(r.num_prompt_tokens)
                self.est = self.pred = r.max_tokens
                self.arrived_at = r.arrival_time

        sims = [Sim(r) for r in reqs]
        for pol in ["edf", "edf_triage", "edf_late", "llf", "tiers"]:
            mine = sorted(range(len(reqs)), key=lambda i: ss.make_key(pol, now, pest, pace)(reqs[i]))
            kf = slacksim.key_fn(pol)
            theirs = sorted(range(len(reqs)), key=lambda i: kf(sims[i], now))
            check(mine == theirs, f"order differs from slacksim for {pol} (seed {seed})")
    # edf_late semantics spelled out: past deadline last, then earliest deadline
    r_late = Req("late", 100, 10, 900.0, {"budget_ms": 500, "cls": "chat"})        # deadline 900.5 < now
    r_soon = Req("soon", 4000, 10, 999.9, {"budget_ms": 300, "cls": "chat"})       # hopeless by slack, not late
    r_far = Req("far", 100, 10, 950.0, {"budget_ms": 120000, "cls": "batch"})
    order = sorted([r_late, r_far, r_soon], key=ss.make_key("edf_late", 1000.0, pest, pace))
    check([r.request_id for r in order] == ["soon", "far", "late"], f"edf_late order {[r.request_id for r in order]}")
    order = sorted([r_late, r_far, r_soon], key=ss.make_key("edf_triage", 1000.0, pest, pace))
    check([r.request_id for r in order] == ["far", "late", "soon"], f"edf_triage order {[r.request_id for r in order]}")
    print("keys vs slacksim: checked")


# ---------------------------------------------------------------- 2. default off = base class behaviour
def test_default_off_identical():
    os.environ.pop("SLACK_STEP_LOG", None)
    for pol in ["none", "edf_triage"]:
        set_policy(pol)
        t0 = time.time()
        base_trace, mine_trace = [], []
        base = AsyncScheduler()
        run_engine(base, make_reqs(200, 7, t0, tag=False), trace=base_trace)
        mine = ss.SlackScheduler()
        check(mine._step_ctl is None, "step log should be off without SLACK_STEP_LOG")
        run_engine(mine, make_reqs(200, 7, t0, tag=False), trace=mine_trace)
        if pol == "none":
            check(base_trace == mine_trace, "policy none without step log must schedule exactly like the base class")
        else:
            check(base_trace != mine_trace, "edf_triage should change the order (sanity)")
    print("default off: checked")


# ---------------------------------------------------------------- 3. step log contents
def read_log(path):
    recs = [json.loads(l) for l in open(path)]
    return [r for r in recs if r["k"] == "s"], [r for r in recs if r["k"] == "r"]


def test_step_log(pol):
    ctl = os.path.join(TMP, f"ctl_{pol}")
    os.environ["SLACK_STEP_LOG"] = ctl
    set_policy(pol)
    log = os.path.join(TMP, f"steps_{pol}.jsonl")
    write_ctl(ctl, log)
    t0 = time.time()
    reqs = make_reqs(150, 3, t0, spread=0.0)
    sched = ss.SlackScheduler()
    nsteps = run_engine(sched, reqs)
    steps, firsts = read_log(log)
    check(len(steps) >= nsteps, f"{pol}: {len(steps)} step records for {nsteps} steps")
    check(all(s["tu"] is not None for s in steps if s["tok"] > 0), f"{pol}: some steps never matched update_from_output")
    check(all(sum(c for c, _ in s["pf"]) + s["nd"] == s["tok"] for s in steps), f"{pol}: prefill + decode != tokens")
    check(all(s["tok"] <= 512 for s in steps), f"{pol}: step over budget")
    check(all(s["tu"] >= s["t"] for s in steps if s["tu"]), f"{pol}: update before schedule")
    check(sum(c for s in steps for c, _ in s["pf"]) == sum(r.num_prompt_tokens for r in reqs), f"{pol}: prefill tokens")
    nd = sum(s["nd"] for s in steps)
    lo, hi = sum(r.max_tokens - 1 for r in reqs), sum(r.max_tokens for r in reqs)
    check(lo <= nd <= hi, f"{pol}: decode slots {nd} not in [{lo}, {hi}]")
    check(sorted(f["rid"] for f in firsts) == list(range(len(reqs))), f"{pol}: one first-token record per request")
    check(all(f["arr"] <= f["s1"] <= f["ft"] for f in firsts), f"{pol}: arrival <= first scheduled <= first token")
    check(all(b >= 0 and c > 0 for s in steps for c, b in s["pf"]), f"{pol}: chunk sizes / contexts")
    check(any(b > 0 for s in steps for _, b in s["pf"]), f"{pol}: no continued prompt chunk seen")
    if pol == "none":
        check(all(s["ts"] == 0 for s in steps), "no sort time with policy none")
    else:
        check(any(s["ts"] > 0 for s in steps), f"{pol}: sort time missing")
    check(all(s["nw0"] >= 0 and s["nr"] <= 128 for s in steps), f"{pol}: queue counts")
    check(all(s["kv"] == 0.25 for s in steps), f"{pol}: kv usage")
    print(f"step log ({pol}): {len(steps)} steps, {len(firsts)} first tokens, "
          f"median bookkeeping {sorted(s['tl'] for s in steps)[len(steps) // 2] * 1e6:.0f} us")
    return sched, ctl


def test_ctl_switch():
    sched, ctl = test_step_log("edf_late")
    a = os.path.join(TMP, "a.jsonl")
    b = os.path.join(TMP, "b.jsonl")
    write_ctl(ctl, a)
    run_engine(sched, make_reqs(30, 11, time.time()))
    write_ctl(ctl, b)
    run_engine(sched, make_reqs(30, 12, time.time()))
    write_ctl(ctl, "")
    run_engine(sched, make_reqs(30, 13, time.time()))
    sa, fa = read_log(a)
    sb, fb = read_log(b)
    check(len(fa) == 30 and len(fb) == 30, f"switching logs: {len(fa)} / {len(fb)} first tokens")
    check(sb[0]["i"] == 0, "step numbering restarts with a new log")
    nb = len(open(b).read())
    run_engine(sched, make_reqs(10, 14, time.time()))
    check(len(open(b).read()) == nb, "nothing logged after the control file is emptied")
    write_ctl(ctl, b)                       # same path again: starts afresh (appends), state reset
    run_engine(sched, make_reqs(10, 15, time.time()))
    _, fb2 = read_log(b)
    check(len(fb2) == 40, f"rewriting the same path keeps logging ({len(fb2)})")
    print("control file switching: checked")


def test_errors_do_not_break_serving():
    ctl = os.path.join(TMP, "ctl_err")
    os.environ["SLACK_STEP_LOG"] = ctl
    write_ctl(ctl, os.path.join(TMP, "err.jsonl"))
    set_policy("edf")
    sched = ss.SlackScheduler()

    class Boom:
        @property
        def usage(self):
            raise RuntimeError("no usage here")
    sched.kv_cache_manager = Boom()
    run_engine(sched, make_reqs(40, 5, time.time()))
    steps, _ = read_log(os.path.join(TMP, "err.jsonl"))
    check(steps and all(s["kv"] is None for s in steps), "kv usage failure should only blank the field")
    sched2 = ss.SlackScheduler()
    sched2.requests = None                   # makes _record_step raise
    write_ctl(ctl, os.path.join(TMP, "err2.jsonl"))
    try:
        run_engine(sched2, [])
        sched2.requests = {}
        n = run_engine(sched2, make_reqs(20, 6, time.time()))
        check(n > 0, "serving continues")
    except Exception as e:  # noqa
        check(False, f"logging error leaked into serving: {e!r}")
    # a running request without the attributes the snapshot reads: logging stops, scheduling goes on
    sched3 = ss.SlackScheduler()
    write_ctl(ctl, os.path.join(TMP, "err3.jsonl"))
    class FailOnce(list):                    # the snapshot iterates first and fails; vLLM's own pass works
        failed = False

        def __iter__(self):
            if not FailOnce.failed:
                FailOnce.failed = True
                raise RuntimeError("unexpected request object")
            return super().__iter__()
    sched3.running = FailOnce()
    try:
        out = sched3.schedule()
        check(out is not None and sched3._step_ctl is None, "snapshot failure should disable the log only")
    except Exception as e:  # noqa
        check(False, f"snapshot error leaked into serving: {e!r}")
    print("error handling: checked")


def test_no_update_hook():
    """If vLLM never calls update_from_output with the same object, records still come out (tu = None)."""
    ctl = os.path.join(TMP, "ctl_noupd")
    os.environ["SLACK_STEP_LOG"] = ctl
    log = os.path.join(TMP, "noupd.jsonl")
    write_ctl(ctl, log)
    set_policy("none")
    sched = ss.SlackScheduler()
    def update(so, mro):
        import types
        return ss.SlackScheduler.update_from_output(sched, types.SimpleNamespace(**vars(so)), mro)   # a copy: id() never matches
    sched.update_from_output = update
    run_engine(sched, make_reqs(200, 8, time.time()))
    steps, _ = read_log(log)
    check(len(steps) > 0 and all(s["tu"] is None for s in steps), "unmatched steps should flush with tu None")
    print(f"unmatched update: {len(steps)} records flushed")


if __name__ == "__main__":
    repo = sys.argv[1] if len(sys.argv) > 1 else None
    test_keys_match_slacksim(repo)
    test_default_off_identical()
    test_step_log("none")
    test_step_log("edf_triage")
    test_ctl_switch()
    test_errors_do_not_break_serving()
    test_no_update_hook()
    print("ALL OK" if not FAILS else f"{len(FAILS)} FAILURES")
    sys.exit(1 if FAILS else 0)
