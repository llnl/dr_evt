# Flux Simulation Validation

Fiction drives simulated arrivals and completions through native Flux schedulers.
FCFS without backfill matches all 2,000 Lassen job starts and completions.
Hybrid backfill with exact placement starts 82.5% of the same jobs within one
minute of Fluxion. With capacity counts only, starts differ more; a four-job
example isolates the effect of reservations tied to specific nodes.

## Workload and configuration

| Fiction experiment | Scheduler backend |
|---|---|
| FCFS without backfill | `sched-simple`; Fluxion is unloaded |
| Hybrid backfill | Fluxion |

Both recorded-workload comparisons with Fiction use the
[common 2,000-job Lassen workload](SCHEDULER_VALIDATION.md#lassen-workload).
Each node has one core and jobs allocate whole nodes. The current checked-in
fixture uses absolute Unix arrivals; time limits and actual durations are
unchanged.

Both schedulers use equal priorities, FCFS order, no system latency or node
release delay, and an unlimited planning horizon. Fair share, usage accounting,
preemption, GPUs, and heterogeneous topology are excluded.
The recorded 2,000-job capacity comparisons used aggregate capacity with
`--per_pass_accounting` to select event-driven per-pass accounting: immediate starts and reservations
count toward Q, and Q/R reset each pass. The resource-time reservation rule is
`DR_EVT_LEGACY_RESERVATION_BARRIER=OFF`. The hybrid placement comparison uses
`--resource_model placement` with the default accounting, because placement does
not support `--per_pass_accounting`.

Fiction fires arrivals and completions in simulation-time order. After each
event batch, it waits for scheduler decisions and resulting starts before
advancing time. Starts determine completion events at `start + actual duration`.
The native scheduler owns the waiting queue and resource allocations.
Read-only synchronization and resource-snapshot extensions support this handshake
without changing allocation, scheduling, or backfill rules.

## Results

### FCFS without backfill: identical sched-simple run

Both engines use FCFS without backfill, with Q=64. For `sched-simple`, Q bounds
outstanding allocation requests, rather than jobs examined per pass. It stops
at the first blocked queue head; jobs behind that head cannot start early.
It uses a simple node/core pool and assigns concrete resources at job start.
`sched-simple` estimates future starts in a copied pool without protecting
future nodes in scheduling state.

All **2,000 start and completion times match at millisecond output precision**,
as do the resource curves and waiting metrics. All **2,925 native snapshots**
pass capacity and node-ownership checks.

| Metric | DR_EVT | Fiction |
|---|---:|---:|
| Mean waiting time | 11.4116 h | 11.4116 h |
| Makespan | 41.1710 h | 41.1710 h |
| Area under resource curve | 81,305,711.274 node-seconds | 81,305,711.274 node-seconds |
| Utilization | 72.5613% | 72.5613% |
| Process runtime | 0.020419 s (median of 5 runs) | 145.849 s |

DR_EVT times are medians of five runs in the common Linux Docker environment
on an Apple M3 Max. Timing includes process launch, input, simulation, output,
and exit. Fiction's single recorded timing also includes Flux startup,
synchronization, resource snapshots, and postprocessing. Builds and separate
audits are excluded. The [common timing record](../_static/scheduler-validation/performance/performance.json)
identifies the current DR_EVT build and all repeats.

:::{figure} ../_static/scheduler-validation/sched-simple/resource-curves.svg
:alt: Identical dr_evt and Fiction allocated-node curves for 2000 Lassen jobs under FCFS without backfill, with zero difference at every sampled simulation time.
:width: 100%

FCFS without backfill: identical resource use throughout the run.
:::

:::{figure} ../_static/scheduler-validation/sched-simple/comparison-metrics.svg
:alt: Identical waiting-time summaries and cumulative distributions, utilization, makespan, and resource area for the two FCFS runs; all 2000 waiting-time differences are zero.
:width: 100%

FCFS without backfill: identical waiting-time and utilization metrics.
:::

Thirty smaller comparisons also match at Q=1, Q=2, and Q=64. They cover blocked
heads, simultaneous events, early completions, and mixed queues.

### Hybrid backfill with Fiction

Fiction runs Fluxion's hybrid-backfill scheduler for the same 2,000 Lassen
jobs, with **R=32,Q=64**. Fluxion uses
**`lonodex` (low-node-ID-first)** resource matching and reserves particular
nodes. DR_EVT is compared in both resource models. Capacity mode protects
available node counts over time, without node-specific reservations. Placement
mode (`--resource_model placement --placement_order low`) assigns and reserves
particular nodes, lowest node ID first.

All runs use the same resource area, and all **2,920 native snapshots** pass
capacity and ownership checks.

| Metric | DR_EVT capacity | DR_EVT placement | Fiction |
|---|---:|---:|---:|
| Mean waiting time | 10.1647 h | 10.5442 h | 10.5460 h |
| Makespan | 40.2895 h | 40.6922 h | 40.6922 h |
| Area under resource curve | 81,305,711.274 node-seconds | 81,305,711.274 node-seconds | 81,305,711.274 node-seconds |
| Utilization | 74.1489% | 73.4151% | 73.4151% |
| Process runtime | 0.061328 s (median of 5 runs) | Not measured under the common method | 376.8174 s |

Job start times compared with Fiction:

| Difference from Fiction | DR_EVT capacity | DR_EVT placement |
|---|---:|---:|
| Same start (millisecond output) | 154 jobs | 1,351 jobs |
| Within 1 minute | 235 jobs (11.8%) | 1,650 jobs (82.5%) |
| Within 10 minutes | 621 jobs (31.1%) | 1,956 jobs (97.8%) |
| Mean absolute difference | 1,546.3 s | 61.1 s |
| Largest absolute difference | 13,698.8 s | 8,216.7 s |
| Area between resource curves | 2,947,190.112 node-seconds (2.6612%) | 238,022.042 node-seconds (0.2149%) |

Exact placement therefore accounts for most of the capacity-mode difference in
this workload. The cause of the remaining differences has not been isolated.

The fresh native hybrid timing run reproduced the published schedule and
passed all 2,920 snapshot audits. Its [timing record](../_static/scheduler-validation/performance/native-hybrid.json)
includes the native build, configuration, and verification. DR_EVT used the
same common binary and timing method as the FCFS comparison. These timings
apply to the capacity run.

Utilization is `100 × resource area / (nodes × makespan)` for each run.
The area between curves integrates the absolute allocated-node difference;
its percentage divides by `nodes × shared window duration`. Native ownership
checks separately rule out jobs claiming the same node.

:::{figure} ../_static/scheduler-validation/fluxion-placement/resource-curves.svg
:alt: Full dr_evt exact-placement and Fiction allocated-node curves for hybrid backfill with reservation depth 32 and queue depth 64, showing nearly overlapping resource use over simulation time.
:width: 100%

Hybrid backfill, DR_EVT placement mode: resource use nearly overlaps with Fiction.
:::

:::{figure} ../_static/scheduler-validation/fluxion-placement/comparison-metrics.svg
:alt: Waiting-time and utilization comparison for the hybrid placement run, including fiction waiting time minus dr_evt waiting time; makespan and utilization are equal and most waiting times are identical.
:width: 100%

Hybrid backfill, DR_EVT placement mode: aggregate metrics and the distribution of
waiting-time differences.
:::

:::{figure} ../_static/scheduler-validation/fluxion/resource-curves.svg
:alt: Full dr_evt and Fiction allocated-node curves for hybrid backfill with reservation depth 32 and queue depth 64, showing closely following resource use over simulation time.
:width: 100%

Hybrid backfill, DR_EVT capacity mode: similar resource use with differences in
when nodes are occupied.
:::

:::{figure} ../_static/scheduler-validation/fluxion/comparison-metrics.svg
:alt: Waiting-time and utilization comparison for the hybrid runs, including fiction waiting time minus dr_evt waiting time; Fiction has a longer makespan and lower utilization despite equal resource areas.
:width: 100%

Hybrid backfill, DR_EVT capacity mode: aggregate metrics and the distribution of
waiting-time differences.
:::

## Divergence analysis

### Minimal reproducer for backfill start-time differences

The following reproducer has **four jobs on four nodes total**, one core per
node. Jobs use FCFS order, durations equal time limits, Q=2048, and no horizon
or simulated release delay. The queue cap exceeds the entire workload, so
per-pass resets do not explain this difference.

:::{figure} ../_static/scheduler-validation/four-job-backfill-divergence.png
:alt: Four-job example using low-node-ID-first matching. Fiction reserves nodes 0, 1, and 2 for head job C at 80 seconds, so backfill job D waits until 80; a feasible dr_evt count-based schedule starts D at 70 while preserving C's start at 80.
:width: 100%

Specific-node reservations delay D by 10 seconds while preserving C's start.
:::

With `lonodex`, A occupies nodes 0,1 until 70; B occupies nodes 2,3 until 80.
C protects nodes 0,1,2 for 80–90. At 70 the free nodes 0,1 are both protected,
so Fiction cannot start D there for its 50-second duration. D waits until node
3 becomes available at 80. DR_EVT starts D at 70 while preserving three-node
capacity for C at 80. The lower diagram shows one feasible physical assignment
for that count-based decision; DR_EVT capacity mode does not emit node IDs.

Swapping A and B's equal-time submission order produces matching schedules.
Both low-ID-first and high-ID-first controls are verified under EASY, hybrid
R=32, and conservative backfill. Each matcher has three expected divergences,
three matching swaps, and twelve matching single-job deletion controls.
Four is the smallest verified workload from this reduction.

Matching controls start D at the releasing job's completion. Together, these
controls identify node-reservation placement as this reproducer's cause;
they do not explain every Lassen difference or all RPC-ordering effects.
See the [reproducer details](https://github.com/LLNL/dr_evt/blob/main/validation/flux/DIVERGENCE.md).

## Evidence and reproduction

The [Fiction harness](https://github.com/LLNL/dr_evt/blob/main/validation/flux/README.md)
provides setup, replay commands, audits, and the four-job reproducer.
The recorded revisions are DR_EVT `57c3267`, Fiction `346cbd65`, and Flux Core
`d0309fcf0`. Hybrid backfill also uses Fluxion `9eba598b`. The placement run used
DR_EVT `be25ae4` against the same recorded Fiction schedule.
[Machine-readable evidence](https://github.com/LLNL/dr_evt/tree/main/validation/flux/evidence)
records the runs.

The [common timing folder](../_static/scheduler-validation/performance/README.txt)
contains all six DR_EVT measurement cases, the script, build details, and
Docker environment record. All repeated schedules match the recorded results.

The figure folders contain scripts, inputs, metrics, and provenance:

- Fiction, FCFS without backfill: [plotting script](../_static/scheduler-validation/sched-simple/plot_comparison.py),
  [inputs](../_static/scheduler-validation/sched-simple/plot-input.json),
  [numbers](../_static/scheduler-validation/sched-simple/plot-data.json),
  [summary](../_static/scheduler-validation/sched-simple/plot-summary.csv),
  [provenance](../_static/scheduler-validation/sched-simple/provenance.json).
- Fiction, hybrid backfill, capacity mode: [plotting script](../_static/scheduler-validation/fluxion/plot_comparison.py),
  [inputs](../_static/scheduler-validation/fluxion/plot-input.json),
  [numbers](../_static/scheduler-validation/fluxion/plot-data.json),
  [summary](../_static/scheduler-validation/fluxion/plot-summary.csv),
  [provenance](../_static/scheduler-validation/fluxion/provenance.json).
- Fiction, hybrid backfill, placement mode: [plotting script](../_static/scheduler-validation/fluxion-placement/plot_comparison.py),
  [inputs](../_static/scheduler-validation/fluxion-placement/plot-input.json),
  [numbers](../_static/scheduler-validation/fluxion-placement/plot-data.json),
  [summary](../_static/scheduler-validation/fluxion-placement/plot-summary.csv),
  [provenance](../_static/scheduler-validation/fluxion-placement/provenance.json).

With NumPy and Matplotlib installed, download any complete figure folder and run:

```sh
python3 plot_comparison.py --plot-input plot-input.json
```

To repeat the hybrid placement run, write the jobs saved in the hybrid
[inputs](../_static/scheduler-validation/fluxion/plot-input.json) to a CSV, then
compare its start times with the `reference_schedule` in the same file:

```sh
python3 - <<'EOF'
import json
jobs = json.load(open('plot-input.json'))['entry']['jobs']
with open('jobs.csv', 'w') as out:
    out.write('job_submit_time,num_nodes,time_limit,actual_run_time\n')
    for submit, nodes, limit, duration in jobs:
        out.write(f'{submit},{nodes},{limit},{duration}\n')
EOF
simulator jobs.csv --trace_format simple --timestamp_format epoch \
  --run_time_mode actual --msec_output --total_nodes 756 \
  --priority_policy fcfs --queue_impl circular \
  --resource_model placement --placement_order low \
  --backfill_policy hybrid --reservation_depth 32 --backfill_queue_depth 64 \
  --outfile placement.csv
```

## Integrated exact placement

The main simulator now supports `--resource_model placement` for event-driven
circular FCFS whole-node scheduling. The saved 60-case Fluxion identity oracle
is compared with the actual Simulation event loop, including reservations,
low/high node order, all six optimization modes and both coarse-filter settings.
This is separate from the 2,000-job results above, which compare start times, not
node identities.
See [Resource Models](../dev/RESOURCE_MODELS.md) for supported scope and tests.
