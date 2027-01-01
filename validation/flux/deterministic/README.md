# Deterministic scheduler-policy validation

This optional test mode changes **normal Fiction's timing behavior** to compare
scheduler policies with DR_EVT. It is a modified validation reference. It does
not measure real Flux's asynchronous dispatch or reproduce normal Fiction's
wall-clock-dependent execution. It does not change job durations, queue-depth
accounting, reservation-depth rules, or node selection.

The controlled comparison uses three conditions:

1. A test-only resource module takes planning time from the simulated event's
   whole-second timestamp. The virtual clock still runs during computation, but
   its advance does not change the planning epoch. Clock audits record both
   timestamps, so an inactive patch cannot silently count as a successful test.
   Only the time used for planning changes. Other Flux components can still
   read Fiction's advancing emulated clock, and real-time timeouts still apply.
   This modification does not guarantee that arbitrarily long calculations
   have no effect on the rest of Fiction.
2. Fiction already groups events by simulated time. Before delivery, the hook
   sends `sched.validation-begin`; the patched qmanager holds scheduling while
   Flux processes completions and releases resources. Fiction's jobtap waits
   for expected job states. The extended `sched.quiescent` handshake checks
   with the job manager that releases and allocation requests have reached the
   scheduler, removes the hold, and waits for scheduling to settle.
   `Simulation.quiescent_cb` verifies through `sched.validation-state` that the
   hold was removed. This prevents scheduling between releases in that group.
   The existing `batch_job_starts=true` buffers start acknowledgments separately.
3. The mode requires original whole-second arrivals, durations, and limits.
   The replay checks that resulting starts remain on that grid. Fractional
   inputs fail explicitly: DR_EVT placement retains fractions while Fluxion
   plans in whole seconds. This mode does not add rounded placement planning
   to DR_EVT or modify a trace to conceal that difference.

The extra boundary RPCs, time-file reads, and audit writes can add runtime.
Record process time separately for normal Fiction and this mode; exclude module
builds and installation from both timings. A match obtained with the modified
reference establishes agreement under these controlled timing assumptions,
not agreement with real Flux.

On the four-job simultaneous-completion control, five sequential pairs measured
median process times of **1.335 s for normal Fiction** and **1.747 s for the
modified mode**, about **31% additional runtime**. This overhead is introduced
to allow validation. Timing includes the Fiction process launch, native startup,
replay, output, and exit, but excludes installation and module builds. Private
trace replays ran concurrently, so this is a workload-specific observation in
the common Linux Docker environment, not an isolated benchmark or a prediction
of overhead on larger workloads. The [control evidence](../evidence/deterministic-controls.json)
records all repeats, build hashes, and checks.

## Lassen with original fractional durations

The separate `event-time` option applies the first two timing controls while
preserving Lassen's original fractional durations. It does not add offsets,
cut jobs by one second, or round their runtimes. Fluxion still plans in whole
seconds, while DR_EVT placement keeps fractions; this option therefore does
not promise deterministic agreement.

After building the modules below, run from the repository root:

```sh
bash validation/flux/deterministic/run_lassen.sh lassen-756-01.csv \
  validation/flux/results/lassen-event-time event-time
bash validation/flux/deterministic/run_lassen.sh lassen-756-01.csv \
  validation/flux/results/lassen-original-normal normal
```

Use fresh output directories. The runner also needs `dr_evt_build` with
`/tmp/head_build/simulator` and `libdr_evt.so`. Both modes use 2,000 jobs,
756 whole nodes, placement `low`/`lonodex`, hybrid R=32/Q=64, no release delay,
and native ownership snapshots. Optional reservation snapshots are disabled.
The validator records input hashes, process times, and audit settings. In
event-time mode it also checks module hashes, clock instrumentation, and every
completed batch. Missing instrumentation or an unsettled batch fails the run.

The controlled run matched **1,351/2,000 starts (67.55%)**, with 1,650 within
one minute and 1,956 within ten minutes. It reproduced all schedules from the
original published run. All 2,920 ownership snapshots passed, and 182,319
planning queries used event time. This did not improve on the offset run's
1,709 matching starts, so the existing documentation plots retain the offset
results. The controls leave planning precision and Q/R accounting unchanged.
The normal-Fiction control produced exactly the same schedules. Its process
time was 390.1 s, versus 404.8 s with the controls, about 3.8% additional runtime.
These are single sequential runs with identical inputs and ownership audits,
excluding installation and module builds; they do not establish general overhead.

Pausing scheduling changes normal Fiction's asynchronous behavior. This is a
controlled scheduler comparison, not a performance model of real Flux.
The extra RPCs and clock-file reads can add runtime; the four-job measurements
above demonstrate that cost but do not predict it for Lassen. Small Q values
can also expose the reservation-restart loop described below.

