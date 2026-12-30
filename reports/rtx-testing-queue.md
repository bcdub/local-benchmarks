# RTX testing queue

## Queued — Muse-Glimmer-1.5-30B-Thinkingless

- Model: [`Ash-Eriga/Muse-Glimmer-1.5-30B-Thinkingless-GGUF`](https://huggingface.co/Ash-Eriga/Muse-Glimmer-1.5-30B-Thinkingless-GGUF) at `93d5594a93cd716aa70d5c0f8b9ae901c3b9fb3c`; select `Muse-Glimmer-1.5-30B-Thinkingless-Q4_K_M.gguf` (17,366,411,808 bytes), the largest listed four-bit file. SHA-256: `0acd1cb62b6f9cbfd421e7ddaf9306a12818931addf1278238d7401f69dae5c2`. This replaces the BF16 plan; do not fetch the BF16 checkpoint or vision projector for text-only runs.
- Order: the [test runner](../scripts/rtx/thinkingless_q4.sh) waits for the existing campaign on each GPU. Pin llama.cpp `b13810` and the CUDA 12.8 package. Verify model load, GPU offload and a known answer. Then run a one-client short batch and the matched local quality suite at 8K. Keep pool routing unchanged; restore any temporarily stopped standalone endpoint.
- Follow-up, only if warranted: if quality (including strict tool formatting and reasoning) falls short despite adequate speed, consider `Q5_K_M` as a precision control. If speed or memory is the problem and quality is acceptable, try the smaller `IQ4_XS` or `Q4_K_S` under matched conditions. If reasoning truncation is the problem, test output budget and effort before attributing it to quantization. Do not stage more quantizations by default.
- Status: queued; no benchmark result yet.
