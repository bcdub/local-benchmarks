# RTX Part 13 reproduction: deployment recommendations

This is an interim decision note. The [machine-readable comparison](rtx-part13-2026-12-30.json) and the [environment notes](rtx-part13-2026-12-30-environment.md) contain the evidence and limitations. The two serving configurations use different model packs. Treat rankings as applying to the tested model-plus-engine configuration, not to the engine alone.

| GPU and model | Choice | Evidence and limits |
| --- | --- | --- |
| RTX 5090, Qwen4 | **Basalt by default. Strata when strict tool-only responses are required.** | On the same 184 cases, exact scores were 109 for Basalt and 100 for Strata; strict tool-only was 10/12 vs. 12/12. Basalt was faster on the short batch and all three successful long-context lookups. |
| RTX 5090, Glimmer 1.5 | **Basalt by default. Neither for strict tool-only responses without a tested adapter.** | Strata passed one additional case (181/184 vs. 180/184); that was the only disagreement. Both produced correct tool arguments on all 12 cases, but every tool response contained extra text. Basalt was faster on the matched short workload and returned all retrieval codes at 128K, 400K, and 800K. Under the shared 512-token cap, Strata never produced a visible retrieval answer. An isolated higher-cap diagnostic remains separate from the ranking. |
| RTX PRO 5000, Qwen4 | **Basalt by default. Strata when strict tool-only responses are required.** | On 184 verified matching cases, Basalt scored 103 and Strata 97 strictly (142 vs. 139 ignoring a single outer bold wrapper); strict tool-only was 10/12 vs. 12/12. Basalt was faster on the short batch at every offered client count and on all three successful long-context lookups. The separate wide-suite performance phase is still running. |
| RTX PRO 5000, Glimmer 1.5 | **Not yet ranked.** | Basalt completed the full suite; Strata is queued behind the active Qwen4 benchmark. |

Neither recommendation changes pool routing. If tool-only compliance is mandatory, use the strict score and verify any output adapter separately; do not substitute an argument-only score.
