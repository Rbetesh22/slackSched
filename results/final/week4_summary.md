# Item 7: real arrival times

One GPU, newer design (Sarathi, chunk 512), live word pace, 8,000 requests per run, 3 seeds, middle 60% scored.
Load = share of capacity (7.11 req/s). Results: `w4_arrivals.jsonl`.

Three arrival patterns. In all three the requests (sizes, chat/batch label) are exactly the same for a given seed;
only the timing changes.

- **poisson**: random arrivals, as in weeks 1–3.
- **trace_conv**: the real gaps between arrivals from the Splitwise conversation trace (the trace our request sizes
  come from), starting at a seed-chosen point and stretched so the average rate matches the load. Its gaps vary about as
  much as random ones (gap CV 1.08 vs 1.00), but the rate drifts from minute to minute (10-second rate up to ~1.5× the average).
- **trace_code**: the real gaps from the Splitwise code trace. Very bursty (gap CV 13): long quiet spells, then bursts
  up to ~7× the average rate for 10 seconds. This is a stress test: those bursts came from short code-completion requests,
  and here they carry chat-sized requests.

## Chats on time (first word)

| policy | arrivals | 70% | 85% | 100% | 120% |
|---|---|---|---|---|---|
| FCFS | random | 0.91 | 0.71 | 0.14 | 0.00 |
| FCFS | real conv | 0.85 | 0.46 | 0.09 | 0.01 |
| FCFS | real code | 0.06 | 0.03 | 0.02 | 0.01 |
| class priority | random | 0.97 | 0.92 | 0.79 | 0.71 |
| class priority | real conv | 0.96 | 0.87 | 0.78 | 0.69 |
| class priority | real code | 0.24 | 0.15 | 0.11 | 0.07 |
| class + turn away | random | 0.98 | 0.94 | 0.87 | 0.81 |
| class + turn away | real conv | 0.97 | 0.91 | 0.84 | 0.80 |
| class + turn away | real code | 0.49 | 0.42 | 0.35 | 0.30 |
| EDF + triage | random | 0.99 | 0.97 | 0.91 | 0.90 |
| EDF + triage | real conv | 0.99 | 0.95 | 0.91 | 0.89 |
| EDF + triage | real code | 0.64 | 0.57 | 0.51 | 0.44 |
| EDF + turn away | random | 0.99 | 0.97 | 0.92 | 0.89 |
| EDF + turn away | real conv | 0.99 | 0.95 | 0.91 | 0.89 |
| EDF + turn away | real code | 0.67 | 0.59 | 0.53 | 0.47 |

## Highest tested load with 9 in 10 chats on time

| policy | random | real conv | real code |
|---|---|---|---|
| FCFS | 70% | below 70% | never |
| class priority | 85% | 70% | never |
| class + turn away | 85% | 85% | never |
| EDF + triage | 100% | 100% | never |
| EDF + turn away | 100% | 100% | never |

## What this says

1. **With the real conversation timing, our results hold.** EDF (triage or turn away) loses at most 2 points of chat on
   time and still keeps 9 in 10 chats on time up to full load. The policy ranking is unchanged.
2. **Simple policies are hurt more by the real timing's slow drift.** FCFS at 85% load drops from 71% to 46% of chats on time;
   class priority's safe load drops from 85% to 70%. EDF absorbs the busy minutes better.
3. **Under very bursty timing (code trace) nobody keeps chats on time**, even at 70% average load: a 10-second burst at
   7× capacity can't be served in time by any order. But ordering matters even more: at 70% load EDF + turn away gets
   67% of chats on time, class priority 24%, FCFS 6%.
4. **Turn-away keeps served chats fast under bursts** (slowest 1% wait ~1.9 s vs 7–10 minutes for EDF + triage), but it
   turns away 20–34% of chats with EDF and 45–64% with class priority. Batch on time stays high (93–100% up to 120% load
   for the EDF policies), because the bursts end and the quiet spells let batch catch up.
5. Below capacity the real conv timing makes the slowest chats under EDF + triage much worse (slowest 1% wait 135 s at
   85% load vs 1.3 s with random arrivals): busy minutes push some chats past their deadline, and triage then moves them
   to the back. Turn-away avoids this (1.1 s).

## Limits

- Only the timing is real; sizes are still drawn at random from the conversation trace, and chat/batch labels are random.
- The code-trace timing is borrowed from a different kind of traffic (code completion), so treat it as a stress test.
- 3 seeds per point. With random and real-conv timing, FCFS and class priority swing up to ±15 points between seeds
  near capacity; the EDF policies are steadier.
