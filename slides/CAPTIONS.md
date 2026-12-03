# Slide charts (Dec 2)

All simulator charts: Vidur, simulated A100 + Llama-3-8B, real word pace, random arrivals, 8,000 requests per run
(16,000 for two GPUs), 3 runs per point, middle 60% of requests scored. Lines/bars = average of the runs; faint dots = single runs.
Load = share of what the GPU can finish per second. Same colour for a policy in every chart; purple = our design (EDF + turn away).

1. **fig1_newer_design.png** - Only the newer vLLM design lets the order of the line matter. "Fully on time" = first word by
   its deadline AND words at 50 ms or faster. Old design: every policy the same. Newer: EDF + triage and class priority keep 9 in 10
   chats fully on time to ~80% load (EDF slightly ahead), FCFS only to ~70%.
2. **fig2_turn_away.png** - Turning away hopeless requests keeps the same share of chats on time as triage (move to back),
   but ends the 5-13 minute waits for the slowest chats (1-2 s instead).
3. **fig3_targets.png** - At 120% load: deadline order wins for every chat target (left) and batch deadline (right).
4. **fig4_memory.png** - Less GPU memory hurts class priority much more than EDF (left, 100% load); the "least work done"
   kick-out rule throws away about a third less work (right, 2,048 blocks).
5. **fig5_two_gpus.png** - Two GPUs at full load, by chat share of traffic: sharing both GPUs with deadline order beats one
   chat GPU + one batch GPU, which only helps chats at 20% chat share, and then batch suffers.
6. **fig6_real_arrivals.png** - 100% load: real conversation timing changes little; very bursty (code) timing hurts every
   policy, deadline order least.
7. **fig7_real_gpu.png** - Real A100 (vLLM 0.34, 1,500 requests per run) vs simulator: same order of policies (left).
   Right: at 120% load, capping running batch jobs at 32 raises chats on time on the real GPU (62% -> 73%); in the simulator
   it barely moves the first word (its gain there is word speed, not shown).
8. **fig8_slacksched_real.png** - Our core idea on real hardware: SlackSched (tiers and least slack), sorted inside vLLM by
   our scheduler class, beats FCFS, vLLM's priority mode and EDF (56% vs 47% of chats on time at 120% load), but EDF + turn
   away (62%) and the batch cap (73%) beat it. Real A100, vLLM 0.34, Llama-3-8B, 1,500 requests per run, 3 runs per bar
   (dots), all re-scored from the raw files in `realgpu/results/raw/`.
