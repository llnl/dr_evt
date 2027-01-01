# Native scheduling validation with Fiction

This container harness compares DR_EVT policy sets with native Flux schedulers
driven by Fiction. The [published validation page](../../docs/user-guide/FLUX_VALIDATION.md)
presents the identical FCFS run, the hybrid-backfill comparison, and the
four-job start-time divergence with Fiction. The FCFS run uses `sched-simple`,
with Fluxion unloaded. The hybrid-backfill run and four-job reproducer use
Fluxion to make scheduling and resource-placement decisions; they do not use
`sched-simple`. Fiction drives simulated arrivals and completions in both
experiments. The historical comparisons use DR_EVT's capacity-count scheduler and
`--per_pass_accounting`. The existing `validate_lassen.py` runner also supports
`--resource-model placement`, which selects exact node identities through the
main simulator and uses its supported timestamp-based examination budget.

The optional [deterministic validation mode](deterministic/README.md) uses
original whole-second durations, event-time planning, and an explicit boundary
around Fiction's existing event batches. It changes normal Fiction's timing
behavior solely for scheduler-policy comparisons. Its runtime and limitations
are reported separately; it is not a real-Flux timing reference.
The same timing controls can also be tested with unchanged fractional Lassen
durations using the separate `event-time` option described there.

The [native allocation-time precision reproducer](NATIVE_PRECISION.md) runs
real Flux jobs without Fiction. It captures a backfill job receiving less than
its requested runtime and a short job delaying a reservation after Flux adjusts
its expiration. The standalone command is:

```sh
bash validation/flux/run_native_precision.sh \
  validation/flux/results/native-precision-repeat
```

## Modified Lassen duration experiment

Prepare the first 2,000 jobs from the original Lassen trace, then run validation
and plotting with that prepared trace:

```sh
python3 validation/flux/offset_job_durations.py lassen-756-01.csv \
  validation/flux/results/lassen-prepared
bash validation/flux/validate_with_offset_durations.sh \
  validation/flux/results/lassen-prepared validation/flux/results/lassen-validation
```

Use a fresh output directory. This requires the existing native validation
image/build volume and the `dr_evt_build` container with
`/tmp/head_build/simulator` and `libdr_evt.so`. Both simulators receive the same
modified jobs and use 756 whole nodes, hybrid backfill R=32/Q=64, and no release
delay. DR_EVT uses placement `low`; Fiction/Fluxion uses `lonodex`.

`offset_job_durations.py` changes durations to separate simultaneous completions.
`validate_with_offset_durations.sh` reads that prepared trace, runs both simulators in
Docker, and generates plots. It preserves the prepared durations and uses normal
Fiction with the timing controls disabled.

### Why modify durations?

DR_EVT applies all job completions at one timestamp before scheduling.
Fluxion can schedule between completion deliveries. Small duration offsets
separate tied completions so DR_EVT can also schedule between them.

`offset_job_durations.py` adds `0.00001 * (zero_based_job_id + 1)` seconds to each
actual duration. It subtracts one second first if the addition would exceed
the time limit. Arrivals and limits stay unchanged, and fractional durations
are retained. For this 2,000-job trace, offsets range from 0.00001 to 0.02000
seconds and 264 jobs need the cut. Distinct offsets do not guarantee distinct
completion times once starts change. To prepare only:

```sh
python3 validation/flux/offset_job_durations.py lassen-756-01.csv /tmp/lassen-offset
```

`prepared/` contains the CSV, normalized jobs, and `preparation.json`, which
records every duration change and the source and modified hashes. The replay
saves schedules, metrics, timings, and reproduction inputs under `validation/`.
Start-time plots are in `plots/`; resource-use and waiting-time plots are in
the validation case directory. Figures are saved as PNG, SVG, and PDF.

### Completed run

Results in `results/lassen-offset/`:

