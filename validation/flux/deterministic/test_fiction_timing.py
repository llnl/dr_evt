"""Replay unchanged short-job and simultaneous-release traces through Fiction.

Each trace runs with neither timing control, each control separately, and both.
All runs use identical durations, limits, arrivals, and native scheduler rules.
The fractional short-job trace puts a release one millisecond before a whole
second, where elapsed computation can change reservation planning time.
"""
import csv
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys

sys.path.insert(0, '/validation')
from fiction_runner import EPOCH, run_case

output = Path(sys.argv[1])
output.mkdir(parents=True, exist_ok=True)
cases = {
    'short-boundary': (2, [(0, 1, 1, 1), (0, 1, 1, .999),
                           (0, 2, 10, 10), (0, 1, 1, .001)]),
    'eight-tied-releases': (8, [(0, 1, 100, 10)] * 8 +
                              [(0, 8, 1, 1), (0, 1, 20, 20)]),
    'thirty-two-tied-releases': (32, [(0, 1, 100, 10)] * 32 +
                                [(0, 32, 1, 1)] + [(0, 1, 20, 20)] * 8),
}
if sys.argv[2:] == ['short']:
    cases = {name: case for name, case in cases.items() if name == 'short-boundary'}
whole = sys.argv[2:] == ['whole']
natural = sys.argv[2:] == ['natural']
natural_queue_check = sys.argv[2:] == ['natural-queue-check']
release_check = sys.argv[2:] == ['releases-check']
natural_queue = sys.argv[2:] == ['natural-queue'] or natural_queue_check
if release_check:
    cases = {name: case for name, case in cases.items() if 'tied-releases' in name}
if natural:
    # The same valid 1--10 second gap, with larger resource graphs. No delay is
    # injected: graph matching and normal Fiction delivery provide the load.
    cases = {f'whole-second-load-{nodes}':
             (nodes, [(0, 1, 10, 10), (0, nodes - 1, 3, 1),
                      (0, nodes, 10, 10), (0, nodes - 1, 9, 9)])
             for nodes in (4096, 16384)}
if natural_queue:
    nodes = 4096
    # The backfill is the 64th waiting job, within Q=64. Earlier all-node jobs
    # generate matching/reservation work, yet leave a valid gap from 1 to 10.
    cases = {'whole-second-queue-load':
             (nodes, [(0, 1, 10, 10), (0, nodes - 1, 3, 1),
                      (0, nodes, 10, 10)] + [(0, nodes, 1, 1)] * 62 +
                     [(0, nodes - 1, 9, 9)])}
fractional_limit = sys.argv[2:] == ['fractional-limit']
fractional_early = sys.argv[2:] == ['fractional-early']
if fractional_limit or fractional_early:
    # Run for the full requested limit to check whether admitting this job
    # actually delays the head's planned start at 1. Keep this separate from
    # the valid whole-second timing control.
    release_time = .9 if fractional_early else .999
    cases = {'fractional-limit': (2, [(0, 1, 1, 1), (0, 1, 1, release_time),
                                      (0, 2, 10, 10), (0, 1, 1, 1)])}
if whole:
    # At event 1 a nine-second backfill validly fits before the reservation at 10.
    # The head's reservation stays at 10 even if computation advances time to 2,
    # because the remaining running allocation ends at 10. A one-second-gap
    # case allowed the head reservation to move and did not distinguish modes.
    # All inputs and resulting expected starts are whole seconds. Both modes
    # receive the identical diagnostic delay before event 1 is delivered.
    cases = {'whole-second-boundary': (2, [(0, 1, 10, 10), (0, 1, 3, 1),
                                          (0, 2, 10, 10), (0, 1, 9, 9)])}
    os.environ['DR_EVT_FICTION_TEST_DELAY_EVENT'] = str(EPOCH + 1)
    os.environ['DR_EVT_FICTION_TEST_DELAY_SECONDS'] = '1.1'
