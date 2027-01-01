"""Run unchanged private traces or small public controls in normal/modified Fiction."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import shutil
import sys

sys.path.insert(0, '/validation')
from fiction_runner import run_case


parser = argparse.ArgumentParser()
parser.add_argument('case')
parser.add_argument('mode', choices=['normal', 'deterministic'])
parser.add_argument('output', type=Path)
args = parser.parse_args()
args.output.mkdir(parents=True, exist_ok=True)
if args.case in ('tuo_s1', 'tuo_9_9'):
    source = Path('/b') / f'{args.case}_5h.csv'
    rows = list(csv.DictReader(source.open()))
    start = int(rows[0]['job_submit_time'])
    jobs = [(int(row['job_submit_time']) - start, int(row['num_nodes']),
             int(row['time_limit']), int(row['actual_run_time'])) for row in rows]
    options = {'total_nodes': 1098, 'queue_depth': 1024, 'reservation_depth': 128}
    input_hash = hashlib.sha256(source.read_bytes()).hexdigest()
else:
    controls = {
        # Different releases at the same timestamp, and waiting backfill.
        'ties': [(0, 2, 80, 70), (0, 2, 90, 70), (0, 3, 10, 10), (0, 1, 50, 50)],
        'early': [(0, 3, 100, 30), (0, 4, 20, 20), (0, 1, 10, 10), (30, 1, 5, 5)],
        'long': [(0, 4, 90000, 86401), (0, 4, 10, 10)],
        'q1': [(0, 4, 20, 10)] + [(0, 1, 5, 5)] * 8,
    }
    jobs = controls[args.case]
    options = {'total_nodes': 4, 'queue_depth': 1 if args.case == 'q1' else 64,
               'reservation_depth': 32}
    input_hash = hashlib.sha256(json.dumps(jobs).encode()).hexdigest()

deterministic = args.mode == 'deterministic'
for name in ('dr_evt_event_time', 'dr_evt_clock_audit'):
    Path('/tmp', name).unlink(missing_ok=True)
case = args.output / args.case
transitions = run_case(case, jobs, 'hybrid', deterministic=deterministic,
                       timeout=1600 if args.case.startswith('tuo_') else 60, **options)
with (args.output / 'transitions.csv').open('w', newline='') as out:
    writer = csv.DictWriter(out, transitions[0].keys())
    writer.writeheader()
    writer.writerows(transitions)
if deterministic:
    audit = Path('/tmp/dr_evt_clock_audit')
    if not audit.exists() or not audit.read_text().strip():
        raise AssertionError('Resource clock patch was not active')
    shutil.copyfile(audit, args.output / 'clock-audit.txt')
    run_directory = Path((case / 'run-directory.txt').read_text().strip())
    batches = run_directory / 'output/deterministic-batches.jsonl'
    if not batches.exists() or not batches.read_text().strip():
        raise AssertionError('No verified scheduler batch boundaries')
    shutil.copyfile(batches, args.output / 'batches.jsonl')

for row, job in zip(transitions, jobs):
    duration = float(row['FINISH']) - float(row['START'])
    if abs(duration - job[3]) > 1e-6:
        raise AssertionError(('Changed duration', row, job))
    if deterministic and abs(float(row['START']) - round(float(row['START']))) > 1e-6:
        raise AssertionError(('Fractional start breaks precision contract', row))
(args.output / 'input.json').write_text(json.dumps({
    'sha256': input_hash, 'jobs': jobs, 'options': options,
    'original_durations': True, 'deterministic': deterministic,
}, indent=2) + '\n')
print('done', flush=True)
