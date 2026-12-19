## old vLLM design

Runs per point: 3–3. Load = share of this design's capacity.

### Chat first word on time

| Policy | 60% | 70% | 80% | 90% | 95% | 100% | 120% | 150% |
|---|---|---|---|---|---|---|---|---|
| FCFS | 97% | 95% | 91% | 83% | 66% | 24% | 0% | 0% |
| Class priority | 98% | 98% | 97% | 95% | 92% | 87% | 80% | 63% |
| Shortest-first | 96% | 94% | 91% | 87% | 80% | 67% | 52% | 43% |
| EDF | 99% | 99% | 99% | 98% | 97% | 95% | 29% | 3% |
| EDF + triage | 99% | 99% | 99% | 98% | 97% | 96% | 95% | 94% |
| SlackSched (tiers) | 99% | 99% | 99% | 98% | 97% | 96% | 94% | 91% |
| SlackSched (least slack) | 99% | 99% | 99% | 98% | 97% | 96% | 87% | 68% |

### Chat on time, first word AND 50 ms per word

| Policy | 60% | 70% | 80% | 90% | 95% | 100% | 120% | 150% |
|---|---|---|---|---|---|---|---|---|
| FCFS | 94% | 89% | 75% | 44% | 26% | 6% | 0% | 0% |
| Class priority | 96% | 91% | 78% | 46% | 27% | 7% | 0% | 0% |
| Shortest-first | 93% | 88% | 74% | 44% | 26% | 7% | 0% | 0% |
| EDF | 97% | 92% | 79% | 46% | 27% | 7% | 0% | 0% |
| EDF + triage | 97% | 92% | 79% | 46% | 27% | 7% | 0% | 0% |
| SlackSched (tiers) | 96% | 92% | 78% | 46% | 27% | 7% | 0% | 0% |
| SlackSched (least slack) | 96% | 92% | 79% | 46% | 27% | 7% | 0% | 0% |

### Batch on time (120 s)

| Policy | 60% | 70% | 80% | 90% | 95% | 100% | 120% | 150% |
|---|---|---|---|---|---|---|---|---|
| FCFS | 100% | 100% | 100% | 100% | 100% | 100% | 53% | 10% |
| Class priority | 100% | 100% | 100% | 100% | 100% | 100% | 6% | 0% |
| Shortest-first | 100% | 100% | 100% | 100% | 100% | 99% | 87% | 73% |
| EDF | 100% | 100% | 100% | 100% | 100% | 100% | 6% | 0% |
| EDF + triage | 100% | 100% | 100% | 100% | 100% | 100% | 76% | 41% |
| SlackSched (tiers) | 100% | 100% | 100% | 100% | 100% | 100% | 62% | 28% |
| SlackSched (least slack) | 100% | 100% | 100% | 100% | 100% | 100% | 65% | 39% |

### Highest load with 9 in 10 chats on time

| Policy | first word only | first word + 50 ms/word |
|---|---|---|
| FCFS | 82% | 67% |
| Class priority | 97% | 71% |
| Shortest-first | 82% | 66% |
| EDF | 102% | 72% |
| EDF + triage | > 150% | 72% |
| SlackSched (tiers) | > 150% | 72% |
| SlackSched (least slack) | 113% | 71% |

### Overload: does it settle? (first vs last 1,000 requests)

| Policy | Load | Chat on time, first 1k | last 1k | Slowest 1% chat wait |
|---|---|---|---|---|
| FCFS | 120% | 15% | 0% | 193.9 s |
| FCFS | 150% | 5% | 0% | 398.5 s |
| Class priority | 120% | 81% | 84% | 1.5 s |
| Class priority | 150% | 64% | 71% | 2.8 s |
| Shortest-first | 120% | 56% | 53% | 987.9 s |
| Shortest-first | 150% | 43% | 46% | 1035.7 s |
| EDF | 120% | 91% | 0% | 120.9 s |
| EDF | 150% | 75% | 0% | 306.7 s |
| EDF + triage | 120% | 96% | 96% | 750.4 s |
| EDF + triage | 150% | 91% | 94% | 743.9 s |
| SlackSched (tiers) | 120% | 95% | 95% | 879.4 s |
| SlackSched (tiers) | 150% | 91% | 92% | 787.1 s |
| SlackSched (least slack) | 120% | 94% | 84% | 883.5 s |
| SlackSched (least slack) | 150% | 91% | 70% | 794.9 s |

