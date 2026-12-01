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