## Focused Fiction tests with unchanged durations

`test_fiction_timing.py` creates a short-job trace and traces with 8 or 32 jobs
ending together. Each runs through Fiction with neither control, planning time
only, completion boundaries only, and both. Input durations, limits, and arrivals
are identical across modes. These are mechanism tests, not Lassen comparisons.

In the short trace, two jobs occupy two nodes. One ends at 0.999 s and the other
at 1 s. A waiting two-node job has a reservation at 1 s. A one-node backfill job
has a one-second limit and an actual runtime of 0.001 s. Fluxion plans in whole
seconds: using the event's second, 0, lets the backfill fit before the reservation.
If processing advances the clock into second 1, the backfill no longer fits.

Across five repeats, without either control the backfill started at 11 s four
times and at 0.999 s once. With planning time fixed, it started at 0.999 s in all
five. Completion boundaries alone and both controls also produced 0.999 s in
all five. The boundary-only result does not isolate a release-grouping effect:
the two completions occur at different times, and the added synchronization
also changes processing time. DR_EVT retains fractional planning time, so the
earlier Fluxion start does not establish improved agreement with DR_EVT.

The captured clock-only run starts job 3 on node 1 at simulated time 0.999 s,
exactly when job 1 finishes there. Node intervals do not overlap in either the
simulated transitions or native run-to-inactive records. Native job 1 becomes
inactive at 0.999661 s; native job 3 starts at 1.0011003 s. However, job 3's
native expiration is 1.000 s, already before that native start. This is a
concrete limitation of applying saved whole-second planning time to a reference
whose system clock continues advancing. Valid resource ownership alone does
not establish correct expiration timestamps or reservation forecasts.

The 8- and 32-job simultaneous-release traces produced identical schedules in
all four modes. They do not demonstrate a benefit from the added boundary.
The separate `test_timing_effects.py` directly verifies native allocation gating,
but does not exercise Fiction delivery.

The original Lassen event-time run recorded 4,052 planning queries whose advancing
clock was one second ahead, out of 182,319 queries. Its schedule still matched the
run without controls. Crossing a second changes a decision only when it changes
whether a job fits; a large job count alone does not ensure that condition.

Run the focused tests after building the timing modules:

```sh
bash validation/flux/deterministic/run.sh fiction-timing deterministic \
  validation/flux/results/fiction-timing
bash validation/flux/deterministic/run.sh fiction-timing-short deterministic \
  validation/flux/results/fiction-timing-short-repeats
bash validation/flux/deterministic/run.sh timing-effects deterministic \
  validation/flux/results/timing-effects
```

Use fresh output directories. The short-only command repeats each mode five
times. The scripts save input traces, raw transitions, clock audits, settled
batch records, and numerical summaries. Diagnostic control selection is optional;
existing event-time and deterministic runs still enable both controls by default.

## Repeated whole-second validation

The `natural-queue-check` trace has 66 jobs on 4,096 nodes, all arriving at 0,
with whole-second runtimes and limits. Job 0 holds one node until 10; job 1
releases the other 4,095 at 1. Job 2 needs all nodes and is reserved for 10.
After 62 other all-node waiting jobs, job 65 needs 4,095 nodes for nine seconds.
It is the 64th waiting job, within Q=64, and fits from 1 to 10. Normal Fiction
submission and scheduling provide the processing work; no delay is injected.

`test_fiction_timing.py` repeats this trace three times with neither control,
saved planning time only, and both controls. The `releases-check` selection
repeats the 8- and 32-job simultaneous-release traces three times with saved
planning time, with and without the scheduling hold.

`summarize_timing_checks.py` verifies identical input traces, whole-second
simulated starts and completions, unchanged runtimes, node counts, exclusive
ownership, planning-time audits, and completed scheduling holds. It compares
starts with three DR_EVT runs and compares starts, finishes, and node assignments
across Fiction repeats. Real execution timestamps and native job IDs are excluded
from that repeat comparison. Its optional `--simulator` argument generates the
DR_EVT runs using placement `low`, Q=64, and R=32.

The saved [repeat evidence](../evidence/fiction-whole-second-checks.json) records
65/66 matching starts in each run without controls and 66/66 in each run with
saved planning time, with or without the scheduling hold. All six modified
logical schedules are identical, including node assignments. Audits record
13,508 planning queries using saved event time, with the system clock ahead
in 12,607. Input, duration, ownership, and settled-hold checks pass.

Both simultaneous-release traces match DR_EVT in all repeats, with identical
logical schedules whether the hold is enabled or disabled. They do not show
that the hold is necessary for reproducibility. The native `boundary` test
separately confirms that resources can be released while scheduling is held,
and waiting jobs allocate after `sched.quiescent` removes the hold.