### Spread between runs (chat first word, middle 60%)

| Policy | Load | Mean | Std. dev. across seeds |
|---|---|---|---|
| FCFS | 90% | 83% | ±4.3 pts |
| FCFS | 100% | 24% | ±22.9 pts |
| FCFS | 120% | 0% | ±0.0 pts |
| Class priority | 90% | 95% | ±0.2 pts |
| Class priority | 100% | 87% | ±3.4 pts |
| Class priority | 120% | 80% | ±2.3 pts |
| EDF + triage | 90% | 98% | ±0.5 pts |
| EDF + triage | 100% | 96% | ±0.6 pts |
| EDF + triage | 120% | 95% | ±0.9 pts |
| SlackSched (tiers) | 90% | 98% | ±0.3 pts |
| SlackSched (tiers) | 100% | 96% | ±0.9 pts |
| SlackSched (tiers) | 120% | 94% | ±1.0 pts |

## newer design (chunked prefill)

Runs per point: 3–3. Load = share of this design's capacity.

### Chat first word on time

| Policy | 60% | 70% | 80% | 90% | 95% | 100% | 120% | 150% |
|---|---|---|---|---|---|---|---|---|
| FCFS | 95% | 91% | 81% | 58% | 37% | 14% | 0% | 0% |
| Class priority | 99% | 97% | 94% | 89% | 85% | 79% | 71% | 56% |
| Shortest-first | 94% | 90% | 85% | 75% | 68% | 60% | 49% | 39% |
| EDF | 100% | 99% | 98% | 95% | 92% | 88% | 33% | 4% |
| EDF + triage | 100% | 99% | 98% | 96% | 94% | 92% | 89% | 87% |
| SlackSched (tiers) | 100% | 99% | 98% | 95% | 93% | 91% | 87% | 83% |
| SlackSched (least slack) | 100% | 99% | 98% | 95% | 93% | 90% | 78% | 53% |

### Chat on time, first word AND 50 ms per word

| Policy | 60% | 70% | 80% | 90% | 95% | 100% | 120% | 150% |
|---|---|---|---|---|---|---|---|---|
| FCFS | 95% | 91% | 81% | 56% | 36% | 12% | 1% | 0% |
| Class priority | 99% | 97% | 92% | 74% | 53% | 18% | 1% | 1% |
| Shortest-first | 94% | 90% | 83% | 64% | 44% | 17% | 10% | 23% |
| EDF | 100% | 99% | 95% | 77% | 55% | 19% | 1% | 1% |
| EDF + triage | 100% | 99% | 95% | 78% | 56% | 20% | 3% | 3% |
| SlackSched (tiers) | 100% | 99% | 95% | 78% | 57% | 20% | 1% | 1% |
| SlackSched (least slack) | 100% | 99% | 94% | 78% | 55% | 19% | 1% | 1% |

### Batch on time (120 s)

| Policy | 60% | 70% | 80% | 90% | 95% | 100% | 120% | 150% |
|---|---|---|---|---|---|---|---|---|
| FCFS | 100% | 100% | 100% | 100% | 100% | 100% | 70% | 17% |
| Class priority | 100% | 100% | 100% | 100% | 100% | 100% | 12% | 0% |
| Shortest-first | 100% | 100% | 100% | 100% | 100% | 99% | 86% | 72% |
| EDF | 100% | 100% | 100% | 100% | 100% | 100% | 12% | 0% |
| EDF + triage | 100% | 100% | 100% | 100% | 100% | 100% | 82% | 44% |
| SlackSched (tiers) | 100% | 100% | 100% | 100% | 100% | 100% | 74% | 34% |
| SlackSched (least slack) | 100% | 100% | 100% | 100% | 100% | 100% | 79% | 46% |

### Highest load with 9 in 10 chats on time

| Policy | first word only | first word + 50 ms/word |
|---|---|---|
| FCFS | 71% | 71% |
| Class priority | 88% | 81% |
| Shortest-first | 71% | 70% |
| EDF | 98% | 83% |
| EDF + triage | 114% | 83% |
| SlackSched (tiers) | 105% | 83% |
| SlackSched (least slack) | 101% | 83% |

### Overload: does it settle? (first vs last 1,000 requests)

