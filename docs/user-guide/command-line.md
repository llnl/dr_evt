# Command-Line Options

Complete reference for all DR_EVT command-line options for the `simulator` binary.

## All options

| Group | Option | Purpose |
|---|---|---|
| Input/output | `-i, --infile FILENAME` | Read one job trace. |
| Input/output | `-L, --infile_list FILENAME` | Progressively read the trace files named in a list. |
| Input/output | `-o, --outfile FILENAME` | Write the simulated job schedule. |
| Input/output | `-R, --resource_trace FILENAME` | Write resource history. |
| Input/output | `--redis_uri URI` | Send job and resource output to Redis. |
| Input/output | `--redis_key_prefix PREFIX` | Select the Redis output namespace. |
| Checkpoint | `--checkpoint_file FILENAME` | Write automatic checkpoints to this path. |
| Checkpoint | `--checkpoint_interval_jobs COUNT` | Checkpoint after each count of completed jobs. |
| System | `-n, --total_nodes COUNT` | Set simulated cluster capacity. |
| System | `--capacity_schedule FILENAME` | Apply time-varying capacity change points. |
| System | `--sim_start_time TIME` | Set the global simulation start time as a nonnegative epoch value or ISO timestamp; a positive value warm-starts replay input. |
| System | `--warm_start_wait_queue MODE` | Select `inherit` (default) or legacy `drop` handling for jobs waiting at a replay warm-start boundary. |
| Scheduling | `-b, --backfill_policy POLICY` | Select `easy`, `conservative`, `hybrid`, or `none`. |
| Resources | `--resource_model MODEL` | Select aggregate capacity (default) or exact whole-node placement. |
| Resources | `--placement_order ORDER` | Prefer low (default) or high node IDs. |
| Resources | `--placement_optimizations MODE` | Select `all` (default), `none`, `fast`, `batch`, `scratch`, or `boolean` at construction. |
| Resources | `--placement_coarse_filter` | Enable the optional optimistic coarse filter; default OFF. |
| Scheduling | `--num_max_candidates COUNT` | Cap feasible jobs offered to the experimental custom-EASY selector. |
| Scheduling | `--backfill_queue_depth N` | Limit counted waiting-job examinations during backfill; accounting depends on trigger mode and policy. |
| Scheduling | `--diagnostic_no_reservations` | Diagnostic current-capacity dispatch without future reservations; requires the periodic hybrid/conservative configuration. |
| Diagnostics | `--resource_model_diagnostics` | Select per-simulation resource operation counters at construction (default OFF); print them with simulation statistics. |
| Scheduling | `--per_pass_accounting` | Use event-driven FCFS placement passes with per-pass Q/R counters and guarded reservation-only restarts. |
| Scheduling | `--dispatch_interval SECONDS` | Set aligned FCFS/backfill ticks; optional arrival wakes. |
| Scheduling | `--dispatch_queue_depth COUNT` | Limit the full candidate prefix examined per dispatch wake. |
| Scheduling | `--dispatch_on_events` | Also run fixed periodic dispatch on job arrival batches, preserving timer phase. |
| Scheduling | `--backfill_interval SECONDS` | Run built-in backfill at periodic ticks instead of every event. |
| Scheduling | `--planning_time_resolution SECONDS` | Round projected releases up to a planning grid; actual events remain exact. |
| Scheduling | `--planning_horizon SECONDS` | Limit reservation planning in event-driven and periodic backfill. |
| Scheduling | `--reservation_depth N` | Number of reserved waiting jobs under `hybrid` backfilling. |
| Scheduling | `-p, --priority_policy POLICY` | Select `fcfs`, `fcfs_alt`, `fcfs_conservative`, `fcfs_1s_evt_group`, `sjf`, or `ljf`. |
| Scheduling | `-q, --queue_impl IMPLEMENTATION` | Select the FCFS wait-queue implementation. |
| Scheduling | `-Q, --block_size SIZE` | Set the `block` queue's block size. |
| Storage | `-A, --wait_queue_capacity SIZE` | Set initial wait-queue capacity. |
| Storage | `-G, --wait_queue_overflow POLICY` | Select `abort` or `grow` for wait-queue overflow. |
| Storage | `-K, --job_store_capacity SIZE` | Set initial job-store capacity. |
| Storage | `-W, --job_store_overflow POLICY` | Select `abort` or `grow` for job-store overflow. |
| Storage | `--job_flush_interval RECORDS` | Set the departure count between opportunistic job-output flushes. |
| Storage | `-m, --check_memory_pressure FRACTION` | Guard job-store growth using available memory. |
| Storage | `-H, --resource_history_capacity SIZE` | Set resource-history capacity. |
| Trace | `--trace_type TYPE` | Select the record model: `standard`, `pcon`, or `swf`. |
| Trace | `-f, --trace_format FORMAT` | Select the input trace schema. |
| Trace | `--cores_per_node N` | SWF only: processors per node when converting processor counts to nodes. |
| Trace | `-T, --timestamp_format FORMAT` | Set the retained timestamp-format compatibility value; input is auto-detected and output remains numeric. |
| Trace | `-z, --timezone TIMEZONE` | Interpret calendar timestamps that omit an explicit offset. |
| Trace | `-M, --msec_output` | Preserve millisecond precision in output timestamps. |
| Runtime | `-r, --run_time_mode MODE` | Select how actual execution lengths are determined. |
| Runtime | `-D, --run_time_distribution TYPE` | Select the sampled runtime distribution. |
| Runtime | `-S, --run_time_scale FACTOR` | Scale sampled job runtimes. |
| Runtime | `-V, --run_time_stddev FACTOR` | Set sampled runtime variation. |
| Runtime | `--node_release_delay SECONDS` | Keep an ended job's nodes unavailable before reuse. |
| Runtime | `--node_release_delay_model MODEL` | Select `constant`, `exponential`, or `uniform` per-node cleanup. |
| Runtime | `--node_release_delay_spread SECONDS` | Set the half-width of `uniform` per-node cleanup. |
| Limits | `-j, --max_jobs COUNT` | Limit the number of simulated jobs. |
| Limits | `-t, --max_time TIME` | Stop after processing events through this simulation timestamp. |
| Other | `-s, --seed VALUE` | Set the random-number seed. |
| Other | `-c, --config CONFIGFILE` | Load a Protobuf text configuration. |
| Other | `-v, --verbose` | Enable verbose output. |
| Other | `-h, --help` | Print command-line help. |

