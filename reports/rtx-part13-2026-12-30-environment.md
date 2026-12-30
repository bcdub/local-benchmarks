# RTX Part 13 reproduction: runtime observations

These observations document the tested configurations, not finish times or hardware limits. The [comparison report](rtx-part13-2026-12-30.json) records completed benchmark measurements.

- **Strata Qwen4 concurrency:** the pinned launcher on both cards reported eight active slots even when offered 20 clients. Remaining requests queued. Wall times are for the entire batch, not an eight- or 20-stream decode measurement.
- **RTX PRO 5000, Strata Qwen4 long-context probe:** startup reported all 10,240 experts resident in the GPU cache. At about 03:33 UTC, a later short observation found 16 Strata threads in block-I/O wait and GPU utilization at 0% across six samples. At 03:33:47 UTC the engine’s process-level physical read counter advanced from 21,304,807,424 to 21,309,149,184 bytes over the sampling interval. The host uses rotating storage for its active installation. These samples show I/O activity during this request, not which file or stage dominated the eventual wall time. Expert residency and storage activity are not mutually exclusive.
- **RTX 5090, Strata Glimmer:** the serving log reported device-resident NVFP4 global KV and FP16 sliding-window KV, with no global KV in host memory. Do not use this run as a host-RAM KV offload measurement.
