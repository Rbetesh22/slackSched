# SlackSched r9 GPU run: checklist

One A100 80GB, one command, about 1.6 hours, about $3 at $1.90/h (budget $5 to be safe).
No Hugging Face token needed: like the earlier runs, the kit uses the public copy `NousResearch/Meta-Llama-3-8B`.

## 1. Start the pod (RunPod console)

- **GPU**: 1 x **A100 80GB PCIe**, On-Demand (all earlier runs used PCIe; the 5.05 req/s capacity that sets
  "120% load" was measured on one. If only SXM is available, still run it: the kit repeats one earlier run
  on the new machine, so the difference can be measured, but say which one you got).
- **Template**: "RunPod PyTorch" (any recent `runpod/pytorch` image with Python 3.10-3.12).
- **Container disk**: 60 GB (vLLM + PyTorch about 12 GB, model weights 15 GB go here).
- **Volume disk**: 20 GB, mounted at `/workspace` (kit and results live here, and survive a pod stop).
- **Ports**: keep the template's SSH (TCP 22) and Jupyter (8888). No other ports, no secrets, no env vars.

## 2. Copy the kit in

From your laptop (the pod's "Connect" button shows the IP and port for "SSH over exposed TCP"):

```bash
scp -P <PORT> r9_gpukit.tgz root@<IP>:/workspace/
ssh -p <PORT> root@<IP>
```

(No SSH? Open Jupyter from "Connect", upload `r9_gpukit.tgz` into `/workspace`, then File, New, Terminal.)

## 3. Run it (one command)

```bash
cd /workspace && tar xzf r9_gpukit.tgz && cd gpukit && nohup bash run_r9.sh > r9.log 2>&1 &
tail -f /workspace/gpukit/r9.log        # Ctrl-C stops watching, not the run
```

What you should see: "installing vllm==0.34.0" (5-10 min), "server mode P up", a calibration, then one
`start ... / done ...` pair per run, each with a one-line score. `cat r9_results/STATUS` says what it is doing.

If the SSH session drops, nothing is lost (nohup). If the pod restarts or the run stops for any reason, run
the same command again: finished runs are skipped and a half-finished one is redone.

## 4. Expected timeline

| Step | What | Minutes | Cumulative | Cost so far |
|---|---|---|---|---|
| setup | pip install vLLM 0.34.0, download weights, start server, calibration | 10-14 | 14 | $0.45 |
| 1 | step-time diagnosis: EDF-Reject and Class-Priority, 120%, 1,500 req | 10 | 24 | $0.75 |
| 2 | matched-load control: EDF-Reject at 109-113% x 3 seeds, plus EDF-Reject+Cap 120% | 20 | 44 | $1.40 |
| restart | server switches to our scheduler class | 3 | 47 | $1.50 |
| 3 | EDF-Late, 120%, 3 seeds | 16 | 63 | $2.00 |
| 4 | long runs: plain EDF and EDF-Triage, 4,000 req at 120% (about 13 min each) | 27 | 90 | $2.85 |
| 5 | EDF-Triage with the step log, 120% | 6 | 96 | $3.05 |

The order is by importance: if you must stop early, the runs finished so far are already in
`r9_results.tgz` (rebuilt after every step). If time is short, `ONLY="1 2" bash run_r9.sh` does steps 1-2 only.

## 5. When it ends

The log ends with `all done (0 failed runs)` and `Send back: /workspace/gpukit/r9_results.tgz`.

1. Copy the results to your laptop: `scp -P <PORT> root@<IP>:/workspace/gpukit/r9_results.tgz .`
   (or download it from Jupyter's file browser). It is a few MB.
2. Also send `r9.log` if anything said FAILED.
3. **Stop and then terminate the pod** in the RunPod console (a stopped pod still bills for its volume).

## 6. If something goes wrong

- `pip install vllm failed`: send `r9_results/logs/pip.log`. Most likely the image's Python is too new or
  too old; pick a PyTorch template with Python 3.10-3.12.
- `server exited during start-up`: send `r9_results/logs/vllm_P.log` (or `vllm_F.log`). If the error mentions
  `slack_scheduler`, the custom scheduler class does not fit this vLLM build: `ONLY="2" SERVE_P="bash serve.sh"
  bash run_r9.sh` still runs step 2 on stock vLLM (no step log).
- A run says `FAILED`: the script goes on with the next run; rerunning the command retries the failed one.
- Giving Claude SSH access instead: the same three commands in sections 3 and 5 are all that is needed.

## What the kit does not change

Old behaviour is unchanged when the new options are off: the scheduler class only logs while
`SLACK_STEP_LOG` names a control file that holds a path, `loadgen.py --tag_rid` is only passed for the
step-log runs, and EDF-Late is a new policy name. Load is relative to the first A100's capacity (5.05 req/s,
shipped in `realgpu/results/capacity.json`), and deadlines use its calibration (`realgpu/results/calib.json`),
so "120%" means the same as in the paper. A fresh calibration of this machine is saved separately
(`r9_results/calib_r9.json`) for comparison only.