| Job-start comparison | Result |
|---|---:|
| Same start at millisecond precision | 1,709/2,000 (85.45%) |
| Within one minute | 1,840/2,000 (92%) |
| Within ten minutes | 1,965/2,000 (98.25%) |
| Mean absolute difference | 37.7195 s |
| Maximum absolute difference | 5,085.612 s |

The published original-duration run had 1,351 matching starts (67.55%).
This run has 358 more, but normal Fiction can vary between runs, so this
comparison alone cannot assign all the improvement to the offsets.

A rerun with original durations, event-time planning, and completion-batch
boundaries matched 1,351/2,000 starts, reproducing the original published
schedules. Both timing controls were verified active. They did not improve
this Lassen comparison, so the documentation retains the offset run's plots.

This run uses normal Fiction's clock. The clock advances while Fluxion works,
and Fluxion plans from that later whole second. Processing-time variation can
change reservation decisions. The offsets leave this behavior and queue-depth
accounting unchanged. The separate [deterministic mode](deterministic/README.md)
uses event-time planning and explicit event-batch boundaries; its runtime cost
and limitations are documented there.

Start equality uses rounded millisecond values; some offsets are smaller than
that output precision. The plot orders jobs by Fiction's starts, so the DR_EVT
curve can dip when it starts jobs in a different order. The documentation uses
the offset run's placement figures; the earlier original-duration figures
remain in Git history.

All 2,000 jobs completed, and 2,953 native ownership snapshots passed the
capacity, ownership, duration, and resource-area audits. The replay skips
optional per-job reservation snapshots: their lookups caused the first attempt
to time out after 30 minutes. Native ownership snapshots remain enabled; the
manifest records both settings. The general validator collects reservation
snapshots by default.

This replay allows resource/job CSV discrepancies only in contiguous windows
of at most one millisecond, because DR_EVT's two output paths can round a
transition to adjacent milliseconds. Longer discrepancies fail, and the other
audits still apply. The manifest records this tolerance; the validator's
default remains zero. This audit tolerance is separate from start equality.

## Build and run the checks

Install Git and Docker on the host. The image provides Linux dependencies;
Flux Core, Fluxion, and Fiction are built from local source checkouts, not
downloaded by the image. From a fresh repository checkout, obtain the tested
revisions:

```sh
mkdir -p external
git clone https://github.com/flux-framework/flux-core.git external/flux-core
git -C external/flux-core checkout --detach d0309fcf0e672d90e65b0797168e56a430b9fb57
git clone https://github.com/flux-framework/flux-sched.git external/flux-sched
git -C external/flux-sched checkout --detach 9eba598b4e0940d597695e65f20f5357fc513427
git clone https://github.com/flux-framework/flux-fiction.git external/flux-fiction
git -C external/flux-fiction checkout --detach 346cbd65bf7da3798e2a351b44e0f57a5b20da96
```

`flux-sched` supplies Fluxion; `flux-core` also supplies sched-simple.
No host Flux installation or running cluster is required. Run:

```sh
bash validation/flux/run.sh
```

The runner builds `dr-evt-flux-validation` from the local Dockerfile, exports
the committed native sources into its build volume, builds and installs them
there, and runs the checks. To build only the dependency image:

```sh
docker build -t dr-evt-flux-validation validation/flux
```

The default sources are committed checkouts in
`external/{flux-core,flux-sched,flux-fiction}`. `FLUX_SOURCES` overrides that
location. Source exports are built in a Docker volume; mounted checkouts are
read-only. `FLUX_VALIDATION_BUILD_VOLUME` selects the reusable volume; use a
fresh volume after changing native source revisions or synchronization overlays.
DR_EVT is exported from its current commit and built with Release optimization
and `DR_EVT_LEGACY_RESERVATION_BARRIER=OFF`.

The default run checks synchronization, Fiction smoke cases, paired
policies, sched-simple's thirty small
comparisons, and both minimal-reproducer matchers. Backend revisions, source
hashes, commands, and logs are retained under `results/`.
`FLUX_VALIDATION_RESULTS` overrides the host results directory.

