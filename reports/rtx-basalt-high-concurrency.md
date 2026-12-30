# Basalt Glimmer: high-concurrency sweep

Portable repository revision `c93455d3a554cdb1dbbdfcb47e7e62cfb4a26723`. Glimmer NVFP4, int8 KV, 65,536 configured context; short record-ID requests with a 512-token max output. Three waves per point. These are offered client counts on a short-prompt fixture, not long-context or actual scheduler occupancy. Raw responses are not published.

## rtx5090

| Running limit | Offered clients | Correct | Median wave (s) | Correct/s | p95 first answer (s) | Metered output tok/s |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 20 | 8 | 24/24 | 3.755 | 2.126 | 3.639 | 557.77 |
| 20 | 12 | 36/36 | 5.327 | 2.252 | 5.194 | 591.04 |
| 20 | 16 | 48/48 | 6.826 | 2.338 | 6.607 | 613.80 |
| 20 | 20 | 60/60 | 8.643 | 2.311 | 8.370 | 606.73 |
| 20 | 24 | 72/72 | 11.344 | 2.110 | 11.064 | 553.80 |
| 20 | 32 | 96/96 | 22.780 | 1.360 | 24.154 | 356.93 |
| 20 | 40 | 120/120 | 32.334 | 1.238 | 31.615 | 324.76 |
| 20 | 48 | 144/144 | 35.677 | 1.324 | 36.053 | 347.04 |
| 20 | 64 | 192/192 | 54.181 | 1.176 | 53.066 | 308.37 |
| 32 | 8 | 24/24 | 3.866 | 2.066 | 3.742 | 542.05 |
| 32 | 12 | 36/36 | 5.444 | 2.205 | 5.270 | 578.73 |
| 32 | 16 | 48/48 | 6.971 | 2.273 | 6.866 | 596.62 |
| 32 | 20 | 60/60 | 8.820 | 2.268 | 8.528 | 595.37 |
| 32 | 24 | 72/72 | 10.391 | 2.310 | 10.081 | 606.23 |
| 32 | 32 | 96/96 | 13.124 | 2.438 | 12.729 | 639.68 |
| 32 | 40 | 120/120 | 15.988 | 2.502 | 15.521 | 656.63 |
| 32 | 48 | 144/144 | 23.780 | 1.807 | 30.641 | 473.81 |
| 32 | 64 | 192/192 | 46.261 | 1.381 | 45.405 | 362.06 |
| 48 | 8 | 24/24 | 3.883 | 2.062 | 3.770 | 541.13 |
| 48 | 12 | 36/36 | 5.480 | 2.189 | 5.312 | 574.42 |
| 48 | 16 | 48/48 | 6.953 | 2.298 | 6.722 | 603.36 |
| 48 | 20 | 60/60 | 8.816 | 2.266 | 8.526 | 594.83 |
| 48 | 24 | 72/72 | 10.440 | 2.302 | 10.067 | 604.30 |
| 48 | 32 | 96/96 | 13.120 | 2.433 | 12.730 | 638.45 |
| 48 | 40 | 120/120 | 15.942 | 2.511 | 15.351 | 658.79 |
| 48 | 48 | 144/144 | 18.787 | 2.555 | 18.160 | 669.93 |
| 48 | 64 | 192/192 | 24.465 | 2.616 | 23.578 | 685.87 |

- **Highest measured goodput:** 64 offered, running limit 48, 2.616 correct requests/s, p95 first answer 23.578 s. Uncached input: 9900.9 tok/s to the last first streamed token; 7772.2 tok/s over the entire wave.
- **Smallest offered load within 95% of peak:** 40 offered, running limit 48, 2.511 correct requests/s, p95 first answer 15.351 s. Uncached input: 10256.2 tok/s to the last first streamed token; 7454.4 tok/s over the entire wave.

Input rates above use API-metered prompt tokens minus reported cache hits, with median rates across barrier-synchronized waves. The last-first-token boundary includes queueing and overlapping decode; it is not isolated prefill kernel time.

### Prefill and decode

Additional three-wave sample at running limit 48. Medians across waves. Prefill excludes cached prompt tokens; decode includes reasoning where metered.

| Offered clients | Correct | Native prefill/request tok/s | Native decode/request tok/s | Aggregate prefill to last first token | Aggregate decode first-to-last | Aggregate input/output over entire wave |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 3/3 | 16709.8 | 388.1 | 14247.9 | 408.8 | 3505.5 / 309.1 |
| 64 | 192/192 | — | — | — | 700.6 | — / 695.4 |

