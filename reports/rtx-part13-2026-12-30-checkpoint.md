# RTX benchmark checkpoint

See [deployment recommendations](rtx-part13-2026-12-30-recommendations.md) and [environment notes](rtx-part13-2026-12-30-environment.md).

## Matched local quality and short batches

| GPU | Model | Basalt quality | Strata quality | Basalt 20-client batch | Strata 20-client batch |
| --- | --- | --- | --- | --- | --- |
| RTX 5090 | Qwen4 | 109/184 strict | 100/184 strict | 1.14 s | 10.16 s |
| RTX 5090 | Glimmer 1.5 | 180/184 strict | 181/184 strict | 6.47 s | 13.73 s |
| RTX PRO 5000 | Qwen4 | 103/184 strict | 97/184 strict | 1.43 s | 10.65 s |
| RTX PRO 5000 | Glimmer 1.5 | 179/184 strict | Pending | 8.44 s | 18.65 s |

Short-batch wall times count all 80 completed answers at 20 offered clients, including queueing. Scores rank only complete matching fixtures.

## Long-context retrieval

| GPU | Model | Context | Basalt | Strata |
| --- | --- | --- | --- | --- |
| RTX 5090 | Qwen4 | 128K | Correct · 3.73 s | Correct · 47.86 s |
| RTX 5090 | Qwen4 | 400K | Correct · 13.30 s | Correct · 152.21 s |
| RTX 5090 | Qwen4 | 800K | Correct · 34.60 s | Correct · 322.35 s |
| RTX 5090 | Glimmer 1.5 | 128K | Correct · 16.64 s | No visible answer at cap · 133.23 s |
| RTX 5090 | Glimmer 1.5 | 400K | Correct · 103.39 s | No visible answer at cap · 862.87 s |
| RTX 5090 | Glimmer 1.5 | 800K | Correct · 360.27 s | No visible answer at cap · 2970.32 s |
| RTX PRO 5000 | Qwen4 | 128K | Correct · 5.34 s | Correct · 348.90 s |
| RTX PRO 5000 | Qwen4 | 400K | Correct · 19.20 s | Correct · 55.86 s |
| RTX PRO 5000 | Qwen4 | 800K | Correct · 47.06 s | Correct · 114.20 s |
| RTX PRO 5000 | Glimmer 1.5 | 128K | Correct · 21.15 s | No visible answer at cap · 259.96 s |
| RTX PRO 5000 | Glimmer 1.5 | 400K | Correct · 126.24 s | No visible answer at cap · 1704.83 s |
| RTX PRO 5000 | Glimmer 1.5 | 800K | Correct · 429.81 s | Not measured or not scored |

The table shows the original matched retrieval runs. A separate higher-cap diagnostic is not used to rank them.

## Thinkingless Q4_K_M

| GPU | Local quality | 1-client short batch |
| --- | --- | --- |
| RTX 5090 | 182/184 strict | 71.40 s |
| RTX PRO 5000 | Pending | — |

This is the separate llama.cpp 8K candidate, not an engine-only or long-context comparison. See the [testing queue](rtx-testing-queue.md).