| Policy | Load | Chat on time, first 1k | last 1k | Slowest 1% chat wait |
|---|---|---|---|---|
| FCFS | 120% | 7% | 0% | 171.6 s |
| FCFS | 150% | 2% | 0% | 355.8 s |
| Class priority | 120% | 71% | 74% | 1.8 s |
| Class priority | 150% | 54% | 62% | 3.2 s |
| Shortest-first | 120% | 49% | 50% | 902.3 s |
| Shortest-first | 150% | 40% | 41% | 949.9 s |
| EDF | 120% | 84% | 0% | 99.1 s |
| EDF | 150% | 70% | 0% | 263.8 s |
| EDF + triage | 120% | 89% | 90% | 794.8 s |
| EDF + triage | 150% | 87% | 89% | 691.1 s |
| SlackSched (tiers) | 120% | 88% | 89% | 817.6 s |
| SlackSched (tiers) | 150% | 87% | 86% | 725.8 s |
| SlackSched (least slack) | 120% | 87% | 73% | 839.6 s |
| SlackSched (least slack) | 150% | 85% | 50% | 729.3 s |

### Spread between runs (chat first word, middle 60%)

| Policy | Load | Mean | Std. dev. across seeds |
|---|---|---|---|
| FCFS | 90% | 58% | ±7.0 pts |
| FCFS | 100% | 14% | ±14.2 pts |
| FCFS | 120% | 0% | ±0.0 pts |
| Class priority | 90% | 89% | ±1.4 pts |
| Class priority | 100% | 79% | ±3.7 pts |
| Class priority | 120% | 71% | ±1.7 pts |
| EDF + triage | 90% | 96% | ±0.8 pts |
| EDF + triage | 100% | 92% | ±1.7 pts |
| EDF + triage | 120% | 89% | ±0.1 pts |
| SlackSched (tiers) | 90% | 95% | ±1.0 pts |
| SlackSched (tiers) | 100% | 91% | ±1.1 pts |
| SlackSched (tiers) | 120% | 87% | ±1.6 pts |

## Fixed 15 ms pace vs live pace

| Design | Policy | Load | Chat (fixed) | Chat (live) | Batch (fixed) | Batch (live) |
|---|---|---|---|---|---|---|
| newer design (chunked prefill) | EDF + triage | 90% | 96% | 96% | 100% | 100% |
| newer design (chunked prefill) | EDF + triage | 120% | 90% | 89% | 53% | 82% |
| newer design (chunked prefill) | EDF + triage | 150% | 87% | 87% | 12% | 44% |
| newer design (chunked prefill) | SlackSched (least slack) | 90% | 96% | 95% | 100% | 100% |
| newer design (chunked prefill) | SlackSched (least slack) | 120% | 79% | 78% | 29% | 79% |
| newer design (chunked prefill) | SlackSched (least slack) | 150% | 54% | 53% | 0% | 46% |
| newer design (chunked prefill) | SlackSched (tiers) | 90% | 95% | 95% | 100% | 100% |
| newer design (chunked prefill) | SlackSched (tiers) | 120% | 88% | 87% | 27% | 74% |
| newer design (chunked prefill) | SlackSched (tiers) | 150% | 83% | 83% | 1% | 34% |
| old vLLM design | EDF + triage | 90% | 98% | 98% | 100% | 100% |
| old vLLM design | EDF + triage | 120% | 96% | 95% | 24% | 76% |
| old vLLM design | EDF + triage | 150% | 93% | 94% | 3% | 41% |
| old vLLM design | SlackSched (least slack) | 90% | 98% | 98% | 100% | 100% |
| old vLLM design | SlackSched (least slack) | 120% | 85% | 87% | 13% | 65% |
| old vLLM design | SlackSched (least slack) | 150% | 65% | 68% | 0% | 39% |
| old vLLM design | SlackSched (tiers) | 90% | 98% | 98% | 100% | 100% |
| old vLLM design | SlackSched (tiers) | 120% | 94% | 94% | 12% | 62% |
| old vLLM design | SlackSched (tiers) | 150% | 91% | 91% | 0% | 28% |

## Targets and deadlines (newer design)

Each cell: chat on time / batch on time.