report = {}
for name, (nodes, jobs) in cases.items():
    entry = {'jobs': jobs, 'nodes': nodes, 'runs': {},
             'input_sha256': hashlib.sha256(json.dumps(jobs).encode()).hexdigest()}
    report[name] = entry
    repeats = 3 if natural_queue_check or release_check else (5 if sys.argv[2:] == ['short'] else 1)
    modes = ('none', 'clock') if whole or natural or natural_queue or fractional_limit or fractional_early else ('none', 'clock', 'batch', 'both')
    if natural_queue_check:
        modes = ('none', 'clock', 'both')
    elif release_check:
        modes = ('clock', 'both')
    for run_index in range(repeats * len(modes)):
        controls = modes[run_index % len(modes)]
        label = controls if repeats == 1 else f'{controls}-{run_index // len(modes) + 1}'
        case = output / name / label
        case.mkdir(parents=True, exist_ok=True)
        os.environ['DR_EVT_FICTION_TIMING_CONTROLS'] = controls
        for filename in ('dr_evt_event_time', 'dr_evt_clock_audit',
                         'dr_evt_processing_delay.jsonl'):
            Path('/tmp', filename).unlink(missing_ok=True)
        rows = run_case(case, jobs, 'hybrid', total_nodes=nodes,
                        queue_depth=64, reservation_depth=32, timeout=180 if natural or natural_queue else 60,
                        event_time_validation=whole or controls != 'none')
        starts = []
        for row, job in zip(rows, jobs):
            start, finish = Decimal(row['START']), Decimal(row['FINISH'])
            assert abs(finish - start - Decimal(str(job[3]))) < Decimal('.000001')
            starts.append(str(start - Decimal(EPOCH)))
        if natural_queue_check or release_check:
            assert all(Decimal(start) == Decimal(start).to_integral_value()
                       for start in starts), 'Fractional simulated start'
        with (case / 'transitions.csv').open('w', newline='') as stream:
            writer = csv.DictWriter(stream, rows[0].keys())
            writer.writeheader()
            writer.writerows(rows)
        audit = Path('/tmp/dr_evt_clock_audit')
        result = {'starts': starts}
        if natural_queue_check or release_check:
            # Compare logical results; native wall-clock fields and Flux job IDs
            # are expected to differ across independently launched runs.
            result['logical_schedule_sha256'] = hashlib.sha256(json.dumps([
                [row['trace_idx'], row['START'], row['FINISH'], row['NODELIST']]
                for row in rows]).encode()).hexdigest()
        if natural or natural_queue:
            entry['scope'] = 'Whole-second inputs with a larger resource graph; no injected delay.'
            result['process_timing'] = json.loads((case / 'fiction-process-timing.json').read_text())
        if whole:
            delay = Path('/tmp/dr_evt_processing_delay.jsonl')
            records = [json.loads(line) for line in delay.read_text().splitlines()]
            assert len(records) == 1 and records[0]['simulation_event'] == EPOCH + 1
            for record in records:
                record['event_offset'] = record['simulation_event'] - EPOCH
                record['clock_before_offset'] = record['clock_before'] - EPOCH
                record['clock_after_offset'] = record['clock_after'] - EPOCH
            shutil.copyfile(delay, case / 'processing-delay.jsonl')
            result['diagnostic_delay'] = records
            entry['scope'] = 'Whole-second inputs; deliberately injected delivery delay, not a measurement of native computation time.'
        if controls in ('clock', 'both'):
            assert audit.exists() and audit.stat().st_size, 'Clock control inactive'
            shutil.copyfile(audit, case / 'clock-audit.txt')
            pairs = [tuple(map(int, line.split())) for line in audit.read_text().splitlines()]
            if natural_queue_check or release_check:
                event_seconds = {EPOCH + int(job[0]) for job in jobs}
                event_seconds.update(EPOCH + int(Decimal(start)) + int(job[3])
                                     for start, job in zip(starts, jobs))
                assert all(event in event_seconds for event, _ in pairs), 'Unexpected saved event time'
            result['clock_queries'] = len(pairs)
            result['queries_crossing_whole_second'] = sum(observed > event for event, observed in pairs)
            result['max_clock_seconds_ahead'] = max(observed - event for event, observed in pairs)
        if controls in ('batch', 'both'):
            run = Path((case / 'run-directory.txt').read_text().strip())
            batches = run / 'output/deterministic-batches.jsonl'
            records = [json.loads(line) for line in batches.read_text().splitlines()]
            assert records and all(not record['closed'] for record in records)
            shutil.copyfile(batches, case / 'batches.jsonl')
            result['verified_batches'] = len(records)
        result['controls'] = controls
        entry['runs'][label] = result
        (output / 'fiction-timing.json').write_text(json.dumps(report, indent=2) + '\n')
        print(name, label, starts if len(starts) < 12 else
              {'first': starts[:5], 'last': starts[-5:]}, flush=True)
