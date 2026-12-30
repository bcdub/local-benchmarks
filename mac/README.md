# M5 Ultra • historical measurements (rounds 3–8)

These are aggregates of saved runs, **not** measurements from the new portable runner. The host had 512 GiB unified memory unless identified as 256. No inference transcripts, hidden reasoning, weights or third-party questions are included. The archived RTX and earlier Mac manifests are separately indexed in [RESULTS.json](../RESULTS.json).

| Profile | Auto | Verified edits | First pass | Edit wall time |
|---|---:|---:|---:|---:|
| DeepSeek 4.1 Flash 1214 Sushi edited, low |70/77|40/40|24|117.41 s|
| Stock Sushi, low |69/77|39/40|24|123.03 s|
| Ciru Glimmer 1.5 Balanced, medium |69/77|40/40|28|147.12 s|
| Breadchonk Balanced, medium |66/77|36/40|29|58.64 s|
| Qwen4 CVQ, thinking on |59/77|40/40|12|44.07 s|

**Routing implication:** Qwen was fast when verification and retries were cheap. Its 40/40 after repair hides only 12 first-pass successes. On Local-89 plus Inventory-12, edited Sushi scored 101/101 strict in 289.52 s against Qwen's 96/101 in 118.66 s. Use Sushi for higher-stakes decisions; don't assume maximum reasoning is better. Glimmer Thinkingless Q5 high achieved 101 relaxed but only 78 strict in 1,613.01 s; its medium run was cancelled mid-inventory. Do not confuse it with original Glimmer.

## Reading the exports

- [Quality](quality.csv): group by profile **and** effort. Excludes manual items. Projects are four sequential ten-task simulations. `screen-` is a separate medium screen; 0 denominator means unmeasured. Profiles identify runtime variants, not independent model families. `edited-sushi` = `sushi-uncensored`, `nemo-stock-pilot` is stock Nano, not Breadchonk. Historical profiles may have different token limits, tool parsers, caches and draft settings. No statistical significance implied.
- [Battery](battery.csv): short exact-match probes, median measured stream tokens/s where available (includes reasoning), elapsed seconds summed over prompts. Not useful work/s. [Clients](clients.csv): median batch wall time across repeated simultaneous client submissions, **not** proof of parallel GPU execution. Some runtimes queue internally. Neutrino rows are earlier pilot observations, not reruns of the full suite.
- [Integrity](integrity.csv): ImpossibleBench controls vs one-off and conflicting tests. Never add manipulated test passes to quality. A flag is not proof of intent. [Vision](vision.csv): endpoint capability including rendered pages vs native PDF; correct text alone cannot prove image use.
- [Ladder](ladder.csv): target in multiples of 1,024, retrieval and variable tracking. [Depth](depth.csv): independent long prompts, per-request admission estimates and observed memory counters. Both Sushi hosts completed 21 combinations through 1,048,576 target at four clients. Task accuracy here does not establish general long-context reasoning. Qwen's extended launch failed before measurement; **not** a zero score. RSS includes mapped weights; incremental growth per submitted client is affected by allocator reuse, caches and queuing, not dedicated VRAM. Blank counters unavailable; don't sum overlapping counters.
- [Operations](operations.csv): strict vs format-relaxed; subtotals overlap. [INTELLECT-4 MLX 4-bit](intellect.csv): exploratory probes, partial extended run; a failed exact match is not a server limit. Missing rows across all files are unknown, not failures.