| Chat target | Batch deadline | Load | FCFS | Class priority | EDF | EDF + triage | SlackSched (tiers) | Best for chat |
|---|---|---|---|---|---|---|---|---|
| 0.25 s | 120 s | 85% | 63% / 100% | 84% / 100% | 90% / 100% | 91% / 100% | 90% / 100% | EDF + triage |
| 0.25 s | 120 s | 100% | 12% / 100% | 66% / 100% | 77% / 100% | 82% / 100% | 81% / 100% | EDF + triage |
| 0.25 s | 120 s | 120% | 0% / 70% | 59% / 12% | 28% / 12% | 79% / 85% | 77% / 79% | EDF + triage |
| 0.25 s | 120 s | 150% | 0% / 17% | 45% / 0% | 4% / 0% | 75% / 47% | 73% / 36% | EDF + triage |
| 0.5 s | 60 s | 85% | 71% / 100% | 92% / 100% | 97% / 100% | 97% / 100% | 97% / 100% | EDF + triage |
| 0.5 s | 60 s | 100% | 14% / 100% | 79% / 94% | 88% / 94% | 91% / 100% | 91% / 100% | EDF + triage |
| 0.5 s | 60 s | 120% | 0% / 16% | 71% / 0% | 2% / 0% | 90% / 78% | 87% / 70% | EDF + triage |
| 0.5 s | 60 s | 150% | 0% / 0% | 56% / 0% | 0% / 0% | 87% / 45% | 83% / 35% | EDF + triage |
| 0.5 s | 120 s | 100% | 14% / 100% | 79% / 100% | 88% / 100% | 92% / 100% | 91% / 100% | EDF + triage |
| 0.5 s | 120 s | 120% | 0% / 70% | 71% / 12% | 33% / 12% | 89% / 82% | 87% / 74% | EDF + triage |
| 0.5 s | 120 s | 150% | 0% / 17% | 56% / 0% | 4% / 0% | 87% / 44% | 83% / 34% | EDF + triage |
| 0.5 s | 300 s | 85% | 71% / 100% | 92% / 100% | 97% / 100% | 97% / 100% | 97% / 100% | EDF + triage |
| 0.5 s | 300 s | 100% | 14% / 100% | 79% / 100% | 88% / 100% | 92% / 100% | 91% / 100% | EDF + triage |
| 0.5 s | 300 s | 120% | 0% / 100% | 71% / 92% | 85% / 92% | 89% / 100% | 87% / 100% | EDF + triage |
| 0.5 s | 300 s | 150% | 0% / 97% | 56% / 2% | 49% / 2% | 86% / 70% | 83% / 65% | EDF + triage |
| 0.5 s | 600 s | 85% | 71% / 100% | 92% / 100% | 97% / 100% | 97% / 100% | 97% / 100% | EDF + triage |
| 0.5 s | 600 s | 100% | 14% / 100% | 79% / 100% | 88% / 100% | 92% / 100% | 91% / 100% | EDF + triage |
| 0.5 s | 600 s | 120% | 0% / 100% | 71% / 100% | 85% / 100% | 89% / 100% | 89% / 100% | EDF + triage |
| 0.5 s | 600 s | 150% | 0% / 100% | 56% / 100% | 71% / 100% | 86% / 100% | 85% / 100% | EDF + triage |
| 1 s | 120 s | 85% | 86% / 100% | 99% / 100% | 100% / 100% | 100% / 100% | 100% / 100% | EDF + triage |
| 1 s | 120 s | 100% | 19% / 100% | 97% / 100% | 99% / 100% | 99% / 100% | 99% / 100% | EDF + triage |
| 1 s | 120 s | 120% | 0% / 70% | 92% / 12% | 37% / 12% | 99% / 76% | 98% / 68% | EDF + triage |
| 1 s | 120 s | 150% | 0% / 17% | 80% / 0% | 5% / 0% | 98% / 37% | 95% / 29% | EDF + triage |
| 2 s | 120 s | 85% | 94% / 100% | 100% / 100% | 100% / 100% | 100% / 100% | 100% / 100% | Class priority |
| 2 s | 120 s | 100% | 26% / 100% | 100% / 100% | 100% / 100% | 100% / 100% | 100% / 100% | EDF + triage |
| 2 s | 120 s | 120% | 0% / 70% | 100% / 12% | 38% / 12% | 100% / 76% | 100% / 66% | EDF + triage |
| 2 s | 120 s | 150% | 0% / 17% | 94% / 0% | 6% / 0% | 99% / 35% | 98% / 27% | EDF + triage |