## Recorded Lassen comparisons

Use the checked-in `validation/fixtures/jobs.csv`, mounted with the repository
at `/dr_evt_source`. Run these commands inside the prepared container:

```sh
python3 /validation/validate_lassen.py /dr_evt_source/validation/fixtures/jobs.csv   "$(cat /workspace/dr_evt-simulator)" --policy none   --scheduler-backend sched-simple --queue-depth 64 --max-jobs 2000   --timeout 900 --outdir /results/sched-simple-lassen-prefix2000

python3 /validation/validate_lassen.py /dr_evt_source/validation/fixtures/jobs.csv   "$(cat /workspace/dr_evt-simulator)" --policy hybrid   --scheduler-backend fluxion --reservation-depth 32 --queue-depth 64   --max-jobs 2000 --timeout 900 --outdir /results/lassen-hybrid-prefix2000
```

The runner accepts extracted logs with `job_submit_time,begin_time,end_time`,
the checked-in schema with `submit_time,actual_runtime`, and logs with
`submit_time,duration`. The commands above select the
2,000-job workload described on the parent page.

`sched_simple.py` inherits the installed native Python sched-simple's
allocation, scheduling, and forecast methods unchanged. It adds read-only
synchronization and resource snapshots. `sched_simple_support.py` adapts
Fiction's loader and records native hashes and loaded modules. Fluxion is
unloaded for that run. Its Q bounds outstanding requests, not per-pass tests.
The two backends are selected explicitly; backfill is rejected for sched-simple.

These are different validation models. Sched-simple uses native FIFO scheduling
without backfill or future node reservations. Fluxion retains hybrid backfill
and binds reservations to particular nodes, while DR_EVT reserves interchangeable
capacity counts. DR_EVT does not model Fluxion's resource graph, node matching,
or node-specific reservations. An observed FCFS match does not validate
Fluxion backfill or ordinary production placement. Equal priorities, one unrestricted queue,
whole-node exclusive jobs, and an initially empty cluster are experiment
conditions rather than general claims about Flux deployments.

An existing scheduler simulator is not an appropriate reference for an exact
comparison with DR_EVT's abstract resource model unless it models
interchangeable capacity or provides a way to configure that abstraction.
Specific-node reservations introduce placement effects absent from DR_EVT.
Sched-simple supplies the no-backfill control here; it cannot validate
backfill. The separate native Slurm experiment uses private dummy nodes and
shared license capacity, with `bf_licenses=on` protecting future counts, to
retain backfill while removing competition for specific nodes. Matching the
resource model is necessary but does not establish matching scheduler order
or policy.

## Minimal reproducer and focused checks

```sh
python3 /validation/test_sched_simple.py "$(cat /workspace/dr_evt-simulator)"
python3 /validation/reproduce_divergence.py "$(cat /workspace/dr_evt-simulator)"   --match-policy lonodex --check-deletions --outdir /results/minimal-divergence-low
python3 /validation/reproduce_divergence.py "$(cat /workspace/dr_evt-simulator)"   --match-policy hinodex --check-deletions --outdir /results/minimal-divergence-high
```

The [minimal reproducer](DIVERGENCE.md) verifies the identified node-reservation
placement difference with four jobs. Expected divergences and matching controls
are assertions, so its checks exit successfully when the observations agree.

## Placement oracle

[placement_oracle.py](placement_oracle.py) captures native Fluxion start times,
allocated node IDs, and future node reservations for the reusable placement model.
It does not run DR_EVT or compare these results with CapacityModel schedules.
See [the oracle contract and examples](PLACEMENT_ORACLE.md).

```sh
flux env python3 /validation/placement_oracle.py --outdir /results/placement-oracle
python3 /validation/placement_oracle.py --verify /validation/evidence/placement-oracle.json
python3 -m unittest discover -s /validation -p test_placement_oracle.py -v
```

