# Native Flux allocation-time precision reproducer

This reproducer runs real `sleep` commands through Flux's `job-exec`, using
Fluxion hybrid backfill on two cores: Q=64, R=32, low-core-ID-first matching.
It uses no Fiction, `libfaketime`, timing patches, or injected processing delay.

Fluxion truncates planning time to whole seconds. An allocation's recorded
start can therefore precede its execution start. Keeping the recorded
expiration can shorten execution time; extending expiration for a late short
job can delay a reservation.

## Run

With Docker and the existing `dr-evt-flux-validation` image and
`dr-evt-flux-validation-build-v4` volume:

```sh
bash validation/flux/run_native_precision.sh \
  validation/flux/results/native-precision-repeat
```

Use a fresh output directory. The wrapper mounts the native build read-only
and runs [native_precision.py](native_precision.py). It needs no private trace.
See [native build setup](README.md#build-and-run-the-checks) if the image and
volume are not already available. The two cases take about 15 seconds in the
tested environment; fractions of a second vary between runs.

The output contains `native-precision.json`, the initial head reservation,
each job's event log and resource allocation (`R`), native source hashes,
Flux version, and broker/run logs. Observations identify timeouts, shortened
start-to-finish intervals, and starts after the initial reservation. The script
checks that `libfaketime` is absent from its process mappings.

## Eight-second backfill

Jobs are submitted in this order. Each task executes the indicated `sleep`.

| Job | Purpose | Cores | Time limit | Sleep |
|---|---|---:|---:|---:|
| 0 | Occupant | 1 | 10 s | 10 s |
| 1 | Earlier release | 1 | 3 s | 2.2 s |
| 2 | Waiting head | 2 | 1 s | 0.1 s |
| 3 | Backfill | 1 | 8 s | 8 s |

The captured resource-module reply reserves job 2 for **10 s**. After job 1
releases a core, job 3 starts at **2.398746 s**. Its allocation records start
**2** and expiration **10**. Eight seconds from its execution start would end
at 10.398746, beyond that expiration.

Job 3 receives a timeout exception and finishes at **10.022257 s**. Its Flux
start-to-finish interval is **7.623511 s**, shorter than its eight-second limit.
Job 2 starts at **10.030569 s**. Flux enforces the rounded expiration, with
some delay for termination and resource release.

## One-second backfill

| Job | Purpose | Cores | Time limit | Sleep |
|---|---|---:|---:|---:|
| 0 | Occupant | 1 | 1 s | 1 s |
| 1 | Earlier release | 1 | 1 s | 0.3 s |
| 2 | Waiting head | 2 | 1 s | 0.1 s |
| 3 | Backfill | 1 | 1 s | 1 s |

Job 2 is explicitly reserved for **1 s**. Job 3 starts at **0.503196 s**,
but its allocation records start **0** and expiration **1**.

Flux's `jobinfo_adjust_expiration` extends the effective execution deadline
when the delay from the recorded allocation start exceeds the configured
percentage of the limit. The default `max-start-delay-percent` is **25**;
this job's delay exceeds 50% of its one-second limit.

Job 3 finishes at **1.516851 s**, and job 2 starts at **1.524439 s**, after
its original reservation. The recorded allocation expiration remains 1;
the execution service adjusts its timer separately.

## Evidence and scope

[native-precision.json](evidence/native-precision.json) saves the measured
example above and a verification through the standalone wrapper. Both runs
show a shortened eight-second job and a delayed head in the one-second case.
Times come from Flux job-manager `start` and `finish` events, relative to each
case's whole-second origin; they are not CPU-time measurements.

The relevant native code is `run_match` in Fluxion's `resource_match.cpp`
and `jobinfo_adjust_expiration` / `jobinfo_set_expiration` in Flux Core's
`job-exec.c`. The latter adjustment is intentional and references
[Flux Core issue 6781](https://github.com/flux-framework/flux-core/issues/6781).

These cases demonstrate effects of integer-second planning and execution
deadlines. They do not show overlapping resource ownership or explain the
Lassen validation's matching improvement. The exact fractional Fiction
trace is a separate experiment.

These traces include fractional command runtimes. They do not test Fiction's
whole-second simulated events or the planning-time modification used for DR_EVT
validation.
