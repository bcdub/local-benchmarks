# RTX Qwen4 and Glimmer 1.5 comparison

This is a local comparison, not a replication of somebody else’s private task set. The engines also use different weight formats, so the results compare **serving configurations**, not engine code in isolation.

- Basalt 0.12.0 uses its NVFP4 model packs. The first Strata 0.2.46 comparison used the Unsloth UD-Q4_K_XL builds. On the RTX 5090, Qwen4 failed to load at all three attempted limits because the canonical tensor table was missing `blk.0.attn_qkv.weight`; Strata rejected the Glimmer GGUF as unsupported on the custom-model path. The substitute runs use catalog packs: Qwen4 Balanced v3 with Q4 PLE and MTP, and Glimmer GSQ-RCO IQ3_S with the release-pinned DFlash-2 companion. Their results remain separate from the failed Unsloth launches. Exact revisions, launch arguments when captured, and host metadata are in the result manifests. Loading from disk is not prompt latency.
- `part13_probe.py` uses 80 fixed short arithmetic requests per client count (1, 4, 8, 20). They are an API and load test, not a model-quality ranking. Throughput is all reported generated tokens divided by elapsed batch wall time, including client overhead. For small outputs, report both time and throughput: generating more reasoning tokens can increase counts without improving task speed. The workload is sent in waves, so offered concurrency need not be actual simultaneous GPU decoding.
- Its long-context tests distinguish three current codes from three superseded codes in synthetic records. The archive reports the actual `usage.prompt_tokens`, validates it within 2.5% of the target, and shows exact final-format compliance separately. An 800K pass demonstrates retrieval for that test document, not arbitrary 800K reasoning. Unattempted and unsupported runs are not scores.
- `wide_endpoint.py` is the OpenAI-compatible adaptation of the local wide suite. It uses the five fixture hashes and seed 417 in `results/wide-suite/config.json`. Use an isolated loopback endpoint, put the five datasets next to a private copy of the runner, and run `python3 wide_endpoint.py --base http://127.0.0.1:8018 --out /path/to/run --max-context N`. The quality section uses 184 tasks and requests high effort; the engine may interpret effort differently. Throughput and retrieval phases are separate from the quality section.
- The primary suite score retains the original grader. The archive also shows a narrow Markdown normalization: only a single surrounding `**…**` is ignored on exact-answer GSM8K and BBH cases. Tool metrics distinguish exact structured arguments from correct structured calls with no extra final-answer text. Raw data are synthetic benchmark artifacts; do not use this runner or archive format for private endpoint traffic.
- Recommendations are per GPU and model. Prefer a valid, complete head-to-head comparison; look at strict quality, tool-call reliability, ability to complete the requested context, and then wall time and aggregate throughput. If a configuration wins different workloads, report both rather than declaring a universal winner.

- For the Strata catalog Glimmer retry, place the release-pinned `dflash-Muse-Glimmer-1.5-30B-Q4_K.gguf` beside the model under `models/glimmer/`. Strata discovers it there; `--dfly-model` is a Hy4-specific control, not a Glimmer option. The `glimmer/gsq-rco-iq3_s` loopback launch plan was validated on both hosts before executing the reruns.

Run the first probe against a loaded model:

```bash
python3 scripts/rtx/part13_probe.py http://127.0.0.1:8018 /path/to/probe 1048576 --smoke
python3 scripts/rtx/part13_probe.py http://127.0.0.1:8018 /path/to/full-probe 1048576
python3 scripts/verify.py
```

`1048576` is an example of a confirmed server setting, not a promise that an engine or GPU supports that context. Use a new output directory for every run; records append.
