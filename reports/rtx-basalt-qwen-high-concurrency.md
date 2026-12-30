# Basalt Qwen4: high-concurrency sweep

Portable repository revision `c93455d3a554cdb1dbbdfcb47e7e62cfb4a26723`. Qwen4 NVFP4, int8 KV, 65,536 configured context, RAM-backed PLE; short record-ID requests with a 512-token max output. Three waves per point. These are offered client counts on a short-prompt fixture, not long-context or actual scheduler occupancy. Raw responses are not published.

## rtx5090

| Running limit | Offered clients | Correct | Median wave (s) | Correct/s | p95 first answer (s) | Metered output tok/s |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 20 | 8 | 24/24 | 0.931 | 8.790 | 0.804 | 216.45 |
| 20 | 12 | 36/36 | 1.333 | 9.080 | 1.131 | 259.28 |
| 20 | 16 | 48/48 | 1.689 | 9.357 | 1.423 | 263.56 |
| 20 | 20 | 60/60 | 2.123 | 9.231 | 1.780 | 269.56 |
| 20 | 24 | 72/72 | 2.573 | 9.366 | 2.089 | 269.80 |
| 20 | 32 | 96/96 | 3.451 | 9.246 | 2.799 | 266.78 |
| 20 | 40 | 120/120 | 4.228 | 9.419 | 3.392 | 278.41 |
| 20 | 48 | 144/144 | 5.136 | 9.325 | 4.184 | 271.52 |
| 20 | 64 | 192/192 | 6.870 | 9.440 | 5.452 | 272.24 |
| 32 | 8 | 24/24 | 0.916 | 8.658 | 0.791 | 213.19 |
| 32 | 12 | 36/36 | 1.338 | 9.047 | 1.158 | 258.35 |
| 32 | 16 | 48/48 | 1.756 | 9.019 | 1.505 | 254.02 |
| 32 | 20 | 60/60 | 2.127 | 9.341 | 1.787 | 272.76 |
| 32 | 24 | 72/72 | 2.590 | 9.366 | 2.122 | 269.79 |
| 32 | 32 | 96/96 | 3.419 | 9.444 | 2.784 | 272.49 |
| 32 | 40 | 120/120 | 4.254 | 9.377 | 3.476 | 277.16 |
| 32 | 48 | 144/144 | 5.158 | 9.271 | 4.205 | 269.97 |
| 32 | 64 | 192/192 | 6.818 | 9.465 | 5.631 | 272.96 |
| 48 | 8 | 24/24 | 0.927 | 8.726 | 0.807 | 214.87 |
| 48 | 12 | 36/36 | 1.347 | 8.911 | 1.168 | 254.45 |
| 48 | 16 | 48/48 | 1.736 | 9.182 | 1.478 | 258.62 |
| 48 | 20 | 60/60 | 2.143 | 9.315 | 1.791 | 272.00 |
| 48 | 24 | 72/72 | 2.572 | 9.321 | 2.157 | 268.51 |
| 48 | 32 | 96/96 | 3.429 | 9.356 | 2.870 | 269.97 |
| 48 | 40 | 120/120 | 4.232 | 9.470 | 3.449 | 279.92 |
| 48 | 48 | 144/144 | 5.144 | 9.340 | 4.225 | 271.97 |
| 48 | 64 | 192/192 | 6.880 | 9.388 | 5.629 | 270.73 |

- **Highest measured goodput:** 40 offered, running limit 48, 9.470 correct requests/s, p95 first answer 3.449 s. Uncached input: 31778.7 tok/s to the last first streamed token; 26904.9 tok/s over the entire wave.
- **Smallest offered load within 95% of peak:** 12 offered, running limit 20, 9.080 correct requests/s, p95 first answer 1.131 s. Uncached input: 30779.4 tok/s to the last first streamed token; 25614.5 tok/s over the entire wave.

Input rates above use API-metered prompt tokens minus reported cache hits, with median rates across barrier-synchronized waves. The last-first-token boundary includes queueing and overlapping decode; it is not isolated prefill kernel time.

### Prefill and decode

Additional three-wave sample at running limit 48. Medians across waves. Prefill excludes cached prompt tokens; decode includes reasoning where metered.

| Offered clients | Correct | Native prefill/request tok/s | Native decode/request tok/s | Aggregate prefill to last first token | Aggregate decode first-to-last | Aggregate input/output over entire wave |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 3/3 | 38187.9 | 718.1 | 31455.3 | 712.4 | 22794.3 / 208.3 |
| 40 | 120/120 | — | — | — | 275.7 | — / 276.0 |

