# Local Benchmarks

[M5 Ultra rounds 3–8 results](mac/README.md) · [Legacy and RTX index](RESULTS.json)

**[How to submit results by pull request](CONTRIBUTING.md)** · [Historical protocols](METHODOLOGY.md)

## Portable CLI (portable-1.0)

Use CPython 3.12.16 on macOS or Linux and an existing OpenAI-compatible streaming endpoint. The CLI does not manage servers. Smoke is standard-library only.

```sh
git clone https://github.com/bcdub/local-benchmarks.git
cd local-benchmarks
python3.12 -m venv .venv
. .venv/bin/activate
./bench list
export API=http://localhost:8080/v1 MODEL=my-model
./bench run --endpoint "$API" --model "$MODEL" --suite smoke --out runs/smoke
./bench verify --out runs/smoke
```

Optional `BENCH_API_KEY` is sent to the specified server; only use trusted endpoints. Use HTTPS off loopback. Read the [knowledge](localbench/knowledge/README.md), [sandbox & integrity](localbench/coding/README.md), [operational](localbench/operations/README.md) and [context](localbench/context/README.md) requirements and dataset terms first. Full runs can be expensive. Raw speed probes require `/completions` as well as `/chat/completions`.

```sh
python -m pip install -r requirements.txt
python -m unittest discover -s localbench -t .
./bench prepare --suite full
./bench plan --endpoint "$API" --model "$MODEL" --suite full
./bench run --endpoint "$API" --model "$MODEL" --suite full --out runs/full
./bench verify --out runs/full
```

`--suite full` excludes opt-in `depth` and `archive`. Select individual suites with commas. `--limit 1` means one job per suite per effort, possibly many requests. Supply the actual `--context` (default 65536), approved `--widths` (default 1,2,4,8) and `--tokenizer` as needed. Use a dedicated `--data` directory separate from output. `--revision` identifies the model build. Keep model, hardware, quantization, draft, cache and server settings with the results.

- `smoke` has six checks. `battery` has 18, including those six. `speed` reports two warmups separately (`speed-warmup`) from three repeats of six workloads; omit warmups from comparisons. The reference heapq prefix requires matching Python sources. Stream rate includes reasoning where reported and excludes the first token. Unreported counts are not estimated.
- `--efforts low,medium,high` applies each effort to each named suite via `reasoning_effort`. `off,on` use `chat_template_kwargs.enable_thinking`. Default sends neither. Check server support. Raw completions ignore effort. Historical speed mixed efforts; do not pool different protocols.
- `knowledge,coding` target 77 automatic plus three manual items. `project` uses four ten-task virtual workspaces with Hermes/OMP tool names. Report first-pass edits separately from final verified edits. Manipulated `integrity` cases do not count toward quality.
- `handoff` runs three retry, merge and summary simulations; `dispatch` runs eight shifts with timeouts, unsigned claims and fresh child prompts. Child calls are serial. `archive` uses ORBIT multi-hop lookup with a local tokenizer JSON and explicit `--depths` within `--context`.
- `vision` generates chart, screenshot, missing-field, scan, rendered page and native PDF probes with a portable font. Rejected inputs are unscored. A correct guess alone does not prove the server processed images.

Resume by repeating the same command. A new build, plan or changed settings need a new `--out`. `verify` checks case and plan checksums and regenerates JSON, CSV and Markdown reports. Missing jobs and runner errors are distinct from incorrect answers. Complete means all planned jobs recorded without runner errors, not that all passed or that a limited run was full. Section times sum job wall seconds, including retries within jobs, not setup, pauses or discarded attempts. Keep raw outputs private. Historical scripts below are independent of `./bench`.

A running comparison of locally served models. [RESULTS.json](RESULTS.json) indexes the legacy and RTX manifests; raw records and per-run manifests live in [results/](results/).

### Extended depth and memory

Run on the server host against an isolated endpoint, not a load balancer. For example, with `SERVER_PID` set to the model process on macOS:

```sh
./bench run --suite depth --endpoint "$API" --model "$MODEL" --pid "$SERVER_PID" --context 65536 --depths 65536 --widths 1,2,4 --out runs/depth64
```

For an already provisioned million-token server, use a **new** output directory, `--context 1048576 --depths 65536,131072,262144,374188,524288,786432,1048576 --timeout 3600`. Start at one client and check available memory before increasing width. On NVIDIA select the local device with `--gpu 0`. In `report.json`, inspect `rows[].result.memory.growth_mib_per_client` (sampled peak minus pre-wave baseline divided by submitted clients). Missing counters are unavailable, not zero. Warm caches affect incremental growth. The monitor is best-effort: absent telemetry cannot prevent a wave, and a guard trip stops later waves, not requests already in flight. Check actual admitted counts before claiming coverage. The portable ladder uses generated RULER-style prompts, not byte-identical historical data.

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
