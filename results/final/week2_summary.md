## Item 2: turning requests away when overloaded

Runs per point: 3–3. Turned-away requests count as missed.

### newer design (chunked prefill)

| Policy | Load | Chat on time | Chat turned away | Batch on time | Batch turned away | Slowest 1% of served chats | Chat on time, first / last 1k |
|---|---|---|---|---|---|---|---|
| FCFS | 90% | 58% | 0% | 100% | 0% | 5.4 s | 66% / 67% |
| FCFS | 100% | 14% | 0% | 100% | 0% | 15.1 s | 36% / 2% |
| FCFS | 120% | 0% | 0% | 70% | 0% | 2.9 min | 7% / 0% |
| FCFS | 150% | 0% | 0% | 17% | 0% | 5.9 min | 2% / 0% |
| Class priority | 90% | 89% | 0% | 100% | 0% | 1.1 s | 91% / 92% |
| Class priority | 100% | 79% | 0% | 100% | 0% | 1.4 s | 85% / 80% |
| Class priority | 120% | 71% | 0% | 12% | 0% | 1.8 s | 71% / 74% |
| Class priority | 150% | 56% | 0% | 0% | 0% | 3.2 s | 54% / 62% |
| Class priority + turn away | 90% | 92% | 5% | 100% | 0% | 0.9 s | 94% / 94% |
| Class priority + turn away | 100% | 86% | 8% | 100% | 0% | 1.0 s | 89% / 88% |
| Class priority + turn away | 120% | 80% | 13% | 88% | 11% | 1.1 s | 81% / 81% |
| Class priority + turn away | 150% | 76% | 17% | 52% | 47% | 1.2 s | 74% / 75% |
| EDF + triage (move to back) | 90% | 96% | 0% | 100% | 0% | 2.9 s | 97% / 97% |
| EDF + triage (move to back) | 100% | 92% | 0% | 100% | 0% | 5.2 min | 94% / 92% |
| EDF + triage (move to back) | 120% | 89% | 0% | 82% | 0% | 13.2 min | 89% / 90% |
| EDF + triage (move to back) | 150% | 87% | 0% | 44% | 0% | 11.5 min | 87% / 89% |
| EDF + turn away | 90% | 96% | 1% | 100% | 0% | 1.1 s | 97% / 97% |
| EDF + turn away | 100% | 92% | 3% | 100% | 0% | 1.3 s | 95% / 92% |
| EDF + turn away | 120% | 89% | 4% | 82% | 17% | 1.5 s | 89% / 90% |
| EDF + turn away | 150% | 87% | 5% | 44% | 56% | 1.7 s | 87% / 89% |

### old vLLM design

| Policy | Load | Chat on time | Chat turned away | Batch on time | Batch turned away | Slowest 1% of served chats | Chat on time, first / last 1k |
|---|---|---|---|---|---|---|---|
| FCFS | 90% | 83% | 0% | 100% | 0% | 3.5 s | 87% / 90% |
| FCFS | 100% | 24% | 0% | 100% | 0% | 16.1 s | 65% / 1% |
| FCFS | 120% | 0% | 0% | 53% | 0% | 3.2 min | 15% / 0% |
| FCFS | 150% | 0% | 0% | 10% | 0% | 6.6 min | 5% / 0% |
| Class priority | 90% | 95% | 0% | 100% | 0% | 0.8 s | 97% / 96% |
| Class priority | 100% | 87% | 0% | 100% | 0% | 1.1 s | 93% / 88% |
| Class priority | 120% | 80% | 0% | 6% | 0% | 1.5 s | 81% / 84% |
| Class priority | 150% | 63% | 0% | 0% | 0% | 2.8 s | 64% / 71% |
| Class priority + turn away | 90% | 96% | 2% | 100% | 0% | 0.7 s | 97% / 96% |
| Class priority + turn away | 100% | 92% | 5% | 100% | 0% | 0.8 s | 95% / 94% |
| Class priority + turn away | 120% | 88% | 10% | 82% | 15% | 0.9 s | 88% / 89% |
| Class priority + turn away | 150% | 84% | 13% | 50% | 49% | 0.9 s | 82% / 84% |
| EDF + triage (move to back) | 90% | 98% | 0% | 100% | 0% | 0.8 s | 98% / 98% |
| EDF + triage (move to back) | 100% | 96% | 0% | 100% | 0% | 4.0 min | 97% / 98% |
| EDF + triage (move to back) | 120% | 95% | 0% | 76% | 0% | 12.5 min | 96% / 96% |
| EDF + triage (move to back) | 150% | 94% | 0% | 41% | 0% | 12.4 min | 91% / 94% |
| EDF + turn away | 90% | 98% | 0% | 100% | 0% | 0.8 s | 98% / 98% |
| EDF + turn away | 100% | 97% | 2% | 100% | 0% | 1.1 s | 98% / 97% |
| EDF + turn away | 120% | 95% | 3% | 77% | 21% | 1.3 s | 96% / 96% |
| EDF + turn away | 150% | 94% | 4% | 42% | 56% | 1.5 s | 92% / 93% |

