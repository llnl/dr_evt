"""Summarize native Slurm and OpenPBS comparison runs, or time DR_EVT again.

The native harnesses have two modes. Correctness runs record audits,
snapshots, node identities, and a DR_EVT comparison; their placement DR_EVT
time comes from a test driver that also writes reservation snapshots.
Benchmark runs (``--benchmark``) time native scheduling without that output,
then time the plain DR_EVT simulator once with the same settings, writing only
its schedule. Reports record their mode.

``summarize OUT`` runs nothing. For each case under
OUT/{slurm,openpbs}-{capacity,placement}-*/ it uses benchmark reports when any
exist, and correctness reports otherwise, and prints native and DR_EVT times
with their sources. If OUT/dr_evt-timing.json exists, its DR_EVT times replace
the reports' for that case. It writes OUT/summary.json.

``run OUT [--runs N]`` is optional: it reruns each case's DR_EVT command, with
one untimed warmup and N timed runs, and writes OUT/dr_evt-timing.json. It
uses the first completed benchmark run's saved command, or else the first
completed correctness run's capacity command with the placement driver's
settings for placement cases. Each schedule's start and end times are compared
with the native schedule; the published differences are 0 except Slurm
capacity, which has 2.
"""
import argparse
import glob
import json
import statistics as st
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from placement_comparison import placement_command, time_simulator

CASES = ('slurm-capacity', 'slurm-placement', 'openpbs-capacity', 'openpbs-placement')
TIMING = 'dr_evt-timing.json'
BENCHMARK_COMMAND = 'dr_evt-benchmark-command.json'

def reports(out, case):
    """Return (path, report) for each completed run of a case, sorted by path."""
    return [(Path(path), json.loads(Path(path).read_text()))
            for path in sorted(glob.glob(str(out / f'{case}-*/lassen-*/report.json')))]


def mode(report):
    # Reports written before modes existed are correctness runs.
    return report.get('mode', 'correctness')


def native_schedule(report):
    """Return native start/end times from a Slurm or OpenPBS report."""
    if 'slurm_schedule' in report:
        return [[float(row['start']), float(row['end'])] for row in report['slurm_schedule']]
    return [[float(start), float(end)] for start, end in report['openpbs_schedule']]


def saved_command(out, case):
    """Return (command, folder it was saved in, report to compare with)."""
    runs = reports(out, case)
    if not runs:
        raise SystemExit(f'no completed {case} run under {out}')
    benchmark = [(path, report) for path, report in runs
                 if mode(report) == 'benchmark' and (path.parent / BENCHMARK_COMMAND).is_file()]
    if benchmark:
        path, report = benchmark[0]
        command = json.loads((path.parent / BENCHMARK_COMMAND).read_text())
        folder = path.parent
    else:
        # Correctness runs save a simulator command only for capacity; the
        # placement comparison ran the test driver instead.
        path, report = runs[0]
        scheduler = case.split('-')[0]
        capacity = reports(out, f'{scheduler}-capacity')
        if not capacity:
            raise SystemExit(f'{case} needs a completed {scheduler}-capacity run under {out}')
        capacity_path = capacity[0][0]
        if scheduler == 'slurm':
            folder = capacity_path.parent / 'dr_evt'
            command = json.loads((folder / 'command.json').read_text())
        else:
            folder = capacity_path.parent
            command = json.loads((folder / 'commands.json').read_text())['dr_evt']
    if case.endswith('placement') and '--resource_model' not in command:
        command = placement_command(command)
    return command, folder, report