Native rates are per request, not summed across requests. Aggregate windows use measured client timestamps and can overlap: the prefill window includes queueing, and the decode window can include later requests’ prefill. Whole-wave rates include both phases. A dash means native or client telemetry was unavailable.

## rtx5000

| Running limit | Offered clients | Correct | Median wave (s) | Correct/s | p95 first answer (s) | Metered output tok/s |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 20 | 8 | 24/24 | 5.277 | 1.514 | 5.185 | 397.31 |
| 20 | 12 | 36/36 | 7.432 | 1.610 | 7.315 | 422.50 |
| 20 | 16 | 48/48 | 9.686 | 1.647 | 9.539 | 432.64 |
| 20 | 20 | 60/60 | 12.495 | 1.599 | 12.234 | 419.70 |
| 20 | 24 | 72/72 | 14.839 | 1.607 | 14.632 | 421.89 |
| 20 | 32 | 96/96 | 24.409 | 1.290 | 25.695 | 338.57 |
| 20 | 40 | 120/120 | 46.737 | 0.852 | 46.278 | 223.71 |
| 20 | 48 | 144/144 | 53.201 | 0.890 | 52.364 | 233.31 |
| 20 | 64 | 192/192 | 79.072 | 0.805 | 77.427 | 211.16 |
| 32 | 8 | 24/24 | 5.371 | 1.484 | 5.267 | 389.52 |
| 32 | 12 | 36/36 | 7.762 | 1.546 | 7.591 | 405.67 |
| 32 | 16 | 48/48 | 9.964 | 1.604 | 9.778 | 421.26 |
| 32 | 20 | 60/60 | 12.696 | 1.576 | 12.414 | 413.54 |
| 32 | 24 | 72/72 | 14.956 | 1.604 | 14.619 | 420.93 |
| 32 | 32 | 96/96 | 19.595 | 1.637 | 19.118 | 429.60 |
| 32 | 40 | 120/120 | 23.757 | 1.687 | 23.113 | 442.84 |
| 32 | 48 | 144/144 | 27.757 | 1.725 | 27.202 | 452.42 |
| 32 | 64 | 192/192 | 62.808 | 1.027 | 60.991 | 269.38 |
| 48 | 8 | 24/24 | 5.414 | 1.479 | 5.323 | 388.17 |
| 48 | 12 | 36/36 | 7.709 | 1.554 | 7.571 | 407.78 |
| 48 | 16 | 48/48 | 10.064 | 1.587 | 9.924 | 416.77 |
| 48 | 20 | 60/60 | 12.774 | 1.564 | 12.455 | 410.46 |
| 48 | 24 | 72/72 | 15.141 | 1.590 | 14.744 | 417.30 |
| 48 | 32 | 96/96 | 19.501 | 1.641 | 19.062 | 430.64 |
| 48 | 40 | 120/120 | 23.668 | 1.689 | 23.135 | 443.20 |
| 48 | 48 | 144/144 | 27.771 | 1.727 | 27.131 | 452.72 |
| 48 | 64 | 192/192 | 35.922 | 1.777 | 35.024 | 466.10 |

- **Highest measured goodput:** 64 offered, running limit 48, 1.777 correct requests/s, p95 first answer 35.024 s. Uncached input: 6279.0 tok/s to the last first streamed token; 5293.2 tok/s over the entire wave.
- **Smallest offered load within 95% of peak:** 40 offered, running limit 48, 1.689 correct requests/s, p95 first answer 23.135 s. Uncached input: 6389.7 tok/s to the last first streamed token; 5021.1 tok/s over the entire wave.

Input rates above use API-metered prompt tokens minus reported cache hits, with median rates across barrier-synchronized waves. The last-first-token boundary includes queueing and overlapping decode; it is not isolated prefill kernel time.

### Prefill and decode

Additional three-wave sample at running limit 48. Medians across waves. Prefill excludes cached prompt tokens; decode includes reasoning where metered.

| Offered clients | Correct | Native prefill/request tok/s | Native decode/request tok/s | Aggregate prefill to last first token | Aggregate decode first-to-last | Aggregate input/output over entire wave |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 3/3 | 10748.9 | 294.3 | 9539.1 | 313.7 | 2597.6 / 229.1 |
| 64 | 192/192 | — | — | — | 470.8 | — / 468.1 |

Native rates are per request, not summed across requests. Aggregate windows use measured client timestamps and can overlap: the prefill window includes queueing, and the decode window can include later requests’ prefill. Whole-wave rates include both phases. A dash means native or client telemetry was unavailable.