These results establish repeatability for the tested whole-second traces.
They do not establish it for fractional inputs or arbitrary Q/R settings.

Use fresh output directories and the existing `dr_evt_build` container:

```sh
bash validation/flux/deterministic/run.sh fiction-timing-natural-queue-check deterministic \
  validation/flux/results/whole-second-new
bash validation/flux/deterministic/run.sh fiction-timing-releases-check deterministic \
  validation/flux/results/releases-new
bash validation/flux/deterministic/run.sh boundary deterministic \
  validation/flux/results/handshake-new
docker exec dr_evt_build python3 /src/validation/flux/deterministic/summarize_timing_checks.py \
  /src/validation/flux/results/whole-second-new \
  /src/validation/flux/results/releases-new \
  /src/validation/flux/results/handshake-new \
  /src/validation/flux/results/whole-second-new/checks.json \
  --simulator /tmp/head_build/simulator
```

## Valid whole-second control and fractional admission check

The whole-second trace uses jobs `(arrival, nodes, limit, runtime)`:
`(0,1,10,10)`, `(0,1,3,1)`, `(0,2,10,10)`, `(0,1,9,9)`.
At 1 s, job 1 releases a node; job 0 retains the other until 10 s. Job 2 needs
both and is planned for 10. Job 3 can run for its full nine-second limit from
1 to 10 without delaying job 2.

The harness injects the same 1.1-second delay before delivering event 1 in each
mode. A child process without `LD_PRELOAD` or `FAKETIME*` variables performs the
real-time delay: sleeping in the preloaded Python process raised `EINVAL`.
The measured clock moves from about 1.000 to 2.21, while the event time remains
1. Planning queries with the control record event second 1 and clock second 2.

Without saved planning time, Fiction starts jobs at `[0,0,10,20]`; with it,
`[0,0,10,1]`. DR_EVT placement returns `[0,0,10,1]` on identical inputs.
Runtimes and node ownership pass checks. Output is
`results/fiction-timing-whole-stable-reservation/`. An earlier one-second-gap
trace completed under `results/fiction-timing-whole-fixed/`, but both modes
gave `[0,0,2,1]`; the head reservation could shift with the clock, so it did not
isolate the decision. Earlier failed attempts remain separate and are not results.

The injected delay is a mechanism test, not measured native computation or a
claim of corrected end-to-end Fiction behavior. Whole-second inputs eliminate
the fractional admission ambiguity in this example. They do not eliminate all
possible differences between native execution timestamps and simulated starts.

The fractional admission check gives job 3 its full one-second runtime as well
as its one-second limit. With job 1 ending at 0.9, both timing modes start job 3
at 0.9 and delay the head from 1 to 1.9. DR_EVT keeps the head at 1 and starts
job 3 at 11. Output: `results/fiction-timing-fractional-early/`. This confirms an
incorrect backfill admission under the validation model's fractional times.
With a 0.999 release, the clock-controlled run delays the head to 1.999; the
captured run without controls keeps it at 1. That separate output is
`results/fiction-timing-fractional-limit/`.

Fiction's adapter acknowledges completion when the trace event fires, using
its simulated execution service. Real Flux's `job-exec` installs an expiration
timer and can adjust expiration when a short job's execution start is late
(`jobinfo_adjust_expiration` and `jobinfo_set_expiration`). A stored expiration
earlier than a native `t_run` field alone therefore does not establish how real
Flux would execute the job. The confirmed reservation delay above is stronger
evidence of a validation defect. Separate native controls below establish the
related precision effect outside Fiction; the exact fractional trace has not
been replayed as real execution.

To reproduce with fresh output directories:

```sh
bash validation/flux/deterministic/run.sh fiction-timing-whole deterministic \
  validation/flux/results/fiction-timing-whole-repeat
bash validation/flux/deterministic/run.sh fiction-timing-fractional-early deterministic \
  validation/flux/results/fiction-timing-fractional-early-repeat
bash validation/flux/deterministic/run.sh fiction-timing-fractional-limit deterministic \
  validation/flux/results/fiction-timing-fractional-limit-repeat
```

## Native allocation precision and execution deadlines

[native_precision.py](../native_precision.py) runs real `sleep` commands on two cores through
Flux's normal `job-exec`. It uses the unpatched scheduler and checks that
`libfaketime` is absent from the process mappings. It does not use Fiction or
inject delays. The resource module's `info` RPC captures the head's initial
reservation before the first occupant finishes.

