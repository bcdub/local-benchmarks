# RTX testing queue

## Completed

- Both RTX cards: ran the portable CLI’s concurrency suite on Basalt Glimmer NVFP4 with a 20-running-request limit versus a one-running-request queue, plus the portable battery once per GPU. This was a focused subset, not `--suite full`. See the [Markdown results](rtx-basalt-portable-concurrency.md). Raw responses remain private.

## Withdrawn

- **Strata:** remaining tests cancelled at the operator’s request. Preserve completed measurements; unfinished runs do not block Basalt or receive a score.

- **Muse-Glimmer-1.5-30B-Thinkingless:** withdrawn at the operator’s request. Do not start or resume it on either card, and do not test other Thinkingless quantizations. The RTX PRO 5000 job was cancelled before staging. The completed RTX 5090 `Q4_K_M` measurements and reproducibility script remain in GitHub as historical evidence, not as an active candidate.
