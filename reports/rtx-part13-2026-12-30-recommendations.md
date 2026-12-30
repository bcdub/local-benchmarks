# RTX Part 13 reproduction: deployment recommendations

This is an interim decision note. The [machine-readable comparison](rtx-part13-2026-12-30.json) and the [environment notes](rtx-part13-2026-12-30-environment.md) contain the evidence and limitations. The two serving configurations use different model packs. Treat rankings as applying to the tested model-plus-engine configuration, not to the engine alone.

| GPU and model | Choice | Evidence and limits |
| --- | --- | --- |
| RTX 5090, Qwen4 | **Basalt by default. Strata when strict tool-only responses are required.** | On the same 184 cases, exact scores were 109 for Basalt and 100 for Strata; strict tool-only was 10/12 vs. 12/12. Basalt was faster on the short batch and all three successful long-context lookups. |
| RTX 5090, Glimmer 1.5 | **Basalt by default. Neither for strict tool-only responses without a tested adapter.** | Strata passed one additional case (181/184 vs. 180/184); that was the only disagreement. Both produced correct tool arguments on all 12 cases, but every tool response contained extra text. Basalt was faster on the matched short workload and returned all retrieval codes at 128K, 400K, and 800K. Under the shared 512-token cap, Strata never produced a visible retrieval answer. An isolated higher-cap diagnostic remains separate from the ranking. |
| RTX PRO 5000, Qwen4 | **Basalt by default. Strata when strict tool-only responses are required.** | On 184 verified matching cases, Basalt scored 103 and Strata 97 strictly (142 vs. 139 ignoring a single outer bold wrapper); strict tool-only was 10/12 vs. 12/12. Basalt was faster on the short batch at every offered client count and on all three successful long-context lookups. Both wide suites completed. |
| RTX PRO 5000, Glimmer 1.5 | **Basalt leads the measured short batch and 128K retrieval; overall decision pending.** | Both went 80/80 at 20 offered clients, with Basalt at 8.44 s and Strata at 18.65 s. Basalt retrieved all three 128K codes in 21.15 s. Strata took 259.96 s and used the same 512-token limit without producing a visible answer. Longer Strata retrieval and its quality suite remain open. |

### Thinkingless Q4_K_M (8K, llama.cpp)

On RTX 5090, Thinkingless scored **182/184** on the same verified fixtures as Basalt (180) and Strata (181), with no request errors. It got all 12 tool arguments right but passed 0/12 under strict tool-only output. Its matched single-client short batch went 80/80 in 71.40 s, versus 15.18 s for Basalt and 25.57 s for Strata. Keep Basalt as the default. Do not stage Q5_K_M for quality on this evidence. If a smaller GGUF or more KV headroom is itself useful, IQ4_XS is a focused follow-up on the same engine, but do not expect a smaller file alone to close the measured gap. A same-engine baseline is required before attributing that gap to the Thinkingless edit. RTX PRO 5000 run remains queued.

Neither recommendation changes pool routing. If tool-only compliance is mandatory, use the strict score and verify any output adapter separately; do not substitute an argument-only score.
