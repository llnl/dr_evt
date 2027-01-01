"""Check repeated whole-second Fiction runs against each other and DR_EVT.

Use after the natural-queue-check, releases-check, and boundary commands.
Compare simulated starts, finishes, and node assignments; real execution times
and native job IDs may differ. Save compact evidence without copying raw logs.
"""
import argparse
from collections import defaultdict
from decimal import Decimal
import csv
import hashlib
import json
from pathlib import Path
import re
import sys

EPOCH = 1700000000


def prepare_dr_evt(directory, simulator):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from test_paired import simulator_case
    for name, case in json.loads((directory / 'fiction-timing.json').read_text()).items():
        for repeat in range(1, 4):
            output = directory / name / f'dr_evt-{repeat}'
            assert not output.exists(), 'DR_EVT output exists; choose fresh replay directories'
            output.mkdir(parents=True)
            schedule = simulator_case(output, case['jobs'], simulator, 'hybrid', 64, 32,
                                      total_nodes=case['nodes'], resource_model='placement')
            (output / 'schedule.json').write_text(json.dumps(schedule, indent=2) + '\n')
    (directory / 'dr_evt-build.json').write_text(json.dumps({
        'simulator_sha256': hashlib.sha256(simulator.read_bytes()).hexdigest(),
        'resource_model': 'placement', 'placement_order': 'low', 'runs_per_case': 3,
    }, indent=2) + '\n')