## Item 4 (RQ3): memory runs out, who gets kicked out

Runs per point: 3–3. Memory = KV-cache blocks of 16 tokens (2,048 blocks = 32,768 tokens; 4,096 = 65,536). Load = share of full-memory capacity. Thrown-away work = tokens already processed by kicked-out requests, which must be redone.

### newer design (chunked prefill), 2,048 blocks

| Policy | Load | Who gets kicked out | Chat on time | Batch on time | Kick-outs per run | of them chats | Thrown-away work (tokens) | Finished req/s | Chat on time, full memory |
|---|---|---|---|---|---|---|---|---|---|
| Class priority | 70% | latest arrival (vLLM default) | 77% | 100% | 183 | 47% | 217k | 4.98 | 97% |
| Class priority | 70% | batch first | 78% | 100% | 197 | 8% | 259k | 4.98 |  |
| Class priority | 70% | batch first, least work done | 79% | 100% | 206 | 5% | 115k | 4.99 |  |
| Class priority | 85% | latest arrival (vLLM default) | 64% | 4% | 243 | 42% | 293k | 5.10 |  |
| Class priority | 85% | batch first | 64% | 4% | 237 | 7% | 313k | 5.09 |  |
| Class priority | 85% | batch first, least work done | 66% | 5% | 291 | 8% | 154k | 5.13 |  |
| Class priority | 100% | latest arrival (vLLM default) | 55% | 0% | 239 | 46% | 289k | 5.10 | 79% |
| Class priority | 100% | batch first | 54% | 0% | 242 | 13% | 324k | 5.09 |  |
| Class priority | 100% | batch first, least work done | 56% | 0% | 289 | 11% | 162k | 5.13 |  |
| Class priority | 120% | latest arrival (vLLM default) | 36% | 0% | 237 | 45% | 300k | 5.10 | 71% |
| Class priority | 120% | batch first | 36% | 0% | 230 | 23% | 312k | 5.10 |  |
| Class priority | 120% | batch first, least work done | 38% | 0% | 293 | 25% | 155k | 5.14 |  |
| EDF + triage (move to back) | 70% | latest arrival (vLLM default) | 92% | 100% | 201 | 49% | 243k | 4.98 | 99% |
| EDF + triage (move to back) | 70% | batch first | 93% | 100% | 197 | 6% | 229k | 4.98 |  |
| EDF + triage (move to back) | 70% | batch first, least work done | 93% | 100% | 227 | 4% | 115k | 4.99 |  |
| EDF + triage (move to back) | 85% | latest arrival (vLLM default) | 91% | 90% | 232 | 46% | 269k | 5.10 |  |
| EDF + triage (move to back) | 85% | batch first | 89% | 90% | 240 | 7% | 304k | 5.10 |  |
| EDF + triage (move to back) | 85% | batch first, least work done | 90% | 91% | 275 | 8% | 179k | 5.13 |  |
| EDF + triage (move to back) | 100% | latest arrival (vLLM default) | 91% | 68% | 270 | 36% | 330k | 5.09 | 92% |
| EDF + triage (move to back) | 100% | batch first | 91% | 68% | 280 | 7% | 347k | 5.09 |  |
| EDF + triage (move to back) | 100% | batch first, least work done | 92% | 68% | 307 | 5% | 214k | 5.12 |  |
| EDF + triage (move to back) | 120% | latest arrival (vLLM default) | 89% | 45% | 276 | 30% | 332k | 5.09 | 89% |
| EDF + triage (move to back) | 120% | batch first | 90% | 44% | 265 | 8% | 325k | 5.10 |  |
| EDF + triage (move to back) | 120% | batch first, least work done | 90% | 45% | 351 | 8% | 216k | 5.12 |  |

### newer design (chunked prefill), 4,096 blocks

