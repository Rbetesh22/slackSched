"""SlackSched policies inside vLLM's own scheduler (vLLM 0.34, V1 engine).

Start vLLM with:  --scheduler-cls slack_scheduler.SlackScheduler   (this folder on PYTHONPATH)
Before every scheduling step, the waiting line is re-sorted by the active policy, the same rules as
`key_fn` in slacksim.py (the simulator). Everything else (batching, memory, kick-outs) is vLLM's own.

Per-request info comes from the request's `vllm_xargs` (sent by loadgen.py):
  budget_ms  time allowed from arrival to the deadline (chat: first word; batch: whole answer)
  cls        "chat" or "batch"
  rid        (optional, loadgen --tag_rid) the load generator's request index, only used by the step log
The deadline is arrival_time (set by vLLM when the request arrives) + budget, so no clock syncing is needed.

The active policy is read from the file named by SLACK_POLICY_FILE (default /tmp/slack_policy), which
loadgen.py writes before each run: none | edf | edf_triage | edf_late | llf | tiers.
Prompt-reading time estimate: the calibration fit in SLACK_CALIB (results/calib.json).
Word pace: measured live, as a moving average of the time between scheduling steps while requests run.

Step log (off unless SLACK_STEP_LOG is set): SLACK_STEP_LOG names a control file; while that file holds a
path, one JSON line per engine step is appended there (see _record_step for the fields), plus one line per
request when its first token is produced. An empty or missing control file means no logging. With the
policy "none" and no step log, scheduling is exactly vLLM's own.
"""
import collections
import json
import os
import sys
import time

from vllm.v1.core.sched.async_scheduler import AsyncScheduler

STARVE_S = 30.0          # tiers: a batch request with < 30 s slack counts as starving (as in slacksim.py)
MAX_PENDING = 64         # step records waiting for their update_from_output call


def _xargs(r):
    sp = getattr(r, "sampling_params", None)
    return (getattr(sp, "extra_args", None) or {}) if sp is not None else {}


