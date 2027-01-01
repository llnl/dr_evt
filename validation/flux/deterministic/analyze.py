"""Compare raw per-job starts and runtime; do not regroup identical jobs."""
import argparse
import csv
import json
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument('reference', type=Path, help='DR_EVT job-indexed start/node JSON')
parser.add_argument('runs', type=Path, nargs='+')
parser.add_argument('--already-running', type=int, default=0)
parser.add_argument('--output', type=Path, required=True)
args = parser.parse_args()
reference = json.loads(args.reference.read_text())
reports = []
input_hash = None
for run in args.runs:
    configuration = json.loads((run / 'input.json').read_text())
    if input_hash is not None and input_hash != configuration['sha256']:
        raise AssertionError('The compared runs used different inputs')
    input_hash = configuration['sha256']
    rows = sorted(csv.DictReader((run / 'transitions.csv').open()),
                  key=lambda row: int(row['trace_idx']))
    if len(rows) != len(reference):
        raise AssertionError('Reference and replay job counts differ')
    differences = []
    for index, row in enumerate(rows):
        if int(row['trace_idx']) != index:
            raise AssertionError('Missing or duplicated trace ID')
        if index >= args.already_running:
            differences.append(abs(reference[str(index)][0]
                                   - (float(row['START']) - 1700000000)))
    case = next(path for path in run.iterdir()
                if path.is_dir() and (path / 'fiction-process-timing.json').exists())
    timing = json.loads((case / 'fiction-process-timing.json').read_text())
    report = {'run': run.name, 'waiting_jobs': len(differences),
              'starts_within_0.0001_seconds': sum(delta < 0.0001 for delta in differences),
              'max_start_difference_seconds': max(differences, default=0),
              'process_runtime_seconds': timing['elapsed_seconds'],
              'deterministic': configuration['deterministic']}
    if configuration['deterministic']:
        audit = [tuple(map(int, line.split()))
                 for line in (run / 'clock-audit.txt').read_text().splitlines()]
        batches = [json.loads(line) for line in (run / 'batches.jsonl').read_text().splitlines()]
        if not audit or not batches or any(batch['closed'] for batch in batches):
            raise AssertionError('Missing clock evidence or an unsettled event batch')
        if [batch['batches'] for batch in batches] != list(range(1, len(batches) + 1)):
            raise AssertionError('Skipped or repeated event batch')
        report['verified_batches'] = len(batches)
        report['clock_audit_records'] = len(audit)
        report['max_virtual_clock_advance_seconds'] = max(observed - event for event, observed in audit)
    reports.append(report)
args.output.write_text(json.dumps({'input_sha256': input_hash, 'runs': reports}, indent=2) + '\n')
print(json.dumps(reports, indent=2))