| Policy | Load | Who gets kicked out | Chat on time | Batch on time | Kick-outs per run | of them chats | Thrown-away work (tokens) | Finished req/s | Chat on time, full memory |
|---|---|---|---|---|---|---|---|---|---|
| Class priority | 70% | latest arrival (vLLM default) | 97% | 100% | 1 | 100% | 2k | 4.99 | 97% |
| Class priority | 70% | batch first | 97% | 100% | 1 | 0% | 2k | 4.99 |  |
| Class priority | 70% | batch first, least work done | 97% | 100% | 0 | 0% | 0k | 4.99 |  |
| Class priority | 85% | latest arrival (vLLM default) | 86% | 100% | 14 | 59% | 20k | 6.05 |  |
| Class priority | 85% | batch first | 86% | 100% | 14 | 2% | 19k | 6.05 |  |
| Class priority | 85% | batch first, least work done | 87% | 100% | 18 | 11% | 7k | 6.05 |  |
| Class priority | 100% | latest arrival (vLLM default) | 73% | 33% | 30 | 53% | 43k | 6.41 | 79% |
| Class priority | 100% | batch first | 72% | 33% | 27 | 5% | 42k | 6.41 |  |
| Class priority | 100% | batch first, least work done | 74% | 34% | 33 | 1% | 14k | 6.42 |  |
| Class priority | 120% | latest arrival (vLLM default) | 63% | 0% | 33 | 47% | 56k | 6.41 | 71% |
| Class priority | 120% | batch first | 64% | 0% | 32 | 8% | 49k | 6.41 |  |
| Class priority | 120% | batch first, least work done | 63% | 0% | 49 | 12% | 23k | 6.42 |  |
| EDF + triage (move to back) | 70% | latest arrival (vLLM default) | 99% | 100% | 0 |  | 0k | 4.99 | 99% |
| EDF + triage (move to back) | 70% | batch first | 99% | 100% | 0 |  | 0k | 4.99 |  |
| EDF + triage (move to back) | 70% | batch first, least work done | 99% | 100% | 0 |  | 0k | 4.99 |  |
| EDF + triage (move to back) | 85% | latest arrival (vLLM default) | 96% | 100% | 14 | 54% | 25k | 6.05 |  |
| EDF + triage (move to back) | 85% | batch first | 96% | 100% | 13 | 8% | 21k | 6.05 |  |
| EDF + triage (move to back) | 85% | batch first, least work done | 96% | 100% | 19 | 3% | 9k | 6.05 |  |
| EDF + triage (move to back) | 100% | latest arrival (vLLM default) | 92% | 95% | 35 | 32% | 47k | 6.39 | 92% |
| EDF + triage (move to back) | 100% | batch first | 92% | 96% | 41 | 3% | 54k | 6.39 |  |
| EDF + triage (move to back) | 100% | batch first, least work done | 93% | 96% | 48 | 6% | 28k | 6.40 |  |
| EDF + triage (move to back) | 120% | latest arrival (vLLM default) | 92% | 67% | 87 | 22% | 105k | 6.37 | 89% |
| EDF + triage (move to back) | 120% | batch first | 91% | 68% | 80 | 0% | 97k | 6.37 |  |
| EDF + triage (move to back) | 120% | batch first, least work done | 91% | 68% | 106 | 1% | 85k | 6.38 |  |

### old vLLM design, 2,048 blocks

| Policy | Load | Who gets kicked out | Chat on time | Batch on time | Kick-outs per run | of them chats | Thrown-away work (tokens) | Finished req/s | Chat on time, full memory |
|---|---|---|---|---|---|---|---|---|---|
| Class priority | 70% | latest arrival (vLLM default) | 71% | 100% | 321 | 98% | 302k | 4.42 | 98% |
| Class priority | 70% | batch first | 70% | 100% | 312 | 47% | 345k | 4.41 |  |
| Class priority | 70% | batch first, least work done | 72% | 100% | 388 | 45% | 182k | 4.44 |  |
| Class priority | 85% | latest arrival (vLLM default) | 59% | 0% | 355 | 82% | 375k | 4.45 |  |
| Class priority | 85% | batch first | 59% | 0% | 357 | 52% | 401k | 4.44 |  |
| Class priority | 85% | batch first, least work done | 60% | 0% | 427 | 50% | 188k | 4.49 |  |
| Class priority | 100% | latest arrival (vLLM default) | 49% | 0% | 370 | 70% | 397k | 4.44 | 87% |
| Class priority | 100% | batch first | 49% | 0% | 360 | 52% | 378k | 4.45 |  |
| Class priority | 100% | batch first, least work done | 50% | 0% | 430 | 51% | 184k | 4.49 |  |
| Class priority | 120% | latest arrival (vLLM default) | 30% | 0% | 352 | 59% | 384k | 4.45 | 80% |
| Class priority | 120% | batch first | 29% | 0% | 351 | 51% | 383k | 4.45 |  |
| Class priority | 120% | batch first, least work done | 32% | 0% | 418 | 51% | 155k | 4.50 |  |
| EDF + triage (move to back) | 70% | latest arrival (vLLM default) | 89% | 100% | 321 | 88% | 273k | 4.42 | 99% |
| EDF + triage (move to back) | 70% | batch first | 88% | 100% | 308 | 24% | 323k | 4.41 |  |
| EDF + triage (move to back) | 70% | batch first, least work done | 88% | 100% | 350 | 20% | 168k | 4.44 |  |
| EDF + triage (move to back) | 85% | latest arrival (vLLM default) | 88% | 85% | 362 | 95% | 353k | 4.45 |  |
| EDF + triage (move to back) | 85% | batch first | 87% | 85% | 355 | 46% | 390k | 4.44 |  |
| EDF + triage (move to back) | 85% | batch first, least work done | 87% | 88% | 408 | 48% | 229k | 4.48 |  |
| EDF + triage (move to back) | 100% | latest arrival (vLLM default) | 89% | 66% | 384 | 93% | 407k | 4.44 | 96% |
| EDF + triage (move to back) | 100% | batch first | 88% | 65% | 378 | 40% | 398k | 4.44 |  |
| EDF + triage (move to back) | 100% | batch first, least work done | 89% | 67% | 420 | 44% | 267k | 4.47 |  |
| EDF + triage (move to back) | 120% | latest arrival (vLLM default) | 87% | 43% | 353 | 92% | 385k | 4.44 | 95% |
| EDF + triage (move to back) | 120% | batch first | 87% | 44% | 362 | 42% | 370k | 4.45 |  |
| EDF + triage (move to back) | 120% | batch first, least work done | 87% | 44% | 443 | 41% | 231k | 4.48 |  |

