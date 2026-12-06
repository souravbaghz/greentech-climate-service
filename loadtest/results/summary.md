| Run | Concurrency | Requests | p50 ms | p95 ms | p99 ms | Throughput rps | Errors % | Instances | Cold starts |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| local-baseline | 1 | 10 | 7.1 | 11.0 | 12.8 | 127.28 | 0.0 | 1 | 0 |
| local-baseline | 5 | 50 | 29.8 | 35.8 | 38.2 | 163.12 | 0.0 | 1 | 0 |
| local-baseline | 10 | 100 | 43.3 | 55.9 | 1037.2 | 94.86 | 0.0 | 1 | 0 |
| local-baseline | 25 | 250 | 42.4 | 2096.5 | 2316.8 | 100.11 | 0.0 | 1 | 0 |
| local-baseline | 50 | 500 | 42.6 | 2875.1 | 4382.2 | 63.59 | 0.0 | 1 | 0 |
