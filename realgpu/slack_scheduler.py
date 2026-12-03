"""SlackSched policies inside vLLM's own scheduler (vLLM 0.34, V1 engine).

Start vLLM with:  --scheduler-cls slack_scheduler.SlackScheduler   (this folder on PYTHONPATH)
Before every scheduling step, the waiting line is re-sorted by the active policy, the same rules as
`key_fn` in slacksim.py (the simulator). Everything else (batching, memory, kick-outs) is vLLM's own.

Per-request info comes from the request's `vllm_xargs` (sent by loadgen.py):
  budget_ms  time allowed from arrival to the deadline (chat: first word; batch: whole answer)
  cls        "chat" or "batch"
The deadline is arrival_time (set by vLLM when the request arrives) + budget, so no clock syncing is needed.

The active policy is read from the file named by SLACK_POLICY_FILE (default /tmp/slack_policy), which
loadgen.py writes before each run: none | edf | edf_triage | llf | tiers.
Prompt-reading time estimate: the calibration fit in SLACK_CALIB (results/calib.json).
Word pace: measured live, as a moving average of the time between scheduling steps while requests run.
"""
import json
import os
import time

from vllm.v1.core.sched.async_scheduler import AsyncScheduler

STARVE_S = 30.0          # tiers: a batch request with < 30 s slack counts as starving (as in slacksim.py)


def _info(r):
    sp = getattr(r, "sampling_params", None)
    xa = (getattr(sp, "extra_args", None) or {}) if sp is not None else {}
    budget = float(xa.get("budget_ms", 120000)) / 1000.0
    return r.arrival_time + budget, xa.get("cls", "batch")


def make_key(policy, now, prefill_est, pace):
    """Sort key for one waiting request; smaller goes first. Mirrors slacksim.key_fn."""
    def key(r):
        ddl, cls = _info(r)
        left = prefill_est(r.num_prompt_tokens) + (0.0 if cls == "chat" else r.max_tokens * pace)
        s = ddl - now - left
        if policy == "edf":
            k = (ddl,)
        elif policy == "edf_triage":
            k = (s < 0, ddl)
        elif policy == "llf":
            k = (s < 0, s)
        elif policy == "tiers":
            if s < 0:
                k = (3, ddl)
            elif cls == "chat":
                k = (0, s)
            elif s < STARVE_S:
                k = (1, s)
            else:
                k = (2, r.max_tokens)
        else:
            raise ValueError(policy)
        preempted = getattr(r.status, "name", str(r.status)) == "PREEMPTED"
        return (0 if preempted else 1,) + k      # kicked-out requests keep going first, as in vLLM
    return key


class SlackScheduler(AsyncScheduler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        c = json.load(open(os.environ["SLACK_CALIB"]))
        a, b, q = c["prefill_fit"]
        self._prefill_est = lambda P: a + b * P + q * P * P
        self._pace = float(c.get("decode_s_per_tok", 0.015))
        self._last_step = None
        self._policy_file = os.environ.get("SLACK_POLICY_FILE", "/tmp/slack_policy")
        self._policy, self._policy_mtime = "none", None
        self._steps_sorted = 0

    def _read_policy(self):
        try:
            m = os.stat(self._policy_file).st_mtime
            if m != self._policy_mtime:
                self._policy = open(self._policy_file).read().strip() or "none"
                self._policy_mtime = m
        except OSError:
            self._policy = "none"
        return self._policy

    def schedule(self, *args, **kwargs):
        now = time.time()
        if self._last_step is not None and self.running:
            dt = now - self._last_step
            if dt < 1.0:                                  # skip idle gaps
                self._pace = 0.95 * self._pace + 0.05 * dt
        self._last_step = now
        policy = self._read_policy()
        if policy != "none" and len(self.waiting) > 1:
            items = sorted(list(self.waiting), key=make_key(policy, now, self._prefill_est, self._pace))
            self.waiting.clear()
            self.waiting.extend(items)
            self._steps_sorted += 1
        return super().schedule(*args, **kwargs)