In the eight-second control, jobs `(cores,limit,command_runtime)` are
`(1,10,10)`, `(1,3,2.2)`, `(2,1,0.1)`, `(1,8,8)`. The head is reserved for
10 s. Backfill starts at 2.398746 s but its allocation span is 2–10 s. It
times out at 10.022257 after 7.623511 seconds, before its eight-second command
can finish. The head starts at 10.030569. A prior run gave the same pattern:
backfill start 2.414901, timeout finish 10.022903, elapsed 7.608003 seconds.

In the one-second control, jobs are `(1,1,1)`, `(1,1,0.3)`, `(2,1,0.1)`,
`(1,1,1)`. The head is reserved for 1 s. Backfill starts at 0.503196 with
allocation span 0–1 s and finishes at 1.516851. The head starts at 1.524439.
Flux's default `max-start-delay-percent` is 25: a sufficiently late short start
extends the effective execution deadline, even though the allocation's recorded
expiration remains 1. A prior run also delayed the head to 1.523424.

These controls establish a real precision limitation. Keeping the rounded
allocation deadline can reduce available runtime; adjusting it for a short
job can delay a reservation. They are not overlap or capacity violations and
do not attribute Lassen's matching improvement to a cause.

Raw event logs, allocations, and reservation replies are in
`results/native-precision-reservations/`; the earlier controls are in
`results/native-precision/`. Reproduce with a fresh output directory:

```sh
bash validation/flux/run_native_precision.sh \
  validation/flux/results/native-precision-repeat
```

The [standalone reproducer documentation](../NATIVE_PRECISION.md) lists each
job's inputs and links the saved compact evidence. This command needs no
Fiction installation, timing modules, or private trace mount.

## Build and run

Use the existing `dr-evt-flux-validation` image and unchanged
`dr-evt-flux-validation-build-v4` volume. `build.py` expects that volume at
`/ws0` and a writable copy at `/workspace`, with the same absolute build paths.
From the repository root, build in a disposable container:

```sh
export DR_EVT_DETERMINISTIC_MODULES="$PWD/traces/converted/flux_real/out/deterministic/modules"
mkdir -p "$DR_EVT_DETERMINISTIC_MODULES"
docker run --rm --init --network none \
  -v dr-evt-flux-validation-build-v4:/ws0:ro \
  -v "$PWD/validation/flux:/validation:ro" \
  -v "$DR_EVT_DETERMINISTIC_MODULES:/results" \
  --entrypoint bash dr-evt-flux-validation -lc '
    set -e
    mkdir -p /workspace
    cp -a /ws0/. /workspace/
    export PATH=/workspace/install/bin:$PATH
    export LD_LIBRARY_PATH=/workspace/install/lib:/workspace/install/lib64
    python3 /validation/deterministic/build.py /results'
```

The builder records hashes and the exact source patch. `run.sh` mounts both the
resource shared library and qmanager module at their build and install paths.
The normal reference volume remains unchanged. Set
`DR_EVT_DETERMINISTIC_MODULES` to the resulting module directory on the host.
From the repository root:

```sh
bash validation/flux/deterministic/run.sh ties normal /tmp/fiction-ties-normal
bash validation/flux/deterministic/run.sh ties deterministic /tmp/fiction-ties-deterministic
bash validation/flux/deterministic/run.sh boundary deterministic /tmp/fiction-boundary
bash validation/flux/deterministic/measure-control.sh /tmp/fiction-control-timing
```

Controls include `ties`, `early` (early completion and same-time arrival), and
`long` (a duration exceeding 24 hours). Their replays verify original durations,
complete trace IDs, integer starts, active clock instrumentation, and settled
batch boundaries. `boundary` tests the native RPC directly: jobs cannot allocate
inside a closed batch; neither release permits backfill before the fence; nested
batches fail; ordinary quiescence works outside an explicit batch.

The optional `q1` diagnostic exposes a native Fluxion limitation under grouped
submissions: with Q=1 it can repeatedly reserve the same waiting head and restart
the scheduling pass without becoming quiescent. The batch was verified open
while this happened. Normal Fiction's staggered delivery can avoid the loop.
This mode retains that scheduler behavior and times out after 60 seconds on
small controls. It must not be advertised as convergent for arbitrary Q/R
settings. The completed private-trace tests use their original Q=1024 and R=128;
their entire workloads fit below Q.

The two private traces can be selected as `tuo_s1` and `tuo_9_9` when their
original inputs are available under `traces/converted/flux_real/`. Keep their
inputs and numerical results outside public documentation. `analyze.py` checks
identical input hashes and compares raw per-job starts against DR_EVT's
job-indexed start/node JSON. Pass `--already-running` to exclude the initial
running state from the start-time count.

The output includes the unchanged input description, transitions, native run
logs, process timing, clock audits, and one record per settled event batch.
The timing hook also supports native ownership snapshots. The separate
reservation observer remains unsupported.
This is additional evidence; the published normal-Fiction comparisons remain
normal-Fiction results.
