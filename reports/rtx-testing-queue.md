# RTX testing queue

## Queued — Muse-Glimmer-1.5-30B-Thinkingless

- Model: [`Ash-Eriga/Muse-Glimmer-1.5-30B-Thinkingless`](https://huggingface.co/Ash-Eriga/Muse-Glimmer-1.5-30B-Thinkingless), pinned to `325052c22982f6ac596b5b642ebf0f70e5bbbc28`.
- Order: after the active Basalt/Strata campaigns. Start with the RTX PRO 5000, then qualify a configuration on the RTX 5090. Do not interrupt current tests or change pool routing.
- Preflight: upstream ships merged BF16 shards (59,553,432,752 bytes total) and a rank-1 adapter. On the PRO 5000, first verify that the merged weights and KV cache fit at a modest context before expanding. On the 5090, require a compatible quantized merged artifact, a verified adapter pairing, or a measured offload configuration; do not promise a fully GPU-resident BF16 run. Pin the engine and any base or conversion revision. First pass a known-answer generation and a tool-call smoke, including verification that the adapter is actually applied if used.
- Benchmark: run the same local quality fixtures and prefill/short-batch tests as the Glimmer baselines. Compare retrieval at 128K, 400K and 800K only where supported, with the same output budget for ranking. Separately test the publisher-recommended high effort on both baseline and derivative; record visible answers, reasoning/output tokens, truncation, strict tool-only compliance, wall time, and throughput. Label unmatched quantization or offload. Save raw runs and manifests to this repository even on failure.
- Status: queued; not downloaded, launched or measured.
