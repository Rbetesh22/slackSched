# Dry run, 2026-12-01 (setup check only, not results)

RTX A5000 (Runpod, secure, $0.27/hr), vLLM 0.34.0, Qwen/Qwen2.5-0.5B, 300 requests per run, seed 1.
Machine ran ~11 minutes end to end (install, start-up, calibration, capacity, 4 runs), no errors in the vLLM log.

| policy | load | chat on time | batch on time | chats turned away | slowest 1% served chat (s) |
|---|---|---|---|---|---|
| fcfs | 85% | 1.00 | 1.00 | 0.00 | 0.21 |
| fcfs | 120% | 0.50 | 1.00 | 0.00 | 1.18 |
| edf_reject | 85% | 1.00 | 1.00 | 0.00 | 0.18 |
| edf_reject | 120% | 0.98 | 1.00 | 0.02 | 0.45 |

Capacity 16.2 requests/s (two seeds: 16.8, 15.6). Prompt-reading time on an idle GPU: 0.03 s (32 tokens) to 0.11 s (4,000 tokens).