def summarize(directory, modes):
    summaries = {}
    for name, case in json.loads((directory / 'fiction-timing.json').read_text()).items():
        assert all(float(value).is_integer() for job in case['jobs'] for value in job)
        assert set(case['runs']) == {f'{mode}-{repeat}' for mode in modes for repeat in range(1, 4)}
        expected = [json.loads((directory / name / f'dr_evt-{repeat}' / 'schedule.json').read_text())
                    for repeat in range(1, 4)]
        assert expected[0] == expected[1] == expected[2], 'DR_EVT schedules differ'
        results = {}
        for label, result in case['runs'].items():
            rows = list(csv.DictReader((directory / name / label / 'transitions.csv').open()))
            assert len(rows) == len(case['jobs'])
            logical = []
            intervals = defaultdict(list)
            for index, (row, job) in enumerate(zip(rows, case['jobs'])):
                assert int(row['trace_idx']) == index
                start, finish = (Decimal(row[key]) - EPOCH for key in ('START', 'FINISH'))
                assert start == start.to_integral_value() and finish == finish.to_integral_value()
                assert finish - start == job[3]
                assert Decimal(row['SUBMIT']) - EPOCH == job[0]
                nodes = [int(node) for node in row['NODELIST'].split(',')]
                assert len(nodes) == len(set(nodes)) == job[1]
                assert all(0 <= node < case['nodes'] for node in nodes)
                for node in nodes:
                    intervals[node].append((start, finish, index))
                logical.append([index, str(start), str(finish), sorted(nodes)])
            for node, spans in intervals.items():
                spans.sort()
                assert all(a[1] <= b[0] for a, b in zip(spans, spans[1:])), ('overlapping ownership', node)
            differences = [{'job': i, 'fiction_start': float(actual), 'dr_evt_start': job['start']}
                           for i, (actual, job) in enumerate(zip(result['starts'], expected[0]))
                           if Decimal(actual) != Decimal(str(job['start']))]
            entry = {
                'matching_starts': len(rows) - len(differences),
                'start_differences': differences,
                'logical_schedule_sha256': hashlib.sha256(json.dumps(logical).encode()).hexdigest(),
                'whole_second_events_and_durations': True,
                'node_ownership_checks_passed': True,
                'trace_sha256': hashlib.sha256((directory / name / label / 'trace.csv').read_bytes()).hexdigest(),
            }
            run_name = Path((directory / name / label / 'run-directory.txt').read_text().strip()).name
            log = directory / name / label / run_name / 'emu.log'
            match = re.search(r'past target 1700000001\.000000; leaving clock monotonic at ([\d.]+)',
                              log.read_text())
            if match:
                entry['event_one_system_clock_on_selection'] = float(Decimal(match[1]) - EPOCH)
            if 'process_timing' in result:
                entry['process_timing'] = result['process_timing']
            if label.startswith(('clock-', 'both-')):
                pairs = [tuple(map(int, line.split())) for line in
                         (directory / name / label / 'clock-audit.txt').read_text().splitlines()]
                assert pairs, 'Planning-time instrumentation missing'
                events = {EPOCH + job[0] for job in case['jobs']}
                events.update(EPOCH + int(Decimal(item[2])) for item in logical)
                assert all(event in events for event, _ in pairs)
                ahead = [observed - event for event, observed in pairs]
                event_one = [observed - EPOCH for event, observed in pairs if event == EPOCH + 1]
                entry.update(planning_queries=len(pairs),
                             queries_with_system_clock_ahead=sum(value > 0 for value in ahead),
                             max_system_clock_seconds_ahead=max(ahead),
                             event_one_observed_system_seconds=sorted(set(event_one)))
            if label.startswith('both-'):
                records = [json.loads(line) for line in
                           (directory / name / label / 'batches.jsonl').read_text().splitlines()]
                assert records and all(not record['closed'] for record in records)
                entry['verified_completed_batches'] = len(records)
            results[label] = entry
        assert len({result['trace_sha256'] for result in results.values()}) == 1, 'Input trace changed'
        stable = {mode: len({results[f'{mode}-{repeat}']['logical_schedule_sha256']
                             for repeat in range(1, 4)}) == 1 for mode in modes}
        summaries[name] = {
            'jobs': len(case['jobs']), 'nodes': case['nodes'],
            'input_sha256': case['input_sha256'],
            'dr_evt_identical_across_three_runs': True,
            'repeatable_by_mode': stable,
            'clock_and_both_identical': len({entry['logical_schedule_sha256']
                                            for label, entry in results.items()
                                            if label.startswith(('clock-', 'both-'))}) == 1,
            'runs': results,
        }
    return summaries


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('queue_results', type=Path)
    parser.add_argument('release_results', type=Path)
    parser.add_argument('handshake_results', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--simulator', type=Path,
                        help='Generate three fresh DR_EVT schedules per case before comparing')
    args = parser.parse_args()
    assert not args.output.exists(), 'Choose a fresh evidence path'
    if args.simulator:
        for directory in (args.queue_results, args.release_results):
            prepare_dr_evt(directory, args.simulator)
    root = Path(__file__).resolve().parents[3]
    modules = root / 'traces/converted/flux_real/out/deterministic/modules'
    report = {
        'purpose': 'Verify whole-second planning-time control and repeatability for DR_EVT validation',
        'scope': 'Three repeats per mode; synthetic traces; no duration modification or injected delay',
        'scheduler': {'policy': 'hybrid', 'queue_depth': 64, 'reservation_depth': 32,
                      'match_policy': 'lonodex', 'whole_node_exclusive': True},
        'audit_columns': ['saved event second assigned to planning time', 'system clock whole second'],
        'sources_sha256': {str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest()
                           for path in (Path(__file__), Path(__file__).with_name('test_fiction_timing.py'),
                                        Path(__file__).with_name('sitecustomize.py'),
                                        Path(__file__).with_name('build.py'))},
        'modules_sha256': {name: hashlib.sha256((modules / name).read_bytes()).hexdigest()
                           for name in ('libsched-fluxion-resource-module.so', 'sched-fluxion-qmanager.so')},
        'dr_evt_build': json.loads((args.queue_results / 'dr_evt-build.json').read_text()),
        'queue': summarize(args.queue_results, ('none', 'clock', 'both')),
        'simultaneous_releases': summarize(args.release_results, ('clock', 'both')),
        'native_handshake_checks': json.loads((args.handshake_results / 'boundary.json').read_text()),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + '\n')
    for section in ('queue', 'simultaneous_releases'):
        for name, case in report[section].items():
            print(name, 'repeatable:', case['repeatable_by_mode'],
                  'clock/both identical:', case['clock_and_both_identical'])
            for mode in case['repeatable_by_mode']:
                print(mode, [case['runs'][f'{mode}-{repeat}']['matching_starts']
                             for repeat in range(1, 4)], 'matching starts of', case['jobs'])
    assert all(case['repeatable_by_mode'][mode] for section in ('queue', 'simultaneous_releases')
               for case in report[section].values() for mode in ('clock', 'both')), 'Modified schedules differ across repeats'
    assert all(run['matching_starts'] == case['jobs'] for section in ('queue', 'simultaneous_releases')
               for case in report[section].values() for label, run in case['runs'].items()
               if label.startswith(('clock-', 'both-'))), 'Modified starts differ from DR_EVT'


if __name__ == '__main__':
    main()
