# Native OpenPBS validation

This harness compares DR_EVT with the unmodified OpenPBS 23.06.06 scheduler
library. It emulates server snapshots, launch acknowledgements, completions, and
[virtual time](VIRTUAL_TIME.md); it does not run `pbs_server`, a database, or MOM daemons.

## Results

| Case | Compared result | Differences |
|---|---|---:|
| Capacity, `fcfs_1s_evt_group` | Start/completion times | 0 of 2,000 |
| Placement, `fcfs_1s_evt_group` | Start/completion times | 0 of 2,000 |
| Placement, `fcfs_1s_evt_group` | Exact vnode lists | 0 of 2,000 |

Capacity mode gives each job a private vnode and requests its original node
count from a shared 756-unit `capacity` resource. Placement mode uses 756 shared
exclusive vnodes. Both use strict FCFS order, R=32, unlimited candidate
examination, and no node-release delay.

Result interpretation and plots are on the
[validation page](../../docs/user-guide/OPENPBS_VALIDATION.md).

## Options

| Setting | Purpose |
|---|---|
| `--priority_policy` | Select the OpenPBS-compatible `fcfs_1s_evt_group` policy. |
| `--resource-model` | The runner executes both `capacity` and `placement`. |
| `--benchmark` | Time native OpenPBS without validation output, then DR_EVT; see [benchmarks](../BENCHMARKING.md). |
| `OPENPBS_VALIDATION_MAX_JOBS` | Select the Lassen prefix size; default 2,000, and 0 means all jobs. |

The adapter calls native `scheduling_cycle()` after each equal-time arrival and
completion batch. Native query conversion, ordering, eligibility, vnode
selection, future-start search, and calendar updates remain in the OpenPBS
library. Generated results record source hashes, exact commands, configuration,
converted inputs, event records, schedules, and audits.

## Correctness

Correctness runs compare DR_EVT with native OpenPBS and record the audits,
event records, scheduler log, and vnode lists needed for that comparison. One
run per case is enough; do not use their times as benchmarks. From the
repository root:

```sh
mkdir -p external
git clone https://github.com/openpbs/openpbs.git external/openpbs
git -C external/openpbs checkout --detach cd7ab5edaf03dcac2f1cb9e2f42d75eb117d468a

OPENPBS_VALIDATION_RESULTS="$PWD/validation/openpbs/results/reproduction" \
  bash validation/openpbs/run.sh --priority_policy fcfs_1s_evt_group
```

The runner uses the checked-in `validation/fixtures/jobs.csv`. Pass `--trace`
to `compare.py` only when validating a different workload. The native adapter
adds its own fixed epoch to input times, so `compare.py` gives it arrivals
relative to the first submission and shifts native results back to absolute
time; reports record the shift as `native_time_origin`.

One invocation writes separate `capacity/` and `placement/` result trees. Use a
fresh output directory for each campaign. The default reusable build volume is
`dr-evt-openpbs-build`; override it with `OPENPBS_VALIDATION_BUILD_VOLUME` after
changing native revisions or configure options. Compact expected schedules are
in `validation/fixtures/`.

Run a short smoke campaign:

```sh
OPENPBS_VALIDATION_MAX_JOBS=50 bash validation/openpbs/run.sh \
  --priority_policy fcfs_1s_evt_group
```

Run harness audit tests without native OpenPBS:

```sh
python3 -m unittest discover -s validation/openpbs -p test_compare.py -v
```

Plot a completed report:

```sh
python3 validation/openpbs/plot.py path/to/report.json
```

## Benchmark

Benchmark runs time native OpenPBS without validation output, then the plain
DR_EVT simulator with the same settings. Run each case several times with
`compare.py --benchmark` after relinking the driver with `link.py`;
[Correctness checks and benchmarks](../BENCHMARKING.md) lists what is turned
off and gives the commands.

## History

The historical ordinary-`fcfs` comparison and evidence are indexed by the
[history page](../../docs/user-guide/OPENPBS_FCFS_HISTORY.md).
