"""Offset job durations to separate completions for DR_EVT/Fluxion validation.

The default offset treatment adds 0.00001 * (zero_based_job_id + 1)
seconds to each duration. This separates otherwise simultaneous completions:
DR_EVT applies all completions at one timestamp before scheduling, whereas
Fluxion can schedule between completion deliveries. Separating those times
allows DR_EVT to schedule between completions too. Unique duration offsets
do not guarantee unique completion times after job starts change.

Where an offset would exceed a job's time limit, subtract one second first.
Keep arrivals and time limits unchanged, and write identical modified jobs
for both simulators plus a manifest recording each change and input hashes.
This is a validation experiment on a modified workload; it does not suppress
normal Fiction's advancing clock or make its scheduling deterministic.
The optional whole-seconds treatment is a separate rounding experiment.
"""
import argparse
import csv
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import json
from pathlib import Path


def prepare(source, output, max_jobs=2000, treatment='offset'):
    """Write the same modified jobs for DR_EVT and Fiction, with provenance."""
    rows = []
    with source.open() as stream:
        for index, row in enumerate(csv.DictReader(stream)):
            arrival = Decimal(row.get('job_submit_time', row.get('submit_time')))
            duration = (Decimal(row['actual_runtime']) if 'actual_runtime' in row else
                        Decimal(row['actual_run_time']) if 'actual_run_time' in row else
                        Decimal(row['end_time']) - Decimal(row['begin_time']))
            nodes = int(row.get('num_nodes', row.get('nodes')))
            limit = Decimal(row['time_limit'])
            if not (arrival.is_finite() and duration.is_finite() and limit.is_finite()
                    and 0 < duration <= limit and nodes > 0):
                raise ValueError(f'Invalid source row {index + 2}')
            rows.append((arrival, index, nodes, limit, duration))
    rows.sort(key=lambda row: (row[0], row[1]))
    rows = rows[:max_jobs] if max_jobs else rows
    if not rows:
        raise ValueError('Empty trace')
    origin = rows[0][0]
    if origin != int(origin):
        raise ValueError('The native harness requires whole-second arrivals')
    jobs, changes = [], []
    for job_id, (arrival, source_row, nodes, limit, duration) in enumerate(rows):
        arrival -= origin
        if arrival != int(arrival) or limit != int(limit):
            raise ValueError('The native harness requires whole-second arrivals and limits')
        if treatment == 'offset':
            # Unique within this selected workload, including IDs beyond 1000.
            offset = Decimal('0.00001') * (job_id + 1)
            if offset >= 1:
                raise ValueError('Offset reaches one second; select fewer than 100,000 jobs')
            cut = 1 if duration + offset > limit else 0
            modified = duration - cut + offset
        elif treatment == 'whole-seconds':
            offset, cut = Decimal(0), 0
            modified = duration.to_integral_value(rounding=ROUND_HALF_UP)
        else:
            raise ValueError('Unknown treatment: ' + treatment)
        if not 0 < modified <= limit:
            raise ValueError(f'Modified job {job_id} has an invalid duration')
        jobs.append((int(arrival), nodes, int(limit), float(modified)))
        changes.append({'job_id': job_id, 'source_row': source_row,
                        'original_duration': str(duration), 'modified_duration': str(modified),
                        'offset_seconds': str(offset), 'one_second_cut': bool(cut)})
    output.mkdir(parents=True, exist_ok=True)
    trace = output / 'jobs.csv'
    with trace.open('w', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(['job_submit_time', 'num_nodes', 'time_limit', 'actual_run_time'])
        # CSV keeps the source arrivals; the replay normalizes both engines to
        # the same origin. JSON stores those normalized offsets explicitly.
        writer.writerows((int(origin) + arrival, nodes, limit, duration)
                         for arrival, nodes, limit, duration in jobs)
    (output / 'jobs.json').write_text(json.dumps(jobs, indent=2) + '\n')
    manifest = {'source_file': str(source),
                'source_sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
                'modified_sha256': hashlib.sha256(trace.read_bytes()).hexdigest(),
                'source_time_origin': str(origin), 'jobs': len(jobs), 'treatment': treatment,
                'selection': 'earliest arrivals; stable source order for ties',
                'duration_formula': ('duration - cut + 0.00001 * (zero_based_id + 1)' if
                                     treatment == 'offset' else 'nearest whole second, half up'),
                'cut_rule': 'subtract one second only if the added offset exceeds the limit',
                'jobs_cut_by_one_second': sum(change['one_second_cut'] for change in changes),
                'arrivals_and_limits_unchanged': True, 'changes': changes}
    (output / 'preparation.json').write_text(json.dumps(manifest, indent=2) + '\n')
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--max-jobs', type=int, default=2000)
    parser.add_argument('--treatment', choices=('offset', 'whole-seconds'), default='offset')
    args = parser.parse_args()
    if args.max_jobs < 0:
        parser.error('--max-jobs must be nonnegative; zero means the full trace')
    result = prepare(args.source, args.output, args.max_jobs, args.treatment)
    print(f"Prepared {result['jobs']} jobs; {result['treatment']}; "
          f"{result['jobs_cut_by_one_second']} one-second cuts")


if __name__ == '__main__':
    main()