def time_case(out, case, runs):
    """Time one case's DR_EVT command and compare its schedule with native."""
    command, folder, report = saved_command(out, case)
    # Saved paths name the folder the run was written to; follow a renamed folder.
    original = str(Path(command[command.index('--outfile') + 1]).parent)
    command = [str(folder) + arg[len(original):] if arg.startswith(original) else arg
               for arg in command]
    rerun = out / 'dr_evt-reruns' / case
    rerun.mkdir(parents=True, exist_ok=True)
    native = native_schedule(report)
    times, differences = [], set()
    for number in range(runs + 1):
        command, schedule, elapsed = time_simulator(command, rerun / 'schedule.csv')
        if len(schedule) != len(native):
            raise SystemExit(f'{case}: DR_EVT wrote {len(schedule)} jobs, native has {len(native)}')
        differences.add(sum(a != b for a, b in zip(schedule, native)))
        if number:
            times.append(elapsed)
    (rerun / 'command.json').write_text(json.dumps(command, indent=2) + '\n')
    if len(differences) != 1:
        raise SystemExit(f'{case}: DR_EVT schedules differ between runs')
    return {'dr_evt_seconds': times, 'differences_from_native': differences.pop(),
            'native_mode': mode(report), 'command': str(rerun / 'command.json')}


def run(out, runs):
    """Time DR_EVT for every case and write OUT/dr_evt-timing.json."""
    timing = {}
    for case in CASES:
        timing[case] = measured = time_case(out, case, runs)
        print(f'{case:18s} dr_evt n={runs} median={st.median(measured["dr_evt_seconds"]):.4f}s '
              f'differences_from_native={measured["differences_from_native"]}', flush=True)
    (out / TIMING).write_text(json.dumps(timing, indent=2) + '\n')


def summarize(out):
    """Summarize completed runs without running anything."""
    path = out / TIMING
    timing = json.loads(path.read_text()) if path.is_file() else {}
    summary = {}
    for case in CASES:
        runs = reports(out, case)
        chosen = [report for _, report in runs if mode(report) == 'benchmark']
        native_mode = 'benchmark' if chosen else 'correctness'
        chosen = chosen or [report for _, report in runs]
        if not chosen:
            print(f'{case:18s} no completed native runs')
            continue
        seconds = [report['slurm_metrics']['process_elapsed_seconds'] if 'slurm_metrics' in report
                   else report['openpbs_wall_seconds'] for report in chosen]
        if case in timing:
            dr_evt, source = timing[case]['dr_evt_seconds'], 'rerun'
            differences = [timing[case]['differences_from_native']]
        else:
            # Benchmark runs time the plain simulator; correctness placement
            # runs time the test driver.
            dr_evt = [report['dr_evt_metrics']['process_elapsed_seconds'] if 'slurm_metrics' in report
                      else report['dr_evt_wall_seconds'] for report in chosen]
            source = ('simulator' if native_mode == 'benchmark' or case.endswith('capacity')
                      else 'driver')
            # Slurm correctness reports count start differences only.
            differences = [report.get('different_jobs', report.get('different_start_times'))
                           for report in chosen]
        summary[case] = {'native_mode': native_mode, 'native_seconds': seconds,
                         'dr_evt_source': source, 'dr_evt_seconds': dr_evt,
                         'differences_from_native': differences}
        line = (f'{case:18s} native[{native_mode}] n={len(seconds)} '
                f'mean={st.mean(seconds):8.2f}s | ')
        line += (f'dr_evt[{source}] n={len(dr_evt)} median={st.median(dr_evt):.4f}s | '
                 f'speedup={st.mean(seconds) / st.median(dr_evt):,.0f}x | '
                 f'differences={differences}')
        print(line)
    (out / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    steps = parser.add_subparsers(dest='step', required=True)
    timed = steps.add_parser('run', help='optional: time DR_EVT again; writes dr_evt-timing.json')
    timed.add_argument('out', type=Path)
    timed.add_argument('--runs', type=int, default=10, help='timed runs per case')
    steps.add_parser('summarize', help='summarize native and DR_EVT times').add_argument(
        'out', type=Path)
    args = parser.parse_args()
    if args.step == 'run':
        if args.runs < 1:
            parser.error('--runs must be positive')
        run(args.out, args.runs)
    else:
        summarize(args.out)


if __name__ == '__main__':
    main()
