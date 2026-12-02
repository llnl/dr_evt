# Correctness checks and benchmarks

The native Slurm and OpenPBS harnesses run in two modes. A correctness run
records everything needed to compare schedules and node identities. A
benchmark run times scheduling with that validation output turned off. Both
use the same workload and settings, and each report records its `mode`.

| | Correctness (default) | Benchmark (`--benchmark`) |
|---|---|---|
| Purpose | Compare DR_EVT with the native scheduler | Time normal operation |
| Runs needed | One per case | Several per case |
| Native output | Full logs, per-step state, audits, event records | Errors-only logs, final schedule |
| DR_EVT | Capacity: plain simulator; placement: test driver with node snapshots | Plain simulator, schedule only |
| Compared | Start and end times; node IDs for placement | Start and end times |
| Small control cases | Run first (OpenPBS) or separately (Slurm) | Not run |

## What benchmark mode turns off

Native Slurm ([`event_trace.py`](slurm/licenses/event_trace.py)):

- `SlurmctldDebug=error`, with no `DebugFlags=Backfill`.
- `JobCompType=jobcomp/none` instead of the plain-text job completion log.
- Controller state is saved under `/dev/shm`. Slurm always saves its state;
  this keeps the saves out of the disk.
- Each step's state is still read for the settling check and in-memory checks,
  but is not written to `snapshots.jsonl`.

Native OpenPBS ([`compare.py`](openpbs/compare.py) and
[`reference.cpp`](openpbs/reference.cpp)):

- The emulated scheduler object sets `log_events` to errors only, as an
  administrator would with `qmgr -c "set sched log_events = 1"`.
- No event CSV of starts, completions, and forecasts.
- No live allocation-overlap check in the emulated server; `compare.py` audits
  the final schedule after timing.
- The small control cases are skipped.

Neither run uses a database: the OpenPBS harness emulates `pbs_server`, and
the Slurm harness runs no `slurmdbd`.

DR_EVT runs after the native scheduler has stopped, timed separately, as the
plain `simulator` with the native case's settings. Placement uses the
simulator's placement mode with the test driver's settings
(`--resource_model placement --placement_order low`, without the capacity-only
planning and per-pass options), not the test driver. It writes only its
schedule; the resource trace goes to the null device. The command is saved as
`dr_evt-benchmark-command.json` in the case folder.

## Run

Run correctness once per case as described in each harness README. For
benchmarks, repeat each case into its own folder. In the server image, after
the harness setup:

```bash
for i in 1 2 3; do for m in capacity placement; do
  python3 $V/slurm/licenses/event_trace.py --benchmark --batch-main-dispatch \
    --resource-model $m --trace "$TRACE" --outdir "/data/slurm-$m-$i"
  python3 $V/openpbs/compare.py --benchmark --native /workspace/openpbs-reference \
    --simulator /opt/dr-evt/bin/simulator --trace "$TRACE" --max-jobs 2000 \
    --priority_policy fcfs_1s_evt_group --resource-model $m --outdir "/data/openpbs-$m-$i"
done; done
```

Benchmark mode needs the updated harness pieces. In the server image, with
the checkout mounted at `/workspace-host`, rebuild them once per container:

```bash
DR_EVT_SOURCE_ROOT=/workspace-host bash $V/slurm/licenses/build_event.sh
DR_EVT_SOURCE_ROOT=/workspace-host bash $V/slurm/licenses/build_state_client.sh
DR_EVT_SOURCE_ROOT=/workspace-host python3 $V/openpbs/link.py \
  /workspace/openpbs-sources/cd7ab5edaf03dcac2f1cb9e2f42d75eb117d468a \
  /workspace/openpbs-builds/cd7ab5edaf03dcac2f1cb9e2f42d75eb117d468a
```

## Summarize

[`performance/time_native_comparison.py`](performance/time_native_comparison.py)
summarizes a results folder without running anything:

```bash
python3 validation/performance/time_native_comparison.py summarize /data
```

For each case it uses benchmark reports when any exist, and correctness
reports otherwise. Each line shows the native time and DR_EVT time with their
sources and the schedule differences. Optional `run OUT --runs N` reruns the
saved DR_EVT commands N times for more DR_EVT samples.

## Provisional results

Each run is a benchmark of the 2,000-job Lassen workload, with one plain
simulator run of DR_EVT per native run.

