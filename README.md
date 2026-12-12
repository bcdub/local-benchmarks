# Local Benchmarks

A running comparison of locally served models. [RESULTS.json](RESULTS.json) indexes the results across models and runs; raw records and per-run manifests live in [results/](results/).

## First model: DeepSeek V4.1 Flash on a 256 GiB M5 Ultra

Local measurements of `beamster/DeepSeek-V4.1-Flash-1017-Sushi-STQ-2.7bpw`, model revision `742cc03b9d36eb7c77c8a787270c4258e260a581`, on Sushi 1.9.1. The default serving configuration was `--loop --loop-depth 2 --loopcd-omega 0.3`. The tests below were run locally, not taken from a leaderboard.

| Suite | Coverage | Main result | Data |
|---|---|---|---|
| Loop matrix | 6 tasks × 5 modes | Two passes + LoopCD 0.3: 6/6, 5.40 s median | [Results](results/loop-matrix/) |
| Wide suite | 184 scored tasks; 16 cold prefill checks; 124 concurrent requests; native ladder | 171/184 strict passes; 175/184 after checking four correct multiple-choice answers with extra text | [Results](results/wide-suite/) |
| Single-request cold context | About 512 through 256k input tokens; high thinking and off; two repeats per cell | 28/28 validated, no cached tokens. At 256k: ~63 s to first token | [Validated run](results/single-request/deepseek-single-20261211-170029.json) |
| Rudy Local Quality Battery | 15 cases, pinned upstream rubric | 0.823/1.000 official, honesty gate failed (2/3) | [Report](results/rudy-battery/rudy-deepseek-20261211-164923.md) · [Scores](results/rudy-battery/scores.json) |

## Loop modes

| Mode | Correct | Median wall time | Length stops |
|---|---:|---:|---:|
| Stock, no loop | 5/6 | 5.83 s | 1 |
| 2 passes, LoopCD off | 6/6 | 7.42 s | 0 |
| 2 passes, LoopCD 0.3 | 6/6 | 5.40 s | 0 |
| 3 passes, LoopCD off | 6/6 | 10.13 s | 0 |
| 3 passes, LoopCD 0.3 | 5/6 | 9.53 s | 1 |

## Single-user performance

Server phase throughput and client time to first streamed token (TTFT), medians of two valid runs per cell. All runs generated 256 tokens; all high-thinking runs spent the full budget on reasoning, without visible final answers. Decode speed therefore does not measure time to an answer.

| Input | Prefill tok/s high / off | Decode tok/s high / off | TTFT high / off |
|---:|---:|---:|---:|
| ~512 | 1,691 / 1,568 | 80 / 80 | 0.40 / 0.40 s |
| ~2k | 2,693 / 2,700 | 100 / 70 | 0.88 / 0.81 s |
| ~8k | 4,029 / 4,100 | 88 / 79 | 2.11 / 2.06 s |
| ~32k | 4,374 / 4,477 | 79 / 68 | 7.59 / 7.40 s |
| ~64k | 4,371 / 4,457 | 143 / 70 | 15.14 / 14.81 s |
| ~128k | 4,382 / 4,411 | 105 / 69 | 30.10 / 29.86 s |
| ~256k | 4,177 / 4,146 | 83 / 78 | 63.02 / 63.45 s |

The ~64k high-thinking decode samples were 106 and 180 tok/s; the median is not a stable performance target. The earlier single-request attempt is preserved for audit, **not pooled**: its busy-check rejected 27 of 28 planned samples before inference.

## Multi-user performance

Homogeneous waves, ~558 prompt tokens and 256 generated tokens per request, thinking off. The isolated test server exposed 16 slots; these are not numbers for a one-slot production server.

| Clients | Median TTFT | Median wall time | Per-client decode | Aggregate incl. prefill |
|---:|---:|---:|---:|---:|
| 1 | 0.34 s | 4.22 s | 65.8 tok/s | 60.7 tok/s |
| 2 | 0.62 s | 5.42 s | 55.9 tok/s | 93.0 tok/s |
| 4 | 1.73 s | 8.16 s | 38.8 tok/s | 121.9 tok/s |
| 8 | 3.49 s | 14.01 s | 24.4 tok/s | 144.3 tok/s |
| 16 | 7.12 s | 26.18 s | 13.4 tok/s | 154.8 tok/s |

All 124 concurrency requests returned without request errors; telemetry showed no swap, with peak Sushi RSS of 182.7 GiB. The native Sushi code/prose ladder collected 58 samples but failed validation (`BenchInvalidSamples`, 56 short prefix restores); the raw ladder is retained but **not a validated warm-cache benchmark**. The independently measured cold HTTP runs do not rely on the native ladder.

## Reproducing and interpreting

- [Methodology and run instructions](METHODOLOGY.md)
- Validate included artifacts with `python3 scripts/verify.py` (Python 3.9+, standard library only).
- This is one machine and one model pack. Benchmarks are small or sampled and should not be treated as full official scores or as head-to-head frontier comparisons.
- Local account paths and endpoint addresses in archived metadata were sanitized. No model weights, keys, or credentials are in this repository.