def _info(r):
    xa = _xargs(r)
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
        elif policy == "edf_late":        # slacksim edf_late: past-deadline requests last, remaining work ignored
            k = (ddl - now < 0, ddl)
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
        self._step_ctl = os.environ.get("SLACK_STEP_LOG") or None
        self._step_mtime, self._step_path, self._step_f = None, None, None
        self._step_reset()

    def _step_reset(self):
        self._step_i = 0
        self._pending = collections.OrderedDict()   # id(scheduler output) -> (output, record, requests finishing prefill)
        self._first_sched = {}                       # request id -> time first scheduled
        self._ft_done = set()

    def _read_policy(self):
        try:
            m = os.stat(self._policy_file).st_mtime
            if m != self._policy_mtime:
                self._policy = open(self._policy_file).read().strip() or "none"
                self._policy_mtime = m
        except OSError:
            self._policy = "none"
        return self._policy

    def _step_file(self):
        """The open step-log file, or None. Follows the control file (checked by mtime, like the policy file)."""
        try:
            m = os.stat(self._step_ctl).st_mtime
        except OSError:
            m = None
        if m != self._step_mtime:
            self._step_mtime = m
            path = ""
            if m is not None:
                try:
                    path = open(self._step_ctl).read().strip()
                except OSError:
                    pass
            if path or self._step_f is not None:     # every rewrite starts a new log, even with the same path
                if self._step_f is not None:
                    self._step_f.close()
                self._step_f, self._step_path = None, path or None
                self._step_reset()
                if path:
                    try:
                        self._step_f = open(path, "a", buffering=1)   # line-buffered: nothing lost if the server is killed
                    except OSError as e:
                        print(f"slack_scheduler: cannot open step log {path}: {e}", file=sys.stderr)
        return self._step_f

    def schedule(self, *args, **kwargs):
        now = time.time()
        if self._last_step is not None and self.running:
            dt = now - self._last_step
            if dt < 1.0:                                  # skip idle gaps
                self._pace = 0.95 * self._pace + 0.05 * dt
        self._last_step = now
        policy = self._read_policy()
        f = self._step_file() if self._step_ctl else None
        if f is not None:
            try:
                p0 = time.perf_counter()
                nw0, nr0 = len(self.waiting), len(self.running)
                before = {r.request_id: r.num_computed_tokens for r in self.running}
                p1 = time.perf_counter()
            except Exception as e:  # noqa: never let logging break serving
                f = self._step_disable(e)
        sorted_now = policy != "none" and len(self.waiting) > 1
        if sorted_now:
            items = sorted(list(self.waiting), key=make_key(policy, now, self._prefill_est, self._pace))
            self.waiting.clear()
            self.waiting.extend(items)
            self._steps_sorted += 1
        if f is None:
            return super().schedule(*args, **kwargs)
        p2 = time.perf_counter()
        out = super().schedule(*args, **kwargs)
        p3 = time.perf_counter()
        try:
            self._record_step(out, now, nw0, nr0, before, (p2 - p1) if sorted_now else 0.0, p3 - p2, (p1 - p0) - p3)
        except Exception as e:  # noqa: never let logging break serving
            self._step_disable(e)
        return out

    def _step_disable(self, e):
        print(f"slack_scheduler: step log disabled after error: {e!r}", file=sys.stderr)
        self._step_ctl = None
        if self._step_f is not None:
            try:
                self._step_f.write(json.dumps({"k": "error", "error": repr(e)[:300]}) + "\n")
                self._step_f.close()
            except Exception:  # noqa
                pass
        self._step_f = None
        self._pending.clear()
        return None

    def _record_step(self, out, now, nw0, nr0, before, t_sort, t_vllm, t_log_neg):
        """One step: t = time.time() at the start of schedule(); ts / tv = seconds in our sort / in vLLM's
        schedule(); nw0, nr0 = waiting / running before, nw, nr = after; tok = tokens scheduled;
        pf = [[chunk tokens, tokens already computed], ...] for prompt chunks; nd = decoding requests,
        dctx / dmax = their summed / largest context; kv = KV cache use (0-1). Filled in when the step's output
        comes back: tu = time.time() at update_from_output, tud = seconds in it; tl = our bookkeeping seconds."""
        reqs = getattr(self, "requests", {})
        pf, nd, dctx, dmax, done = [], 0, 0, 0, []
        for rid, n in (getattr(out, "num_scheduled_tokens", None) or {}).items():
            r = reqs.get(rid)
            if r is None:
                continue
            b = int(before.get(rid, 0))
            if rid not in self._first_sched and rid not in self._ft_done:
                self._first_sched[rid] = now
            P = int(r.num_prompt_tokens)
            if b < P:
                pf.append([int(n), b])
                if b + n >= P and rid not in self._ft_done:     # captured now: finished requests leave self.requests
                    done.append((rid, _xargs(r).get("rid"), getattr(r, "arrival_time", None), P))
            else:
                nd += 1
                dctx += b
                dmax = max(dmax, b)
        kv = None
        try:
            kv = round(float(self.kv_cache_manager.usage), 4)
        except Exception:  # noqa
            pass
        rec = {"k": "s", "i": self._step_i, "t": round(now, 6), "ts": round(t_sort, 7), "tv": round(t_vllm, 7),
               "nw0": nw0, "nr0": nr0, "nw": len(self.waiting), "nr": len(self.running),
               "tok": int(getattr(out, "total_num_scheduled_tokens", 0) or 0), "pf": pf, "nd": nd,
               "dctx": dctx, "dmax": dmax, "kv": kv}
        self._step_i += 1
        rec["tl"] = round(time.perf_counter() + t_log_neg, 7)     # snapshot before scheduling + this function
        if rec["tok"] == 0:
            self._write(rec, None, [])
            return
        self._pending[id(out)] = (out, rec, done)                  # holding `out` keeps its id unique while pending
        while len(self._pending) > MAX_PENDING:                   # update_from_output never matched: keep the shape anyway
            _, r0, _ = self._pending.popitem(last=False)[1]
            self._write(r0, None, [])

    def _write(self, rec, tu, done):
        f = self._step_f
        if f is None:
            return
        rec["tu"] = None if tu is None else round(tu, 6)
        f.write(json.dumps(rec, separators=(",", ":")) + "\n")
        for rid, tag, arr, P in done:
            if rid in self._ft_done:
                continue
            self._ft_done.add(rid)
            f.write(json.dumps({"k": "r", "id": rid, "rid": tag, "arr": arr, "s1": self._first_sched.pop(rid, None),
                                "ft": rec["tu"], "P": P}, separators=(",", ":")) + "\n")

    def update_from_output(self, scheduler_output, *args, **kwargs):
        if self._step_f is None or not self._pending:
            return super().update_from_output(scheduler_output, *args, **kwargs)
        tu = time.time()
        p0 = time.perf_counter()
        res = super().update_from_output(scheduler_output, *args, **kwargs)
        try:
            item = self._pending.get(id(scheduler_output))
            if item is not None and item[0] is scheduler_output:
                del self._pending[id(scheduler_output)]
                _, rec, done = item
                rec["tud"] = round(time.perf_counter() - p0, 7)
                self._write(rec, tu, done)
        except Exception as e:  # noqa
            self._step_disable(e)
        return res