Speedup is mean native time divided by median DR_EVT time, the same
calculation `summarize` prints. The Dane measurements include 3 runs per case.
Output sizes use decimal MB (1 MB = 1,000,000 bytes); their scope is explained
below.

| Case | Dane speedup (runs) | MacBook speedup (runs) | Dane case-folder size/run | DR_EVT schedule size/run |
|---|---:|---:|---:|---:|
| Slurm capacity | 7,178× (3) | 5,756× (2) | 1.72 MB | 0.117 MB |
| Slurm placement | 1,789× (3) | 2,271× (1) | 1.73 MB | 0.117 MB |
| OpenPBS capacity | 1,509× (3) | 838× (1) | 0.55 MB | 0.117 MB |
| OpenPBS placement | 61× (3) | 41× (1) | 0.72 MB | 0.117 MB |

MacBook native times for reference: Slurm capacity 418 s, Slurm placement
435 s, OpenPBS capacity 222 s, OpenPBS placement 192 s. Slurm capacity differed
from DR_EVT on 0 and 2 jobs in the two MacBook runs.

Every native schedule matched the published native schedule except Slurm
capacity run 1, which differs on the two jobs described below. The OpenPBS
placement run also matched every published vnode list. Earlier correctness runs
on the same MacBook took 312.4 s for OpenPBS capacity and 288.4 s for OpenPBS
placement; benchmark mode was 29% and 33% faster, mostly from dropping the
routine scheduler log and event records.

## Interpreting Slurm results

**Most of the native Slurm time is harness waiting.** At every step, the
harness reads native state every 10 ms until it has settled (see
[virtual time](slurm/VIRTUAL_TIME.md)). That takes at least 40 ms per step. The
MacBook runs had 7,527 capacity steps and 7,312 placement steps, so at least
301 s and 292 s of the native times above, about 70%, were this settling wait
rather than Slurm scheduling. Benchmark mode removes Slurm's validation output
but not this wait, so native Slurm times overstate Slurm's scheduling cost and
Slurm speedups overstate DR_EVT's advantage. OpenPBS has no such wait: its
driver calls the scheduler directly in one process.

**Slurm capacity is not fully reproducible.** After each step is released,
Slurm's main scheduler and its backfill thread can run in either order; the
operating system's thread scheduling decides. For capacity, this changes jobs
560 and 614, which start either at the published time or one backfill interval
(30 s) later, so a run differs from DR_EVT on 0 or 2 jobs. The published
comparison reports the 2-job outcome. All other jobs are identical in every
run. Slurm placement, OpenPBS, and DR_EVT schedules were identical in every
run. Report Slurm capacity differences per run, not as a single fixed number.

## Data produced per run

The reported Dane benchmark case-folder sizes are:

| Case | Case-folder size/run (bytes) | DR_EVT schedule size/run (bytes) |
|---|---:|---:|
| Slurm capacity | 1,715,966–1,715,968 | 117,093 |
| Slurm placement | 1,732,776–1,732,777 | 117,093 |
| OpenPBS capacity | 549,664–549,667 | 117,093 |
| OpenPBS placement | 717,346 | 117,093 |

Case-folder totals include saved inputs, native output, the DR_EVT schedule,
and harness reports and metadata. They are not measurements of native
scheduler output alone. These are logical file sizes, not allocated disk
space as reported by `du -sh`.

DR_EVT writes only its 2,000-job schedule in benchmark mode:
`dr_evt-schedule.csv` for Slurm and `dr_evt.csv` for OpenPBS. Each is exactly
117,093 bytes (0.117093 MB, approximately 114.35 KiB), verified in all five
saved local benchmark runs under `slurm/results/bench-test-20261201/`.
Their `jobs.csv` inputs are byte-identical, and each saved command uses its
native comparison's corresponding simulator settings. The resource trace,
stdout, and stderr are discarded. The size is expected to be the same on
Dane with the same input, configuration, simulator version, and CSV format;
the DR_EVT byte count here was measured from the local artifacts.

Correctness runs produce additional output, chiefly Slurm's per-step state
file (`snapshots.jsonl`), OpenPBS's scheduler log (`native.log`), and, for
placement, the DR_EVT test driver's snapshots (`stdout.jsonl`). The benchmark
sizes above do not describe correctness runs.
