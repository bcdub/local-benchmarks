# RTX Part 13 reproduction: deployment recommendations

This is an interim decision note. The [machine-readable comparison](rtx-part13-2026-12-30.json) and the [environment notes](rtx-part13-2026-12-30-environment.md) contain the evidence and limitations. The two serving configurations use different model packs. Treat rankings as applying to the tested model-plus-engine configuration, not to the engine alone.

| GPU and model | Choice | Evidence and limits |
| --- | --- | --- |
| RTX 5090, Qwen4 | **Basalt by default. Strata when strict tool-only responses are required.** | On the same 184 cases, exact scores were 109 for Basalt and 100 for Strata; strict tool-only was 10/12 vs. 12/12. Basalt was faster on the short batch and all three successful long-context lookups. |
| RTX 5090, Glimmer 1.5 | **Basalt by default. Neither for strict tool-only responses without a tested adapter.** | Strata passed one additional case (181/184 vs. 180/184); that was the only disagreement. Both produced correct tool arguments on all 12 cases, but every tool response contained extra text. Basalt was faster on the matched short workload and returned all retrieval codes at 128K, 400K, and 800K. Under the shared 512-token cap, Strata never produced a visible retrieval answer. In a separate 128K diagnostic Strata returned all codes in 269.60 s with a 2,048-token cap. Do not use that unmatched cap in the ranking. |
| RTX PRO 5000, Qwen4 | **Basalt by default. Strata when strict tool-only responses are required.** | On 184 verified matching cases, Basalt scored 103 and Strata 97 strictly (142 vs. 139 ignoring a single outer bold wrapper); strict tool-only was 10/12 vs. 12/12. Basalt was faster on the short batch at every offered client count and on all three successful long-context lookups. Both wide suites completed. |
| RTX PRO 5000, Glimmer 1.5 | **Basalt leads the measured short batch and retrieval; overall decision pending.** | Both went 80/80 at 20 offered clients, with Basalt at 8.44 s and Strata at 18.65 s. Basalt retrieved all three codes at 128K (21.15 s) and 400K (126.24 s). Strata exhausted the matching 512-token allowance at both depths without a visible answer (259.96 s and 1,704.83 s respectively). Strata’s 800K probe and quality suite remain open. |

On exact Qwen4 grading, paired disagreement matters: of the 184 matched cases, Basalt alone passed 16 and Strata alone passed 7 on the RTX 5090; on the RTX PRO 5000 the corresponding counts were 17 and 11. The overall Basalt recommendation does not imply it succeeds on every case Strata handles.

The RTX 5090 Glimmer wide-suite concurrency run independently supports the Basalt default. At 16 offered clients, all 64 unique prompt fixtures matched by hash and design; both configurations produced visible text and 16,384 metered output tokens, with every request reaching the 256-token cap. Basalt took 20.55 s (797.35 output tok/s); Strata took 61.58 s (266.08 output tok/s). This is matched capped generation throughput, not a task-correctness result. The metered input token counts differ by 11 per request despite the identical external prompts.

### Withdrawn candidate: Thinkingless Q4_K_M

Withdrawn at the operator’s request and excluded from recommendations. The completed RTX 5090 run remains in the raw archive for reproducibility. The RTX PRO 5000 job was cancelled before staging; there is no result for that card.

Neither recommendation changes pool routing. If tool-only compliance is mandatory, use the strict score and verify any output adapter separately; do not substitute an argument-only score.