### old vLLM design, 4,096 blocks

| Policy | Load | Who gets kicked out | Chat on time | Batch on time | Kick-outs per run | of them chats | Thrown-away work (tokens) | Finished req/s | Chat on time, full memory |
|---|---|---|---|---|---|---|---|---|---|
| Class priority | 70% | latest arrival (vLLM default) | 96% | 100% | 6 | 76% | 5k | 4.48 | 98% |
| Class priority | 70% | batch first | 96% | 100% | 7 | 5% | 6k | 4.48 |  |
| Class priority | 70% | batch first, least work done | 96% | 100% | 6 | 6% | 2k | 4.48 |  |
| Class priority | 85% | latest arrival (vLLM default) | 79% | 100% | 73 | 98% | 73k | 5.43 |  |
| Class priority | 85% | batch first | 80% | 100% | 62 | 34% | 77k | 5.43 |  |
| Class priority | 85% | batch first, least work done | 81% | 100% | 77 | 33% | 29k | 5.44 |  |
| Class priority | 100% | latest arrival (vLLM default) | 69% | 11% | 84 | 89% | 74k | 5.54 | 87% |
| Class priority | 100% | batch first | 70% | 11% | 77 | 47% | 97k | 5.53 |  |
| Class priority | 100% | batch first, least work done | 68% | 12% | 105 | 48% | 34k | 5.56 |  |
| Class priority | 120% | latest arrival (vLLM default) | 59% | 0% | 86 | 74% | 90k | 5.54 | 80% |
| Class priority | 120% | batch first | 58% | 0% | 91 | 54% | 104k | 5.54 |  |
| Class priority | 120% | batch first, least work done | 59% | 0% | 111 | 51% | 31k | 5.56 |  |
| EDF + triage (move to back) | 70% | latest arrival (vLLM default) | 99% | 100% | 6 | 79% | 6k | 4.48 | 99% |
| EDF + triage (move to back) | 70% | batch first | 99% | 100% | 9 | 8% | 8k | 4.48 |  |
| EDF + triage (move to back) | 70% | batch first, least work done | 99% | 100% | 9 | 11% | 4k | 4.48 |  |
| EDF + triage (move to back) | 85% | latest arrival (vLLM default) | 94% | 100% | 77 | 88% | 70k | 5.42 |  |
| EDF + triage (move to back) | 85% | batch first | 94% | 100% | 59 | 20% | 71k | 5.43 |  |
| EDF + triage (move to back) | 85% | batch first, least work done | 93% | 100% | 83 | 19% | 32k | 5.44 |  |
| EDF + triage (move to back) | 100% | latest arrival (vLLM default) | 91% | 89% | 102 | 96% | 106k | 5.52 | 96% |
| EDF + triage (move to back) | 100% | batch first | 91% | 89% | 97 | 45% | 105k | 5.52 |  |
| EDF + triage (move to back) | 100% | batch first, least work done | 92% | 89% | 117 | 43% | 64k | 5.54 |  |
| EDF + triage (move to back) | 120% | latest arrival (vLLM default) | 92% | 62% | 130 | 94% | 171k | 5.49 | 95% |
| EDF + triage (move to back) | 120% | batch first | 92% | 64% | 134 | 24% | 142k | 5.51 |  |
| EDF + triage (move to back) | 120% | batch first, least work done | 92% | 63% | 160 | 26% | 97k | 5.52 |  |