The sections below define accepted values, defaults, and interactions.

For how the scheduling controls (`--backfill_policy`, queue and reservation
depths, interval, planning resolution, priority, and node-release delay) map
to production-scheduler behavior, see [Scheduling Loops and DR_EVT
Configurations](SCHEDULER_LOOPS.md). Remaining differences are listed
in [Realism and Known Gaps](REALISM_AND_GAPS.md).

`DR_EVT_LEGACY_RESERVATION_BARRIER` is a CMake build option used by the
[LSF strict-admission illustration](SCHEDULER_LOOPS.md#lsf-scheduling-sessions-with-a-minimum-interval).
It is not a CLI option or Protobuf field.

## Basic Usage

```bash
${CMAKE_INSTALL_PREFIX}/bin/simulator INPUT_FILE [OPTIONS]
```

`INPUT_FILE` (the input job trace, in CSV format) can also be given via
`-i, --infile FILENAME` instead of as the first positional argument. Give it
one way or the other; supplying both is an error.

## Input/Output Options

### `-i, --infile FILENAME`
Input job trace file. Can also be specified as the first positional argument.

**Example:**
```bash
${CMAKE_INSTALL_PREFIX}/bin/simulator --infile traces/jobs.csv
```

### `-L, --infile_list FILENAME`
Path to a file listing multiple trace files, one per line - progressive
loading: each is loaded in turn as the simulation reaches it, so
`--job_store_capacity` can actually bound memory (`--infile`/single-file
mode always grows to fit the whole trace regardless of that setting).
Mutually exclusive with `--infile`/the positional trace-file argument -
do not provide both.

**Requirements:** files must already be sorted by `submit_time`, both
within each file and across the sequence (each file's earliest
`submit_time` must be `>=` the previous file's latest).

**Example:**
```bash
${CMAKE_INSTALL_PREFIX}/bin/simulator --infile_list traces/file_list.txt --job_store_capacity 1000
```
where `traces/file_list.txt` contains, one path per line:
```
traces/part1.csv
traces/part2.csv
traces/part3.csv
```

See [`docs/dev/OUTPUT_TRACE_BUFFERS.md`](../dev/OUTPUT_TRACE_BUFFERS.md) for the full design.

### `-o, --outfile FILENAME`
Output file for simulated job trace.

**Default:** `<input stem>.out` in the current directory (e.g., `jobs.csv` ->
`jobs.out`). An input that already ends in `.out` requires an explicit `-o`.

**Example:**
```bash
${CMAKE_INSTALL_PREFIX}/bin/simulator traces/jobs.csv --outfile output/result.csv
```

### `--redis_uri URI` and `--redis_key_prefix PREFIX`

Write the simulated-job schedule and resource history to Redis instead of
opening `--outfile` or `--resource_trace`. Both options must be specified, and
DR_EVT must be built with
`-DDR_EVT_WITH_REDIS=ON`.

```bash
${CMAKE_INSTALL_PREFIX}/bin/simulator traces/jobs.csv \
    --redis_uri redis://127.0.0.1:6379 \
    --redis_key_prefix dr_evt:run42
```

The key prefix identifies both complete CSV values, per-job hashes, and sorted
search indexes. See [Redis Output](redis-output.md) for installation, server
startup, key layout, and query commands.

### `-R, --resource_trace FILENAME`
Write resource usage trace to file.

When Redis output is enabled, the resource trace is stored at
`<redis_key_prefix>:resources:csv` instead and `FILENAME` is not opened.

The generated schemas are defined in [Output Trace Files](output-traces.md).

**Example:**
```bash
${CMAKE_INSTALL_PREFIX}/bin/simulator traces/jobs.csv \
    --outfile results/jobs.csv \
    --resource_trace results/resources.csv
```

**Default:** If not specified, resource trace is written next to the job
output: a trailing `.csv` in the outfile name is replaced by `_resources.csv`,
otherwise `_resources.csv` is appended (e.g., `results.csv` ->
`results_resources.csv`, `jobs.out` -> `jobs.out_resources.csv`). With Redis
output enabled it goes to `<redis_key_prefix>:resources:csv` instead.

## System Configuration

### `-n, --total_nodes COUNT`
Total number of nodes in the simulated cluster.

**Default:** 795, a historical Lassen value. For SWF input the default is
the header's `MaxNodes` when present; a note on stderr says which was used.

**Example:**
```bash
${CMAKE_INSTALL_PREFIX}/bin/simulator traces/jobs.csv --total_nodes 100
```

### `--capacity_schedule FILENAME`

Apply a CSV of capacity change points during simulation. See
[Maintenance, Capacity Changes, and Warm Starts](maintenance-and-warm-start.md)
for the schema, semantics, detection tool, and initialization workflow.

`--total_nodes` remains the physical maximum and the oversized-job rejection
threshold. Oversized input jobs are dropped during loading and reported with
their source row, submit time, requested nodes, and limit. Scheduled values may
range from zero through that maximum. A job
that exceeds only the current scheduled capacity waits for a later increase;
it is not rejected. Reductions do not preempt running jobs, and a zero value
pauses all new starts for this workload. A schedule row at time zero replaces
the initial available capacity immediately. Reservations and backfill windows
take the scheduled changes ahead into account.

### `--sim_start_time TIME`

Set the global simulation start time to `TIME`. It accepts the same timestamp
forms as trace columns: nonnegative Unix epoch seconds (including fractional
seconds) or a calendar timestamp such as `2024-01-01T00:00:10`. Calendar
values without an embedded UTC offset use `--timezone`. This parsing is
independent of `--timestamp_format`, and option order does not matter.

This global boundary is distinct from each replay job's historical
`begin_time` and from job start times written to output. A positive value
enables the recommended replay-based warm start for replay-format input: jobs
with `begin_time < TIME` bypass the wait queue and seed live occupancy. They retain
their historical departures, but are omitted from job output and job
statistics. Jobs beginning at or after the boundary are rescheduled normally.
Jobs submitted before `TIME` but still waiting are inherited by default; they
retain their original submit timestamps. Zero preserves traditional full
replay.

Only the warm stage tests for historical jobs. After its last departure, the
simulator switches to the ordinary event loop, so the steady-state path has no
per-job warm-start condition. Resource output begins with a baseline at
`TIME`; earlier samples and resource-area accounting are discarded.

This mode is currently incompatible with `--infile_list`.

### `--warm_start_wait_queue {inherit|drop}`

Select how replay-based warm start handles jobs submitted before the boundary
that have not yet started. `inherit` is the default: it reconstructs their
waiting-queue order at the boundary, preserves their original submit times in
output, and includes pre-boundary wait in their wait statistics. `drop`
retains the legacy behavior of omitting those jobs.

## Scheduling Policies

### `-b, --backfill_policy POLICY`
Backfilling algorithm to use.

**Options:**
- `easy` - EASY backfilling (default): protect the queue head's projected start.
- `hybrid` - Protect up to `--reservation_depth N` waiting jobs; N must be
  positive. Requires `fcfs` or `fcfs_conservative` ordering.
- `conservative` - Conservative backfilling. Pair with
  `--priority_policy fcfs_conservative` for the full FCFS
  conservative-reservation implementation.
- `none` - Pure FCFS (no backfilling)

**Default:** `easy`

**Example:**
```bash
${CMAKE_INSTALL_PREFIX}/bin/simulator traces/jobs.csv --backfill_policy conservative
```

### `--num_max_candidates COUNT`

Maximum number of feasible jobs offered to the callback-driven experimental
custom-EASY scheduler in one selection decision. The scheduler scans its
eligible queue, performs resource and reservation-window feasibility checks,
then offers at most `COUNT` feasible jobs to the callback. It does not limit
how many waiting jobs are scanned; `--backfill_queue_depth` does that, before
the feasibility checks. `COUNT` must be greater than zero.

This setting has no effect on the built-in `easy`, `hybrid`, or
`conservative` schedulers.

**Default:** `1`

### `--backfill_queue_depth N`

With `--per_pass_accounting` or `--priority_policy fcfs_1s_evt_group`, Q
counts the entire placement pass: immediate starts, future reservations, and failed allocation-only
tests. Q/R reset per pass, and reservation-only passes can repeat with a
tentative termination guard. See
[per-pass placement accounting](SCHEDULER_LOOPS.md#per-pass-placement-accounting)
for the rules and supported option combinations. The following describes
the default accounting when neither placement-pass mode is selected. The
Slurm license-off diagnostic ignores Q entirely.

Maximum number of eligible waiting jobs, including the blocked FCFS head, that
a scheduler examines in one scheduling pass. It applies to `easy`,
`conservative`, and `hybrid` backfilling, to FCFS, SJF, and LJF ordering, to
every queue implementation, and to the experimental custom-EASY selector.
Jobs beyond that prefix are not tested for backfill in that pass. `0` leaves
the scan unlimited. This is a pre-feasibility queue scan limit: a job counts
toward the depth even when it cannot fit or would delay a protected
reservation. In event-driven mode under `easy` only the head holds a
reservation, so only the head is exempted by `--planning_horizon`; every other
job examined counts.

With `--backfill_interval`, a tick's evaluation is one cycle. Periodic hybrid
and conservative share their count across calls at the tick and count
out-of-horizon jobs. Periodic EASY performs one scan at the tick and exempts
an out-of-horizon head; other examined candidates count. FCFS head dispatch
between ticks stays event-driven and does not consume this examination count.

Without `--backfill_interval`, the simulator repeats scheduler passes at one
simulation timestamp until nothing more starts. Conservative and hybrid
backfill share their count across those passes and reset it when time
advances; a job beyond `--planning_horizon` does not use a slot. EASY, SJF, LJF,
and the custom selector start the count again in each pass, so at one timestamp
they can examine more jobs than the depth.

`--backfill_queue_depth` controls how much of the queue a scheduler
considers; `--num_max_candidates` controls how many already-feasible jobs the
custom-EASY callback can choose from. They are separate options acting at
different stages: in the custom-EASY selector the depth bounds the scan first,
then the candidate cap applies to the feasible jobs found. This is
independent of `--reservation_depth`, which limits only the earlier jobs whose
reservations must be protected.

Production counter differences are in
[Backfill evaluation accounting](REALISM_AND_GAPS.md#backfill-evaluation-accounting).

**Default:** `0` (unlimited)

### `--per_pass_accounting`

Select the Flux-style event-driven circular FCFS placement loop. Each pass
starts at the queue head with fresh examination and reservation counts Q/R.
Immediate starts, successful reservations, and failed start-only tests after
R is filled count toward `--backfill_queue_depth`. Jobs with no feasible
start or reservation are skipped without consuming Q or R until a state
event permits reconsideration. Guarded retries can run at the same simulation
timestamp; see [Per-pass Placement Accounting](SCHEDULER_LOOPS.md#per-pass-placement-accounting).

Requires `--queue_impl circular` or `deque`, `fcfs` or `fcfs_conservative`
ordering, both intervals and `--dispatch_queue_depth` at zero, no `--dispatch_on_events`
or `--diagnostic_no_reservations`, and an unlimited planning horizon (omit
`--planning_horizon`). Supports `none`, `easy`, `hybrid`, and `conservative`;
hybrid requires positive `--reservation_depth`. Use `--backfill_queue_depth`
for the entire placement-pass limit, including ordinary starts.

```bash
simulator jobs.csv --queue_impl circular --priority_policy fcfs \
  --backfill_policy hybrid --reservation_depth 32 \
  --backfill_queue_depth 64 --per_pass_accounting \
  --planning_time_resolution 1
```

This loop uses resource-time protection independently of the
`DR_EVT_LEGACY_RESERVATION_BARRIER` build option.

**Default:** off

### `--dispatch_interval SECONDS` and `--dispatch_queue_depth COUNT`

Use `--dispatch_interval` to run FCFS and backfill together only at fixed
periodic ticks when `--dispatch_on_events` is absent. Arrivals, completions, node releases, and capacity changes
update state at their exact times; they do not launch jobs between ticks.
At a tick, process all same-time events first, then examine the waiting queue
once. A later tick tries again even without a new state event.

Ticks are anchored to the simulation clock when the loop is initialized
(normally 0, or the warm-start boundary), with the first tick one interval
later. Idle periods skip unused ticks while preserving the cadence. For a
5-second interval anchored at 0, an arrival at 2.3 starts no earlier than 5;
a completion at 7 makes nodes available immediately, but the next dispatch
is at 10. A fitting arrival exactly at 10 may start at 10.

`--dispatch_queue_depth` limits the full eligible candidate prefix at each
tick. Immediate FCFS starts, blocked jobs, and candidates beyond the planning
horizon all count. Removed entries do not count. Zero means unlimited. The
next tick starts from the current queue head, with a fresh limit. Reservation
depth separately controls how many examined waiting jobs receive protection;
EASY protects one, hybrid uses `--reservation_depth`, and conservative protects
all planned earlier waiting jobs in the examined prefix.

With fixed periodic dispatch, `--backfill_policy easy` uses the hybrid implementation
with reservation depth fixed at 1, equivalent to `--backfill_policy hybrid
--reservation_depth 1`. No explicit reservation-depth option is needed for
`easy`; another supplied depth does not change its one-job protection.
Event-driven and separate periodic-backfill modes retain their dedicated EASY
implementations.

Requires `--resource_model capacity` (the default), a circular or deque queue,
and `fcfs` or `fcfs_conservative` ordering; placement rejects these options.
Supports `none`, `easy`, `hybrid`, and `conservative` backfill policies. A positive
`--dispatch_interval` cannot be combined with a positive `--backfill_interval`
or a nonzero `--backfill_queue_depth`; use `--dispatch_queue_depth` for the
combined FCFS/backfill cycle. A nonzero dispatch queue depth requires a positive dispatch
interval. Custom selectors are unsupported. Interval zero preserves existing
scheduling behavior.

```bash
simulator jobs.csv --total_nodes 4 --queue_impl circular \
    --dispatch_interval 5 --dispatch_queue_depth 2 \
    --backfill_policy hybrid --reservation_depth 1
```

The cheap pending-job status projection does not include this cadence or
candidate limit; exact lookahead follows the live loop. See
[Scheduling Predictions](../dev/SCHEDULING_PREDICTIONS.md).

Policy combinations and timing assumptions are in
[Scheduling Loops](SCHEDULER_LOOPS.md#supported-policy-combinations)
and [Trigger and evaluation scope](REALISM_AND_GAPS.md#trigger-and-evaluation-scope).

### `--dispatch_on_events`

Adds arrival notifications to fixed periodic dispatch. Requires a positive
`--dispatch_interval`; default is off. At a job-arrival batch, apply all
same-time state events, then run one full FCFS/reservation/backfill pass with
a fresh `--dispatch_queue_depth` prefix. An arrival coinciding with a timer
tick shares one pass. The notification does not shift the timer: an arrival
at 7 may start at 7 while the next 5-second tick remains at 10.

Completions, cleanup releases, and capacity changes update state immediately
but wait for the next tick unless an arrival occurs at the same time. Repeated
[`advance_to`][cpp-simulation-advance-to] calls without new arrivals do not request extra passes. A new
streaming arrival batch at the current time can request a fresh pass; appending
future jobs does not notify until their arrival time.

For combinations with conservative backfill and a candidate limit, see
[Scheduling Loops](SCHEDULER_LOOPS.md#supported-policy-combinations).
Notification and simultaneous-wake differences are in
[Trigger and evaluation scope](REALISM_AND_GAPS.md#trigger-and-evaluation-scope).

### `--diagnostic_no_reservations`

Select the diagnostic reference for the Slurm adapter with `bf_licenses=off`.
At each event or periodic tick, scan eligible jobs in FCFS order and start
any that fit the currently free capacity, continuing past jobs that cannot
fit. No future capacity is reserved, so a later job may delay an earlier job.

This opt-in template specialization requires circular FCFS ordering,
`--dispatch_interval 0`, a positive `--backfill_interval`, and hybrid backfill
with positive reservation depth, or conservative backfill. It cannot be
combined with `--per_pass_accounting`, `--dispatch_on_events`, or a dispatch
queue-depth limit. Reservation depth, backfill queue depth, planning horizon,
and time resolution do not constrain the diagnostic scan because it builds
no future plan. Existing scheduler loops retain their behavior and gain no
per-job mode check.

For Slurm with license planning enabled, leave this diagnostic off and use
protected periodic backfill. The recorded validation uses
`--backfill_interval 30`, `--backfill_policy hybrid`,
`--reservation_depth 32`, `--backfill_queue_depth 64`,
`--planning_horizon 259200`, and `--planning_time_resolution 1`, with circular
FCFS ordering and `--dispatch_interval 0`. DR_EVT has no separate license-on
switch; see [Slurm Validation](SLURM_VALIDATION.md).

**Default:** off

### `--backfill_interval SECONDS`

Uses periodic EASY, conservative, or hybrid backfill while retaining
event-driven FCFS dispatch. This separates the dispatch and backfill triggers
and uses the opt-in circular scheduler; it requires an enabled
`--backfill_policy` and `--queue_impl circular` or `deque`. `0` retains the default
event-driven backfill behavior. An initially empty streaming simulation starts
its cadence when work first exists; ordinary batch runs normally establish it
at time 0, and warm starts establish it at the `--sim_start_time` boundary.
Once established, the cadence is retained whether or not a job is waiting; a
tick that passes while nothing waits does nothing. Progressive loading
(`--infile_list`) keeps the cadence across file boundaries.

**Default:** `0` (disabled)

### `--planning_time_resolution SECONDS`

Rounds projected scheduler release timestamps up to this grid after their
start time is known. It affects projected releases, reservations, and backfill
feasibility checks. The
simulation clock and the job's actual execution duration are unchanged. The
estimate is supplied to every scheduler, but pure FCFS dispatch does not use
it to decide whether a job can start immediately. For example, `60` uses
a one-minute grid for projected releases and reservation planning. Leave
it at `0` for exact floating-point planning.

**Default:** `0` (exact planning)

### `--planning_horizon SECONDS`

Limits how far ahead the scheduler creates or protects reservations.
A projected reservation whose start is more than `SECONDS` after the current
planning time is treated as out of horizon: it does not block a backfill job
and uses no hybrid reservation-depth slot. It keeps its queue position and is
re-evaluated on the next scheduling pass, so newly released resources or a
scheduled capacity change can bring its reservation into the horizon. This
applies to both event-driven and periodic scheduling. Whether such a job uses
a `--backfill_queue_depth` slot depends on mode and policy. Hybrid/conservative
count it in periodic mode and exempt it in event-driven mode. EASY exempts
an out-of-horizon head in both modes; its other examined candidates count.
See [Backfill evaluation accounting](REALISM_AND_GAPS.md#backfill-evaluation-accounting)
for the remaining differences from production counters.

`--per_pass_accounting` and `fcfs_1s_evt_group` require an unlimited horizon;
omit this option for those modes. The license-off diagnostic ignores it.

**Default:** unlimited (the largest [`tdiff_t`][cpp-tdiff-t] value)

### `--reservation_depth N`

Number of waiting jobs, in queue order, that hold reservations under
`--backfill_policy hybrid`. A job deeper in the queue may start only if it
fits now and delays none of those `N`; it holds no reservation of its own.
`N` must be positive with `hybrid` and is ignored by the other policies.
`1` gives head protection; a depth covering all eligible waiting jobs gives
conservative protection. EASY and hybrid can still differ in finite-Q accounting;
see [Backfill evaluation accounting](REALISM_AND_GAPS.md#backfill-evaluation-accounting).
Hybrid and conservative use the hybrid FCFS schedulers with either `fcfs` or
`fcfs_conservative` ordering; hybrid is rejected with `sjf` or `ljf`.

**Default:** `0`

The command-line and prototext parsers store this value in [`Sim_Params`][cpp-sim-params]. The
cost and selection callbacks themselves are installed when constructing the
custom scheduler through the C++ or Python API; they cannot be encoded
in a command-line argument or prototext file.

### `--cap_backfill_power` and `--cap_fcfs_power`

These independent, disabled-by-default flags configure hard EASYPower
admission. `--cap_backfill_power` filters resource-feasible backfill candidates
whose predicted addition would put total running power above `P_max`.
`--cap_fcfs_power` applies the same check to each resource-feasible FCFS-prefix
job. The standard schedulers retain these values in `Sim_Params` but do not use
them; they take effect when constructing `EASYPowerScheduler`. Independently
of these combined-power flags, EASYPower drops an input job during loading when
that job's `maxpcon` exceeds `P_max`, and prints its source row, submit time,
node count, `maxpcon`, and limit.

### `-p, --priority_policy POLICY`
Job priority/ordering policy.

**Options:**
- `fcfs` - First Come First Served (default)
- `fcfs_alt` - Alternative FCFS implementation for differential testing
- `fcfs_conservative` - FCFS ordering with the hybrid/conservative scheduler
  when those protection policies are selected; supports circular and deque
  queues. Protection is selected by `--backfill_policy`.
- `fcfs_1s_evt_group` - Event-driven FCFS with one-second forecast event grouping,
  reproducing the tested OpenPBS 23.06 rule.
  Requires a circular or deque queue, zero dispatch/backfill intervals, and
  unlimited planning horizon. It checks predicted capacity after an inclusive one-second
  group of future events while preserving actual event timestamps. See the
  [historical forecast comparison](OPENPBS_FCFS_HISTORY.md).
  Supports `easy`, `hybrid`, `conservative`, and `none`; hybrid needs positive
  `--reservation_depth`. `--backfill_queue_depth` counts the whole placement
  pass, including immediate starts. No `--per_pass_accounting` flag is needed.
  Dispatch queue depth must be zero, and arrival-dispatch notifications and
  the license-off diagnostic cannot be enabled.
- `sjf` - Shortest Job First (by run time estimate)
- `ljf` - Longest Job First (by run time estimate)

**Default:** `fcfs`

**Example:**
```bash
${CMAKE_INSTALL_PREFIX}/bin/simulator traces/jobs.csv --priority_policy sjf
```

For the OpenPBS forecast configuration:

```bash
simulator jobs.csv --queue_impl circular --priority_policy fcfs_1s_evt_group \
  --backfill_policy hybrid --reservation_depth 32 --backfill_queue_depth 0
```

### `-q, --queue_impl IMPLEMENTATION`
Wait queue implementation (FCFS scheduler only).

**Options:**
- `circular` - circular-buffer implementation (default)
- `deque` - `std::deque` implementation; shares the scheduling code with
  `circular`, so it supports every feature `circular` does (periodic backfill,
  fixed periodic dispatch, per-pass accounting, `fcfs_1s_evt_group`, and the
  placement resource model). It is a little slower because indexing a deque
  looks up a chunk first.
- `multimap` - tree-based alternative FCFS implementation (EASY only)
- `block` - block-based implementation (EASY only); configured by
  `--block_size`

**Default:** `circular`

`--wait_queue_capacity` and `--wait_queue_overflow` apply to `circular` only;
a `deque` has no capacity limit and ignores them.

**Note:** This option only affects FCFS scheduler. SJF/LJF always use
`std::multimap` (already efficient for priority-based scheduling). If `deque`,
`block`, or `multimap` is specified with SJF/LJF, a warning is printed and the
default `multimap` is used.

Implementation and benchmark details are in
[Wait Queues](../dev/WAIT_QUEUES.md).

### `-Q, --block_size SIZE`
Block size for the `block` wait-queue implementation. Must be a supported
power of two from `4` through `256`. Only used when `--queue_impl=block`.
See [Block Wait Queue](../dev/BLOCK_WAIT_QUEUE.md) for implementation details.

**Default:** `128`

**Example:**
```bash
${CMAKE_INSTALL_PREFIX}/bin/simulator traces/large_10k_jobs.csv --priority_policy fcfs --queue_impl block --block_size 64
```

### `-A, --wait_queue_capacity SIZE`
Initial capacity of the circular queue. Only used when `--queue_impl circular`.

**Default:** `0`, meaning the size of the job trace - large enough that the
queue can never overflow, since at most one entry is inserted per job in the
trace over the scheduler's lifetime.

A smaller, explicit value trades that guarantee for a smaller initial
allocation; see `--wait_queue_overflow` for what happens if it's exceeded.

**Example:**
```bash
${CMAKE_INSTALL_PREFIX}/bin/simulator traces/jobs.csv --priority_policy fcfs --queue_impl circular --wait_queue_capacity 1000
```

### `-G, --wait_queue_overflow {abort|grow}`
What to do if an insert would exceed `--wait_queue_capacity`. Only used when
`--queue_impl circular`.

**Options:**
- `abort` - end the simulation with a clean error (`std::runtime_error`,
  reported to stderr / to the gRPC client, exit code 1)
- `grow` (default) - reallocate to double the current capacity via
  `boost::circular_buffer::set_capacity()`, which preserves every existing
  entry; the simulation continues normally

**Default:** `grow`

**Example:**
```bash
# Fail fast if the queue ever needs more than the pre-sized capacity
${CMAKE_INSTALL_PREFIX}/bin/simulator traces/jobs.csv --priority_policy fcfs --queue_impl circular \
    --wait_queue_capacity 500 --wait_queue_overflow abort
```

### `-K, --job_store_capacity SIZE`
Initial capacity of the job-record circular buffer. A single-file input is
loaded in full and grows the store if necessary; use progressive loading when
the capacity must bound storage across a larger trace.

**Default:** `0`, meaning the size of the job trace - large enough that the
store can never overflow, since at most one entry is inserted per job.

**Example:**
```bash
${CMAKE_INSTALL_PREFIX}/bin/simulator traces/jobs.csv --job_store_capacity 1000
```

### `-W, --job_store_overflow {abort|grow}`
What to do if an insert would exceed `--job_store_capacity`.

**Options:**
- `abort` - end the simulation with a clean error (`std::runtime_error`,
  reported to stderr / to the gRPC client, exit code 1)
- `grow` (default) - reallocate to a larger capacity, copying every
  existing entry over; the simulation continues normally

**Default:** `grow`

**Example:**
```bash
# Fail fast if the job store ever needs more than the pre-sized capacity
${CMAKE_INSTALL_PREFIX}/bin/simulator traces/jobs.csv \
    --job_store_capacity 500 --job_store_overflow abort
```

### `--job_flush_interval RECORDS`

Write and reclaim the completed contiguous front prefix after this many
additional departures. This batches schedule output and reclamation without
checking and removing a record after every completion. Capacity pressure,
[`Trace::flush_completed_jobs()`][cpp-trace-flush-completed-jobs], and final output are independent flush reasons
and reset the interval.

**Default:** `0`, meaning the current job-store circular-buffer capacity. Thus
the default normally waits until space is needed; set a smaller record count to
spread output I/O through a long streaming run.

Setting the interval to `1` attempts a flush after every processed job
departure. Rows remain in permanent job-ID order, so a later backfilled job
that completes before an earlier job is held until the completed records form
a contiguous prefix. The same rule applies to file and Redis output. See
[Redis Output](redis-output.md) for Redis setup and query examples.

### `-m, --check_memory_pressure FRACTION`
Before growing the job-record store for a progressive file or streaming
batch, refuse the operation if projected peak usage would exceed `FRACTION`
of available system memory. This check is independent of
`--job_store_overflow`.

`FRACTION` must be greater than `0.0` and no greater than `1.0`.

On Linux, available memory comes from `/proc/meminfo`'s `MemAvailable`.
The option is a no-op on other platforms and does not account for a
container's effective cgroup limit.

**Default:** disabled

**Example:**
```bash
${CMAKE_INSTALL_PREFIX}/bin/simulator --infile_list traces/file_list.txt --check_memory_pressure 0.8
```

See [`docs/dev/OUTPUT_TRACE_BUFFERS.md`](../dev/OUTPUT_TRACE_BUFFERS.md) for the exact formula (mirrors the actual grow-doubling logic, not a fixed multiplier) and rationale.

### `-H, --resource_history_capacity SIZE`
Initial capacity of the resource-history circular buffer. When full, its
finalized records are written to `--resource_trace` and the buffer is cleared.

**Default:** `0`, meaning 2x the number of loaded jobs (large enough it
never needs to reclaim purely to make room) - though never less than
4096, since the loaded count may still be tiny (or 0, early in a
streaming session) at the moment the very first sample is recorded.

**Example:**
```bash
${CMAKE_INSTALL_PREFIX}/bin/simulator traces/jobs.csv --resource_trace resources.csv --resource_history_capacity 10000
```

## Trace Format Options

### `--trace_type TYPE`
Select the job/resource data model independently of the input trace format.

**Options:**
- `standard` - Standard DR_EVT job and resource records (default)
- `pcon` - Records carrying `avgpcon`, `minpcon`, and `maxpcon` power values
- `swf` - Standard Workload Format input (Parallel Workloads Archive). Implies
  `--trace_format swf`; see [SWF Format](trace-formats.md#swf-format)

**Default:** `standard`

See [Input Trace Files](trace-formats.md) for required input columns and
[Output Trace Files](output-traces.md) for generated columns.

**Example:**
```bash
${CMAKE_INSTALL_PREFIX}/bin/simulator traces/pcon.csv \
    --trace_type pcon \
    --trace_format simple \
    --timestamp_format epoch
```

### `--cores_per_node N`
SWF input only. Divisor used to convert a record's allocated processors to
the node count the simulator schedules: `num_nodes = ceil(processors / N)`.

**Default:** `0`, meaning derive `N` from the SWF header as
`MaxProcs / MaxNodes` when both are present, else `1`.

**Example:**
```bash
${CMAKE_INSTALL_PREFIX}/bin/simulator traces/CTC-SP2-1996-3.1-cln.swf \
    --trace_type swf --cores_per_node 1 --total_nodes 338
```

The example file is the CTC SP2 log from the
[Parallel Workloads Archive](https://www.cs.huji.ac.il/labs/parallel/workload/l_ctc_sp2/); it is not shipped with the repository.

### `-f, --trace_format FORMAT`
Input trace format.

**Options:**
- `simple` - Simple CSV format (minimal columns)
- `lassen` - Lassen HPC format (many metadata columns)
- `swf` - Standard Workload Format; equivalent to `--trace_type swf`

**Default:** `simple`

See [Input Trace Files](trace-formats.md) for all three schemas.

**Example:**
```bash
${CMAKE_INSTALL_PREFIX}/bin/simulator traces/simple.csv --trace_format simple
```

### `-T, --timestamp_format FORMAT`
Retained timestamp-format compatibility setting. The current trace parser
detects numeric epoch seconds or calendar timestamps from the first data row
of each input file and uses that encoding for the rest of the file, regardless
of this setting. Simulated-job and resource-trace output is
numeric in both settings; `--msec_output` controls its precision.

**Options:**
- `epoch`
- `iso`

**Default:** `epoch`

The option currently validates and retains one of these values for API and
configuration compatibility; it does not enforce the input encoding or
select the output encoding. See [Input Trace Files](trace-formats.md) for
accepted timestamp forms.

**Example:**
```bash
${CMAKE_INSTALL_PREFIX}/bin/simulator traces/jobs.csv --timestamp_format epoch
```

### `-z, --timezone TIMEZONE`
Timezone used to interpret calendar timestamps that do not contain an
embedded UTC offset. It does not affect numeric input or simulator output and
does not depend on `--timestamp_format`.

**Format:** IANA or POSIX timezone value understood by the system `TZ`
implementation (e.g., `"America/Los_Angeles"`, `"UTC"`,
`"America/New_York"`). DR_EVT does not currently validate the name itself.

**Default:** `America/Los_Angeles`

**Example:**
```bash
${CMAKE_INSTALL_PREFIX}/bin/simulator traces/jobs.csv \
    --timezone "America/New_York"
```

Embedded numeric offsets are recognized but currently have a known conversion
limitation when the configured timezone is not UTC. See
[Timezone Support](../dev/design-decisions/TIMEZONE_SUPPORT.md) before using
offset-bearing input.

### `-M, --msec_output`

Write timestamps in the simulated-job and resource traces with millisecond
precision instead of truncating them to integer seconds.

The Protobuf configuration field is `msec_output: true` (default `false`).
Loading a configuration with `msec_output: false`, or with that field omitted,
disables an earlier CLI `--msec_output`; placing `--msec_output` after
`--config` enables it again.

**Default:** Disabled

**Example:**
```bash
${CMAKE_INSTALL_PREFIX}/bin/simulator traces/jobs.csv --msec_output
```

## Simulation Mode Options

### `-r, --run_time_mode MODE`
How to determine the job's actual, observed execution length in simulation mode.

**Options:**
- `actual` - Read the job's finite actual run time from the input trace
  (default); the value must not exceed `time_limit`
- `distribution` - Sample from statistical distribution (realistic with variation)
- `limit` - Jobs run exactly their time_limit (unrealistic, for debugging only)

**Default:** `actual`

**Example:**
```bash
${CMAKE_INSTALL_PREFIX}/bin/simulator traces/jobs.csv --run_time_mode distribution
```

### `-D, --run_time_distribution TYPE`
Statistical distribution for run time sampling (when `--run_time_mode distribution`).

**Options:**
- `normal` - Normal (Gaussian) distribution (default)
- `lognormal` - Log-normal distribution
- `uniform` - Uniform distribution

**Default:** `normal`

**Example:**
```bash
${CMAKE_INSTALL_PREFIX}/bin/simulator traces/jobs.csv \
    --run_time_mode distribution \
    --run_time_distribution lognormal
```

### `-S, --run_time_scale FACTOR`
Scale factor for job run times.

**Range:** > 0.0

**Default:** 1.0 (100% of time_limit)

**Example:** Jobs run 80% of their time_limit on average:
```bash
${CMAKE_INSTALL_PREFIX}/bin/simulator traces/jobs.csv \
    --run_time_mode distribution \
    --run_time_scale 0.8
```

### `-V, --run_time_stddev FACTOR`
Standard deviation for run time distribution.

**Range:** >= 0.0

**Default:** 0.0 (no variation)

**Example:** 10% standard deviation:
```bash
${CMAKE_INSTALL_PREFIX}/bin/simulator traces/jobs.csv \
    --run_time_mode distribution \
    --run_time_scale 0.9 \
    --run_time_stddev 0.1
```

### `--node_release_delay SECONDS`

Keep a job's nodes unavailable for a while after it ends, modeling cleanup,
reboot, or health checks, before another job can start on them. All of a
job's nodes return together once its slowest node is done (block release).

The scheduler does not plan with the delay. A running job's projected release
is its start time plus its time limit, and a backfill candidate is tested on
its own projected end. A reservation made against a job's
limit is therefore optimistic by the cleanup time, and the head starts when
the nodes actually return. Once a job has ended, its nodes are observably in
cleanup and their projected release is the actual sampled release time.

Releasing nodes are neither free nor allocated. With a delay, the resource
trace adds a `releasing_nodes` column (see
[Output Trace Files](output-traces.md)), `free_nodes` excludes releasing
nodes, and cleanup time is not utilization. [`get_nodes_releasing()`][cpp-simulation-get-nodes-releasing] reports
the count in the streaming APIs.

Replayed history is never delayed: recorded start times already include the
real cleanup gaps, so pure replay (`tracer`, or replay-format input without
`--sim_start_time`) releases nodes at the recorded end. In a replay-based warm
start the delay applies to every departure at or after `--sim_start_time`,
including the ends of jobs that were running at the boundary.

**Range:** >= 0.0

**Default:** 0.0 (nodes are reusable at the job's end)

### `--node_release_delay_model MODEL`

How the delay of one job is determined from `--node_release_delay`:

- `constant` (default): every job's nodes return exactly `SECONDS` after it
  ends.
- `exponential`: each node's cleanup time is exponential with mean `SECONDS`.
- `uniform`: each node's cleanup time is uniform on
  `[SECONDS - spread, SECONDS + spread]`, floored at zero.

Under the sampled models the job's delay is the maximum of its nodes' cleanup
times, so it grows with job size. One draw per job end suffices (the maximum
of independent exponential or uniform variables has a closed-form inverse
distribution function). Its expectation is `SECONDS * H(nodes)` (the harmonic
number) for `exponential` and `lo + (hi - lo) * nodes / (nodes + 1)` for
`uniform`; the scheduler does not use it, since planning ignores the delay.
Samples come from a stream seeded from `--seed` independently of run-time
sampling, so enabling the delay does not change sampled job durations.

**Default:** `constant`

### `--node_release_delay_spread SECONDS`

Half-width of the `uniform` per-node cleanup time. Ignored by the other
models. A positive spread with a zero `--node_release_delay` still delays
releases under `uniform`.

**Range:** >= 0.0

**Default:** 0.0

**Example:** 60-second mean cleanup per node, size-dependent job delay:
```bash
${CMAKE_INSTALL_PREFIX}/bin/simulator traces/jobs.csv \
    --node_release_delay 60 \
    --node_release_delay_model exponential
```

## Limit Options

### `-j, --max_jobs COUNT`
Maximum number of jobs to simulate.

**Default:** Unlimited (process all jobs in trace)

**Example:**
```bash
${CMAKE_INSTALL_PREFIX}/bin/simulator traces/jobs.csv --max_jobs 100
```

### `-t, --max_time TIME`
Stop a batch run at the nonnegative numeric simulation timestamp `TIME`.
Events exactly at `TIME` are processed; events after it are not. Jobs still
running or waiting at the boundary remain in that state. The simulated-job
output contains only jobs completed through the boundary.

`TIME` uses the same numeric time coordinate as the trace. It is an absolute
timestamp on that coordinate, not a duration relative to `--sim_start_time`.
When warm start is enabled, `TIME` must therefore be greater than or equal to
`--sim_start_time`.

**Default:** Unlimited (run until all jobs complete)

**Example:**
```bash
${CMAKE_INSTALL_PREFIX}/bin/simulator traces/jobs.csv \
    --timestamp_format epoch --max_time 3600.0
```

### `-s, --seed VALUE`
Random number generator seed for reproducibility.

**Default:** `0` (deterministic)

**Example:**
```bash
${CMAKE_INSTALL_PREFIX}/bin/simulator traces/jobs.csv --seed 42
```

## Configuration File Option

### `-c, --config CONFIGFILE`
Load parameters from a Protobuf `.textproto` configuration file.

**Requires:** Simulator built with `-DDR_EVT_ENABLE_PROTOBUF=ON`

Options are applied in command-line order. When `--config` is encountered,
the config file is loaded at that point; command-line arguments appearing
after `--config` override the corresponding config values.

**Example:**
```bash
${CMAKE_INSTALL_PREFIX}/bin/simulator traces/jobs.csv \
    --config config.textproto \
    --total_nodes 200  # Overrides config file value
```

For the full `.textproto` schema, worked examples (including how to set
`queue_impl`/`wait_queue_capacity`/`wait_queue_overflow`/`job_store_capacity` this way),
and common configuration patterns, see
[Protobuf Configuration](protobuf-config.md).

## Debug Options

### `-v, --verbose`
Enable verbose output for debugging.

**Output includes:**
- Simulation progress
- Scheduling decisions
- Resource usage
- Job state transitions

**Example:**
```bash
${CMAKE_INSTALL_PREFIX}/bin/simulator traces/jobs.csv --verbose
```

### `-h, --help`
Display help message with all options.

```bash
${CMAKE_INSTALL_PREFIX}/bin/simulator --help
```

## See Also

- [User Guide Overview](overview.md) - User guide navigation
- [Input Trace Files](trace-formats.md) - input schemas and mode selection
- [Output Trace Files](output-traces.md) - output schemas and statistics
- [Redis Output](redis-output.md) - installation, server startup, and queries
- [Protobuf Configuration](protobuf-config.md) - Full `.textproto` schema and worked examples
- [Streaming API](../api/STREAMING_API.md) - Programmatic C++ API for online simulation
- [Backfilling Algorithms](../BACKFILLING_ALGORITHMS.md) - EASY and CONSERVATIVE algorithm details
- [Scheduling Loops and DR_EVT Configurations](SCHEDULER_LOOPS.md) - production-scheduler behavior and current option mappings
- [Realism and Known Gaps](REALISM_AND_GAPS.md) - confirmed differences and excluded scope
- [Quick Start](../getting-started/quickstart.md) - Quick reference
- [Testing Guide](../TESTING_GUIDE.md) - Running tests and validation
- [Test Suite](https://github.com/LLNL/dr_evt/blob/main/tests/README.md#build-and-run) - example usage in test scripts
- [Block Queue Implementation](../dev/design-decisions/BLOCK_QUEUE.md) - Performance analysis of `--queue_impl block`
- [Circular Queue Implementation](../dev/design-decisions/CIRCULAR_QUEUE.md) - Performance analysis of `--queue_impl circular`

[cpp-sim-params]: https://dr-evt.readthedocs.io/en/latest/api/cpp/topics/configuration.html#_CPPv4N6dr_evt10Sim_ParamsE
[cpp-simulation-advance-to]: https://dr-evt.readthedocs.io/en/latest/api/cpp/topics/simulator.html#_CPPv4N6dr_evt15BasicSimulation10advance_toE10sim_time_t
[cpp-simulation-get-nodes-releasing]: https://dr-evt.readthedocs.io/en/latest/api/cpp/topics/simulator.html#_CPPv4NK6dr_evt15BasicSimulation19get_nodes_releasingEv
[cpp-tdiff-t]: https://dr-evt.readthedocs.io/en/latest/api/cpp/source/src.html#_CPPv47tdiff_t
[cpp-trace-flush-completed-jobs]: https://dr-evt.readthedocs.io/en/latest/api/cpp/topics/trace-replay.html#_CPPv4N6dr_evt10BasicTrace20flush_completed_jobsE10sim_time_t

### `--resource_model_diagnostics`

Enable resource operation counters for this simulation. Selection happens at
construction; the resource operations use a compile-time observer specialization.
Counters report calls, requested quantities, and failed fits. Fitting and
reservations are observed for per-pass FCFS and the OpenPBS one-second forecast;
committed start, completion, and release accounting is observed for all policies.
Counts can include warm-start setup and exclude standalone forecast queries that
do not use the selected live scheduler. Reading counters does not run planning.

This replaces the removed `DR_EVT_RESOURCE_MODEL_DIAGNOSTICS` CMake option.
See [Resource diagnostics](../dev/RESOURCE_DIAGNOSTICS.md) for API access and
lifetime details.

## Exact whole-node placement

```sh
simulator jobs.csv --resource_model placement --total_nodes 500 \
  --trace_format simple --timestamp_format epoch --run_time_mode limit \
  --priority_policy fcfs --queue_impl circular --backfill_policy hybrid \
  --reservation_depth 32 --backfill_queue_depth 32
```

Allocation and reservation use exact node identities throughout the main
simulation. Nodes become reusable at RELEASE, including configured cleanup
after END. EASY reserves one waiting job; HYBRID reserves up to its depth;
conservative reserves each examined waiting job; `none` stops at a blocked head.
Reservations use half-open intervals and allow a later job to start earlier
when it does not overlap protected node/time intervals. Separate periodic
backfill additionally requires selected nodes to remain free at the requested
endpoint, matching the tested Slurm backfill rule; the reserved and running
intervals remain half-open.

Placement requires FCFS with a circular or deque queue, static capacity, exact
planning times, and simulation input. It supports event-driven scheduling and
separate periodic backfill through `--backfill_interval`. Fixed periodic
dispatch (`--dispatch_interval`, `--dispatch_queue_depth`,
`--dispatch_on_events`), `--per_pass_accounting`, custom schedulers, replay
input/warm start, capacity schedules, and nonzero planning resolution are
unsupported.
Capacity remains the default resource model.

Optimization options select template specializations once at construction:
`fast` uses immediate allocation before lazily creating a timeline, `batch`
seeds running intervals together, `scratch` reuses query-local bitmap storage,
`boolean` checks feasibility without constructing a result, and `all` combines
them. `none` disables all four for comparison. The coarse filter is independent,
OFF by default, and every accepted fit still receives an exact check.

See [Resource Models](../dev/RESOURCE_MODELS.md) for ownership and validation.
