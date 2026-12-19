import sys, json, numpy as np, pandas as pd
A = sys.argv[1] if len(sys.argv) > 1 else "/tmp/ss/r9_analysis"; P = sys.argv[2] if len(sys.argv) > 2 else f"{A}/vidur_pred.csv"
v = pd.read_csv(f"{A}/steps_for_vidur.csv"); p = pd.read_csv(P)
m = v.merge(p, on=["run", "i"])
m["full"] = (m.tok >= 512)
for r, g in m.groupby("run"):
    f = g[(g.pf_tok > 384) & (g.pf_tok < 512) & (g.nd > 64) & (g.nd <= 96)]
    d = g[(g.pf_tok == 0) & (g.nd <= 16)]
    d2 = g[(g.pf_tok == 0)]
    print(f"{r:36s} total {g.step_ms.sum()/g.vidur_ms.sum():.3f}  mixed(385-511pf,65-96dec) n={len(f)} real {f.step_ms.median():.1f} vidur {f.vidur_ms.median():.1f} ratio {(f.step_ms/f.vidur_ms).median():.2f}  share_of_time {f.step_ms.sum()/g.step_ms.sum():.2f}  dec<=16 ratio {(d.step_ms/d.vidur_ms).median():.3f} alldec {(d2.step_ms/d2.vidur_ms).median():.3f}  full512 share steps {g.full.mean():.2f}")
print("capacity ratio sim/real", 7.11/5.05)
j = pd.read_csv(f"{A}/ttft_engine_vs_client.csv")
c = j[j.cls == "chat"]
for r, g in c.groupby("run"):
    print(f"{r:36s} engine {g.server_ttft_on.mean():.3f} client {g.client_ttft_on.mean():.3f} diff {100*(g.server_ttft_on.mean()-g.client_ttft_on.mean()):.1f}  stream med {g.stream_ms.median():.1f} p99 {g.stream_ms.quantile(.99):.1f}")
o = pd.read_csv(f"{A}/sched_overhead_by_queue.csv")
print(o[["run","nw_bin","steps","sort_ms_med","step_ms_med","sort_share_of_step","vllm_sched_ms_med"]].to_string())
