# Wait Queues

The FCFS scheduler can use `circular`, `deque`, `multimap`, or `block` wait
queues. The default is **`circular`**. This section collects the implementation
guides, testing instructions, and the evidence behind that default in one
place.

## Default queue and selection

Use the default **`circular`** queue for FCFS workloads unless a workload-specific
benchmark says otherwise:

```bash
${CMAKE_INSTALL_PREFIX}/bin/simulator trace.csv --priority_policy fcfs
```

`deque` is the other primary queue. It and `circular` are two storage choices
for one shared implementation: the FCFS schedulers are templates over the queue
(`CircularWaitQueue` or `DequeWaitQueue` in `src/sim/fcfs_wait_queue.hpp`), so
every scheduling feature and optimization applies to both, and they produce
identical schedules. Choose between them on speed and memory only.

The `block` and `multimap` queues are alternative EASY-only implementations kept
in `src/sim/fcfs-alt-impl/` for comparison, testing, and research.

## Benchmark record

The December 1, 2026 record was collected on LLNL's `dane` system (Intel(R)
Xeon(R) Platinum 8480+ CPUs; 112 cores and 256 GB memory) using
[`tests/test_traces/scale/huge_10000jobs.csv`](https://github.com/LLNL/dr_evt/blob/main/tests/test_traces/scale/huge_10000jobs.csv)
(10,001 jobs), 500 nodes, and
FCFS with EASY backfilling. Values are the mean of 10 end-to-end runs; `±` is
the population standard deviation.

The [captured samples and summary](../_static/wait-queue-benchmark-2026-12-01.json)
retain each run's timing and workload settings; the
[November 12 record](../_static/wait-queue-benchmark-2026-11-12.json) is kept
for comparison. The logs do not record the exact revision, compiler, or build
flags. Times were recorded to 0.001-second precision.

**Benchmark script:** [`tests/benchmark_wait_queues.sh`](../../tests/benchmark_wait_queues.sh)

The timing includes trace parsing, scheduling and backfilling, event handling,
and trace output. It is not an isolated wait-queue microbenchmark. The queue
implementation is the intended variable, but the complete difference cannot be
attributed solely to queue operations.

These measurements characterize this workload and configuration only. Results
can change with the trace's arrival pattern, job sizes and durations, queue
depth, backfill policy, and machine.

For sampled hot-path measurements within the circular FCFS scheduler, see
[Optimization History](performance-analysis/OPTIMIZATION_HISTORY.md). That historical profile complements this
end-to-end queue comparison; the two measurements use different workloads and
should not be compared numerically.

![Mean end-to-end runtime relative to deque; lower is better.](../_static/wait-queue-benchmark.svg)

| Implementation | Time (s) | vs deque | Change | Peak queue | Correctness |
| --- | ---: | ---: | ---: | ---: | --- |
| `deque` | 0.3652 ± 0.0018 | 1.00× | baseline | 8,586 | baseline |
| `multimap` | 4.5341 ± 0.2688 | 12.42× | +1,141.5% | 8,586 | PASS |
| **`circular`** | **0.3220 ± 0.0015** | **0.88×** | **−11.8%** | **8,586** | **PASS** |
| Python reference | 12.4565 ± 0.0331 | 34.11× | +3,310.9% | N/A | PASS |
| `block`-4 | 1.4069 ± 0.0016 | 3.85× | +285.2% | 8,586 | PASS |
| `block`-8 | 1.4579 ± 0.0047 | 3.99× | +299.2% | 8,586 | PASS |
| `block`-16 | 1.5598 ± 0.0017 | 4.27× | +327.1% | 8,586 | PASS |
| `block`-32 | 1.8241 ± 0.0021 | 4.99× | +399.5% | 8,586 | PASS |
| `block`-64 | 2.5811 ± 0.0017 | 7.07× | +606.8% | 8,586 | PASS |
| `block`-128 | 4.2745 ± 0.0026 | 11.70× | +1,070.5% | 8,586 | PASS |
| `block`-256 | 7.2802 ± 0.0227 | 19.93× | +1,893.5% | 8,586 | PASS |

`circular` was fastest overall, and `block`-4 was the fastest block size.
Circular uses 11.8% less time than deque, so the default queue recommendation is
unchanged. Compared with the November 12 means, deque took 3.0% longer and
circular 2.5% less. Multimap's larger deviation comes from two runs at 4.99 s
and 5.13 s; the other eight were 4.37–4.49 s.

The 10 runs produced identical simulated-job output across every measured C++
queue variant, including `multimap`. The Python reference is an end-to-end
baseline. Its CSV schema is normalized before its job order and start/end times
are compared with the C++ `deque` schedule using a `0.001` tolerance.

### Conservative backfill result

Five end-to-end runs on December 1 of `huge_2000jobs.csv` with 500 nodes,
full conservative backfilling (queue depth 2,000), and `run_time_mode=limit`
produced identical C++ schedules and matching Python schedules. This is a
separate workload from the EASY table above. Values are means; `±` is the
population standard deviation.

| Implementation | Time (s) | vs deque | Change | Correctness |
| --- | ---: | ---: | ---: | --- |
| `deque` | 1.1668 ± 0.0026 | 1.00× | baseline | baseline |
| **`circular`** | **1.1544 ± 0.0012** | **0.99×** | **−1.1%** | **PASS** |
| Python hybrid reference | 59.5852 ± 0.0444 | 51.07× | +5,006.7% | PASS |

Compared with November 12, deque took 3.3% less time and circular 0.7% more, so
circular's lead over deque narrowed from 4.9% to 1.1%.

### Hybrid backfill result

Ten end-to-end runs on December 1 of `huge_10000jobs.csv` with 500 nodes,
`run_time_mode=limit`, reservation depth 32, and queue depth 32 produced
matching C++ and Python schedules. Values are means; `±` is the population
standard deviation.

| Implementation | Time (s) | vs deque | Change | Correctness |
| --- | ---: | ---: | ---: | --- |
| `deque` | 0.0920 ± 0.0024 | 1.00× | baseline | baseline |
| **`circular`** | **0.0904 ± 0.0020** | **0.98×** | **−1.7%** | **PASS** |
| Python hybrid reference | 2.9835 ± 0.0056 | 32.43× | +3,142.9% | PASS |

The circular mean is 4.8% above November 12's 0.0863 s; it still uses 1.7%
less time than deque in the same capture. At under 0.1 s, these runs are close
to the logs' 0.001-second precision.

### Periodic hybrid backfill result

Ten end-to-end runs on December 1 of `huge_10000jobs.csv` with 500 nodes,
`run_time_mode=limit`, a 30-second backfill interval, reservation depth 32,
and queue depth 500 measured the periodic circular scheduler alone. There is no
periodic deque variant, so this is not a queue-to-queue speedup comparison.

| Implementation | Time (s) | Correctness |
| --- | ---: | --- |
| `circular` | 0.2981 ± 0.0030 | periodic scheduler only |

This is 4.3% above November 12's 0.2858 s.

Five further runs with the same trace and settings added the Python reference
(`--with-python-reference`). Each run times circular and Python and compares
their schedules.

| Implementation | Time (s) | vs circular | Correctness |
| --- | ---: | ---: | --- |
| `circular` | 0.3042 ± 0.0026 | 1.00× | baseline |
| Python hybrid reference | 134.9766 ± 0.0683 | 443.71× | PASS |

These replace the earlier Python comparison, which used queue depth 32.

Reproduce the current benchmark modes with:

```bash
# EASY and hybrid, using the default trace
tests/benchmark_wait_queues.sh

# EASY only, using the 2,000-job trace
tests/benchmark_wait_queues.sh --backfill-policy easy \
  tests/test_traces/scale/huge_2000jobs.csv

# Hybrid only, with the recorded depth settings
tests/benchmark_wait_queues.sh --backfill-policy hybrid \
  --reservation-depth 32 \
  --backfill-queue-depth 32 \
  tests/test_traces/scale/huge_10000jobs.csv

# Periodic hybrid backfill. This measures the circular C++ scheduler; the
# Python oracle is skipped by default.
tests/benchmark_wait_queues.sh --backfill-policy hybrid \
  --backfill-interval 30 \
  --reservation-depth 32 \
  --backfill-queue-depth 500 \
  tests/test_traces/scale/huge_10000jobs.csv

# Periodic hybrid backfill with the Python oracle on the same trace and
# settings. Each run took about 135 s on dane.
tests/benchmark_wait_queues.sh --backfill-policy hybrid \
  --backfill-interval 30 \
  --reservation-depth 32 \
  --backfill-queue-depth 500 \
  --with-python-reference \
  tests/test_traces/scale/huge_10000jobs.csv

# Periodic conservative benchmark: 30 s, protect planned waiting jobs,
# and examine a 500-job prefix
tests/benchmark_wait_queues.sh --backfill-policy conservative \
  --backfill-interval 30 \
  --backfill-queue-depth 500
```

For every positive `--backfill-interval`, the benchmark skips the Python
reference unless `--with-python-reference` is supplied. On the 10,000-job
trace, the Python reference takes about 135 s per run on dane, against about
0.3 s for circular.

Run the same benchmark with:

```bash
tests/benchmark_wait_queues.sh
```

By default the script runs both comparisons. The EASY comparison tests `deque`,
`multimap`, `circular`, every supported `block` size, and the Python reference.
The hybrid comparison tests the deque and circular implementations plus the
Python oracle at queue and reservation depth 32. Each C++ comparison is
byte-for-byte against its deque baseline; Python schedules use a `0.001` time
tolerance.

To reproduce only the historical EASY table:

```bash
tests/benchmark_wait_queues.sh --backfill-policy easy
```

### Hybrid backfill comparison

Hybrid backfilling protects the first 32 waiting jobs considered in a pass.
The block and multimap queues do not implement this reservation algorithm, so
benchmark the deque and circular C++ implementations plus the Python oracle
separately:

```bash
tests/benchmark_wait_queues.sh --backfill-policy hybrid
```

Pass `--reservation-depth N` or `--backfill-queue-depth N` to model a
deployment-specific setting. Keep the reservation depth no larger than queue
depth: jobs outside the examined prefix cannot be protected. A depth of `1`
protects the head; a depth covering the eligible queue gives conservative
protection. Supported policy combinations are in
[Scheduling Loops](../user-guide/SCHEDULER_LOOPS.md#supported-policy-combinations).

The command byte-compares the C++ deque and circular schedules, then compares
the Python hybrid schedule with deque using a `0.001` time tolerance. It does
not replace the EASY results above; record the hybrid results in a separate
table with the workload, node count, run count, reservation depth, mean, and
standard deviation.

The unit and differential coverage is listed under
[Wait-queue tests](https://github.com/LLNL/dr_evt/blob/main/tests/README.md#wait-queue-tests).

## Queue guides

```{toctree}
:maxdepth: 2

BLOCK_WAIT_QUEUE
OUTPUT_TRACE_BUFFERS
```
