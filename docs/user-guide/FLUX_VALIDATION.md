# Flux Simulation Validation

Fiction drives simulated arrivals and completions through native Flux schedulers.
FCFS without backfill matches all 2,000 Lassen job starts and completions.
Hybrid backfill with exact placement and modified Lassen durations starts 92%
of jobs within one minute of Fluxion. With capacity counts only, starts differ more; a four-job
example isolates the effect of reservations tied to specific nodes.

## Workload and configuration

| Fiction experiment | Scheduler backend |
|---|---|
| FCFS without backfill | `sched-simple`; Fluxion is unloaded |
| Hybrid backfill | Fluxion |

The comparisons use the first 2,000 jobs from the
[common Lassen workload](SCHEDULER_VALIDATION.md#lassen-workload).
The hybrid placement run modifies durations as described below.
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

The capacity run uses the original durations. Its 2,920 native snapshots pass
capacity and ownership checks.

| Metric, original durations | DR_EVT capacity | Fiction |
|---|---:|---:|
| Mean waiting time | 10.1647 h | 10.5460 h |
| Makespan | 40.2895 h | 40.6922 h |
| Area under resource curve | 81,305,711.274 node-seconds | 81,305,711.274 node-seconds |
| Utilization | 74.1489% | 73.4151% |
| Process runtime | 0.061328 s (median of 5 runs) | 376.8174 s |

The updated placement run gives both simulators the same modified durations:
add `0.00001 * (zero_based_job_id + 1)` seconds, subtracting one second first
where needed to stay within the limit. This cuts 264 jobs; arrivals and limits
stay unchanged. The offsets separate tied completions, allowing DR_EVT to
schedule between them as Fluxion can. Later completion times can still coincide.

| Metric, modified durations | DR_EVT placement | Fiction |
|---|---:|---:|
| Mean waiting time | 10.5418 h | 10.5457 h |
| Makespan | 40.6912 h | 40.6428 h |
| Area under resource curve | 81,304,562.246 node-seconds | 81,304,562.221 node-seconds |
| Utilization | 73.4160% | 73.5033% |
| Process runtime (single run) | 0.6013 s | 387.0241 s |

Job start times compared with Fiction:

| Difference from Fiction | Capacity, original durations | Placement, modified durations |
|---|---:|---:|
| Same start (millisecond output) | 154 jobs | 1,709 jobs (85.45%) |
| Within 1 minute | 235 jobs (11.8%) | 1,840 jobs (92%) |
| Within 10 minutes | 621 jobs (31.1%) | 1,965 jobs (98.25%) |
| Mean absolute difference | 1,546.3 s | 37.7195 s |
| Largest absolute difference | 13,698.8 s | 5,085.612 s |
| Area between resource curves | 2,947,190.112 node-seconds (2.6612%) | 179,001.737 node-seconds (0.1616%) |

The earlier placement run had 1,351 matching starts (67.55%). The updated run
has 358 more. Normal Fiction's clock still advances while Fluxion works, so
processing-time variation can affect reservations. This single comparison
cannot assign all the improvement to offsets. Event-time planning and batch
fencing are disabled, and queue-depth accounting is unchanged. The capacity
and placement columns use different durations, so they do not isolate placement
alone.

All 2,000 jobs completed, and 2,953 native ownership snapshots passed capacity,
ownership, duration, and resource-area audits. Optional reservation snapshots
were skipped after their lookups caused an earlier attempt to time out after
30 minutes. Resource/job CSV audits allow discrepancies only in contiguous
windows of at most one millisecond for adjacent rounding; longer discrepancies
fail. Start equality uses rounded millisecond values. The
[provenance](../_static/scheduler-validation/fluxion-placement/provenance.json)
records the input hashes and audit settings. Single-run process times exclude
installation and copying and do not use the repeated benchmark method above.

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
:alt: Full dr_evt exact-placement and Fiction allocated-node curves for hybrid backfill with reservation depth 32 and queue depth 64, using modified Lassen durations, showing nearly overlapping resource use over simulation time.
:width: 100%

Hybrid backfill with modified Lassen durations: placement resource use nearly overlaps with Fiction.
:::

:::{figure} ../_static/scheduler-validation/fluxion-placement/comparison-metrics.svg
:alt: Waiting-time and utilization comparison for the hybrid placement run, including fiction waiting time minus dr_evt waiting time; most waiting times are identical, with small makespan and utilization differences.
:width: 100%

Hybrid backfill with modified Lassen durations: placement metrics and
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

### Simultaneous completions and Fiction's clock

DR_EVT applies all events at one timestamp before scheduling. Job ends come
first, then node releases, then job starts, with job ID breaking remaining ties.
See [Event loop and scheduling](../dev/JOB_LIFECYCLE.md#event-loop-and-scheduling)
and [DR_EVT's current loop](SCHEDULER_LOOPS.md#dr_evts-current-loop).
Fluxion can schedule between notifications for two jobs that end at the same
instant. It can therefore choose nodes while only the first job's release is
visible, leading to different reservations and later starts.

To test this effect, we changed actual durations by a small job-ID offset:
`duration + 0.00001 * (id % 1000)`. For jobs at their time limit, we first
subtracted one second so the offset kept the duration within the limit. Submit
times and limits stayed unchanged, and both simulators used the same modified
trace. This is a validation experiment, not a simulator option; the offset can
leave ties when IDs repeat modulo 1000 or offsets accumulate through later
starts. Shared completion times must be counted again after each run.

Fractional times still determine when Fiction delivers completion events, even
though Fluxion truncates its planning time to whole seconds. Separating ends
lets DR_EVT schedule between them too. DR_EVT placement retains fractions when
planning, so differences can still arise when a job finishes exactly at a
reservation boundary.

Fiction also lets its virtual clock advance while Fluxion works. Fluxion can
then plan from a later second than the event that triggered scheduling. We
compared normal Fiction with a test-only Fluxion module that plans from the
event's whole-second time. In the tested traces, offsets alone greatly reduced
differences caused by simultaneous completions, but did not remove divergence
associated with clock advance. With both offsets and event-time planning, all
compared waiting-job starts matched at the recorded precision. This result
applies to these controlled Fiction tests; it does not establish identical node
assignments or agreement with real Flux.

### Deterministic validation with original durations

An optional validation mode removes clock advance and intermediate scheduling
between notifications in a same-time batch without changing job durations.
Fiction already groups events by timestamp; the added boundary ensures Fluxion
consumes that batch before scheduling. A test-only resource module uses the
event's whole-second timestamp for planning while the virtual clock continues
to run. The mode checks original durations, active clock instrumentation, and
settled batch boundaries. With the original whole-second traces, every compared
waiting-job start matched; repeat runs check reproducibility.

This deliberately changes normal Fiction's timing behavior to allow comparison
of scheduler policies. It is a modified validation reference, and does not test
real Flux's asynchronous dispatch or the fidelity of normal Fiction's timing.
Extra boundary RPCs, time-file reads, and audit writes can increase runtime;
record its process time separately from normal Fiction. On a four-job
simultaneous-completion control, five sequential pairs measured median process
times of 1.335 s for normal Fiction and 1.747 s for the modified mode, about 31%
additional runtime introduced to allow validation. These timings include
process startup and replay, exclude builds and installation, and were measured
while other trace replays ran. They are not an isolated benchmark or an overhead
estimate for larger workloads. The
[control evidence](https://github.com/LLNL/dr_evt/blob/main/validation/flux/evidence/deterministic-controls.json)
records the repeats and build hashes. Queue-depth accounting,
reservation limits, and node-selection rules remain unchanged.

The mode accepts whole-second arrivals, limits, and durations and verifies that
starts remain on that grid. It rejects fractional inputs; DR_EVT placement does
not currently offer Fluxion's whole-second planning semantics for such traces.
Small queue-depth settings can also expose a native Fluxion reservation-restart
loop that does not become quiescent. The controlled comparisons therefore do
not establish convergence for arbitrary queue and reservation depths. See the
[Fiction harness](https://github.com/LLNL/dr_evt/blob/main/validation/flux/README.md)
for the optional mode and its controls. The published normal-Fiction results
above retain their original reference.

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
[inputs](../_static/scheduler-validation/fluxion-placement/plot-input.json) to a CSV, then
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
