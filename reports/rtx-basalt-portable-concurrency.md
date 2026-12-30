# Basalt Glimmer — portable concurrency versus one-slot queue

Repository protocol: `c93455d3a554cdb1dbbdfcb47e7e62cfb4a26723`. Basalt Glimmer NVFP4, int8 KV, 65,536 context. Only the configured running-request limit changes within each GPU. Ubuntu CPython 3.12.3 (not the documented reference patch). Output rates include reasoning where metered. Raw responses remain on the benchmark hosts.

## rtx5090

| Offered | Correct queue / batch | Queue median wave | Batch median wave | Correct requests/s queue → batch | p95 first visible queue → batch | Output tok/s queue → batch |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 3/3 / 3/3 | 0.836 s | 0.821 s | 1.19 → 1.22 | 0.836 s → 0.804 s | 313.05 → 319.74 |
| 2 | 6/6 / 6/6 | 1.930 s | 1.382 s | 1.03 → 1.44 | 1.969 s → 1.415 s | 270.42 → 378.37 |
| 4 | 12/12 / 12/12 | 5.611 s | 2.299 s | 0.73 → 1.74 | 5.612 s → 2.253 s | 191.58 → 457.17 |
| 8 | 24/24 / 24/24 | 11.241 s | 3.838 s | 0.71 → 2.08 | 11.103 s → 3.705 s | 187.10 → 545.61 |
| 16 | 48/48 / 48/48 | 22.703 s | 7.037 s | 0.71 → 2.29 | 22.252 s → 6.781 s | 185.64 → 600.52 |

Wave time includes client queueing. Correct requests/s uses all wave wall time, including failures, and requires exact visible IDs and normal stops. The comparison measures offered load, not scheduler occupancy.

Portable battery: 18/18 checks passed.

## rtx5000

| Offered | Correct queue / batch | Queue median wave | Batch median wave | Correct requests/s queue → batch | p95 first visible queue → batch | Output tok/s queue → batch |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 3/3 / 3/3 | 1.143 s | 1.124 s | 0.88 → 0.89 | 1.130 s → 1.117 s | 230.83 → 233.99 |
| 2 | 6/6 / 6/6 | 2.509 s | 1.886 s | 0.82 → 1.05 | 2.481 s → 1.961 s | 215.17 → 276.60 |
| 4 | 12/12 / 12/12 | 7.612 s | 3.302 s | 0.53 → 1.23 | 7.843 s → 3.264 s | 137.72 → 322.54 |
| 8 | 24/24 / 24/24 | 16.403 s | 5.451 s | 0.49 → 1.46 | 16.304 s → 5.306 s | 128.93 → 383.89 |
| 16 | 48/48 / 48/48 | 33.351 s | 9.982 s | 0.48 → 1.60 | 33.020 s → 9.726 s | 125.86 → 419.59 |

Wave time includes client queueing. Correct requests/s uses all wave wall time, including failures, and requires exact visible IDs and normal stops. The comparison measures offered load, not scheduler occupancy.

Portable battery: 18/18 checks passed.

## Recommendation

Use batching for this workload on both cards: at 16 offered clients it reduced median wave time by 3.23× on the RTX 5090 and 3.34× on the RTX PRO 5000, with all 48 requests correct under each configuration. With one offered client, latency was effectively unchanged in these three trials. This runs the portable concurrency and battery suites, not the full suite.