The default native harness generates the oracle after its Fiction smoke checks.
Ordinary CI audits the checked fixture and rejection cases without needing Flux.
It also runs `test_placement_model` and compares the C++ driver running the main Simulation
with all 60 native cases, including exact reservation snapshots:

```sh
python3 validation/flux/compare_placement_model.py ./build/test_flux_placement_driver
```

The driver uses the main simulator with `resource_model=placement`; CLI/API placement selection
is available for event-driven circular FCFS whole-node scheduling.

## Resource evidence and synchronization

`resource_observer/sitecustomize.py` is opt-in through
`DR_EVT_OBSERVE_RESOURCES=1`. Before Fiction advances time, it reads native
allocated nodes and each running job's assignment. `resource_profiles.py`
checks capacity, duplicate owners, stale allocations, and agreement with job
records. DR_EVT's curve comes from `--resource_trace` at resource-accounting
changes. Areas integrate the step curves exactly.

```sh
python3 /validation/resource_profiles.py "$(cat /workspace/dr_evt-simulator)"   --paired-report /results/paired/report.json --paired-only
python3 -m unittest test_resource_profiles
```

The snapshots and compared schedules come from the same captured run. Snapshot
RPCs take wall-clock time; they do not add a configured simulation latency.
Equal total resource areas alone cannot detect two jobs claiming the same node,
which is why ownership is checked separately.

The handshake waits for submissions/completions to reach Flux, no active or
requested scheduler pass, allocation responses, and resulting starts.
It does not issue extra scheduling passes. Tests use unheld jobs in one
unrestricted queue. Reservation-only reset investigations are separate from
these completed comparisons and are not published here.

Fiction advances its emulated time after that handshake; host RPC elapsed time
is not added to the simulated job schedule. `account_system_latency=false`,
`quiescent_accumulation_window=0.0`, and `batch_job_starts=true` record the
timing conditions. Fiction emulates execution and completion using the supplied
actual runtimes; no resource-release delay is configured. The Fluxion hook and
sched-simple wrapper observe scheduling state without replacing native
allocation or reservation decisions. These controls are specific to Fiction;
they do not use the Slurm adapter's `TIME` counter or dispatch-acknowledgement
mechanism. Native revisions, synchronization patches, configurations and hashes
identify the tested setup. A match applies to that recorded workload and setup.

`batch_job_starts=true` is enabled with and without the optional timing changes.
It buffers start acknowledgments until scheduling settles; it does not hold
scheduling during completion delivery. The optional completion boundary provides
that separate control. Flux housekeeping's `release-after` mechanism is not used.

Published figures, plotting data, and compact evidence are checked into
`docs/_static/scheduler-validation/` and `evidence/`. Raw logs, diagnostic runs,
and generated results remain ignored. The plotting script is standalone:

```sh
python3 plot_comparison.py --plot-input plot-input.json
```

## Run the placement variants on another platform

Use `compare_placement_model.py --all-optimizations --output REPORT.json` with
the built `test_flux_placement_driver` to run all 720 saved comparisons without
installing Flux. `--optimizations none fast` selects a subset; the existing
single-mode invocation and environment selection remain supported.

For a native Lassen/Fiction comparison, keep the same input file, 756 nodes,
2,000-job chronological prefix, R32 and Q64, and add `--resource-model placement`
to the existing `validate_lassen.py` command. `--placement-order high` also
selects native hinodex; `--placement-optimizations` and
`--placement-coarse-filter` select the alternative simulator specializations.
Capacity remains the default. Slurm and OpenPBS retain their existing capacity
comparisons. The private root-level `lassen-756-01.csv` is read unchanged and
stays untracked.

[Cross-platform instructions](../performance/simulation/placement-model/SIMULATOR.md)
include build, API checks, existing-input benchmarks and explicit 20K runs.