Native rates are per request, not summed across requests. Aggregate windows use measured client timestamps and can overlap: the prefill window includes queueing, and the decode window can include later requests’ prefill. Whole-wave rates include both phases. A dash means native or client telemetry was unavailable.

## rtx5000

| Running limit | Offered clients | Correct | Median wave (s) | Correct/s | p95 first answer (s) | Metered output tok/s |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 20 | 8 | 24/24 | 1.153 | 6.968 | 1.008 | 171.57 |
| 20 | 12 | 36/36 | 1.707 | 7.004 | 1.563 | 200.00 |
| 20 | 16 | 48/48 | 2.223 | 7.141 | 1.979 | 201.15 |
| 20 | 20 | 60/60 | 2.830 | 7.035 | 2.494 | 205.42 |
| 20 | 24 | 72/72 | 3.477 | 6.891 | 3.038 | 198.51 |
| 20 | 32 | 96/96 | 4.633 | 6.917 | 4.052 | 199.60 |
| 20 | 40 | 120/120 | 5.735 | 7.012 | 4.928 | 207.26 |
| 20 | 48 | 144/144 | 7.105 | 6.752 | 6.234 | 196.61 |
| 20 | 64 | 192/192 | 9.318 | 6.842 | 8.083 | 197.30 |
| 32 | 8 | 24/24 | 1.203 | 6.557 | 1.056 | 161.47 |
| 32 | 12 | 36/36 | 1.728 | 6.974 | 1.542 | 199.13 |
| 32 | 16 | 48/48 | 2.285 | 7.032 | 2.037 | 198.07 |
| 32 | 20 | 60/60 | 3.009 | 6.691 | 2.590 | 195.36 |
| 32 | 24 | 72/72 | 3.555 | 6.851 | 3.037 | 197.35 |
| 32 | 32 | 96/96 | 4.633 | 6.870 | 4.058 | 198.23 |
| 32 | 40 | 120/120 | 5.801 | 6.894 | 5.043 | 203.77 |
| 32 | 48 | 144/144 | 7.101 | 6.762 | 6.201 | 196.88 |
| 32 | 64 | 192/192 | 9.531 | 6.713 | 8.281 | 193.58 |
| 48 | 8 | 24/24 | 1.225 | 6.622 | 1.082 | 163.08 |
| 48 | 12 | 36/36 | 1.723 | 6.931 | 1.532 | 197.93 |
| 48 | 16 | 48/48 | 2.245 | 7.096 | 1.974 | 199.88 |
| 48 | 20 | 60/60 | 2.832 | 7.017 | 2.510 | 204.90 |
| 48 | 24 | 72/72 | 3.522 | 6.859 | 3.050 | 197.59 |
| 48 | 32 | 96/96 | 4.633 | 6.902 | 4.051 | 199.14 |
| 48 | 40 | 120/120 | 5.679 | 7.042 | 4.933 | 208.14 |
| 48 | 48 | 144/144 | 7.054 | 6.801 | 6.190 | 198.03 |
| 48 | 64 | 192/192 | 9.513 | 6.715 | 8.282 | 193.66 |

- **Highest measured goodput:** 16 offered, running limit 20, 7.141 correct requests/s, p95 first answer 1.979 s. Uncached input: 22704.9 tok/s to the last first streamed token; 20487.3 tok/s over the entire wave.
- **Smallest offered load within 95% of peak:** 8 offered, running limit 20, 6.968 correct requests/s, p95 first answer 1.008 s. Uncached input: 23001.1 tok/s to the last first streamed token; 19741.6 tok/s over the entire wave.

Input rates above use API-metered prompt tokens minus reported cache hits, with median rates across barrier-synchronized waves. The last-first-token boundary includes queueing and overlapping decode; it is not isolated prefill kernel time.

### Prefill and decode

Additional three-wave sample at running limit 20. Medians across waves. Prefill excludes cached prompt tokens; decode includes reasoning where metered.

| Offered clients | Correct | Native prefill/request tok/s | Native decode/request tok/s | Aggregate prefill to last first token | Aggregate decode first-to-last | Aggregate input/output over entire wave |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 3/3 | 29119.8 | 568.4 | 25179.1 | 616.7 | 18939.5 / 171.4 |
| 16 | 48/48 | — | — | 22285.8 | 204.2 | 20189.3 / 200.8 |

Native rates are per request, not summed across requests. Aggregate windows use measured client timestamps and can overlap: the prefill window includes queueing, and the decode window can include later requests’ prefill. Whole-wave rates include both phases. A dash means native or client telemetry was unavailable.
