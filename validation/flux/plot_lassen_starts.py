"""Plot paired Lassen job starts in Fiction's start order."""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('report', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--preparation', type=Path,
                        help='Trace modification manifest to retain with the figures')
    args = parser.parse_args()
    report = json.loads(args.report.read_text())
    observed, reference = report['dr_evt_schedule'], report['reference_schedule']
    if len(observed) != len(reference) or not observed:
        raise ValueError('Expected two complete schedules')
    order = sorted(range(len(reference)), key=lambda i: (reference[i]['start'], i))
    starts = [np.array([schedule[i]['start'] for i in order]) for schedule in (observed, reference)]
    difference = np.abs(starts[0] - starts[1])
    args.output.mkdir(parents=True, exist_ok=True)
    figure, axis = plt.subplots(figsize=(12, 5), layout='constrained')
    for values, label, color, style in zip(starts, ('DR_EVT placement', 'Fiction / Fluxion'),
                                         ('#2369bd', '#d77718'), ('-', '--')):
        axis.plot(np.arange(1, len(order) + 1), values / 3600,
                  label=label, color=color, linestyle=style, linewidth=1.4)
    axis.set(xlabel='Job position in Fiction start order', ylabel='Job start time (hours)',
             title=f"Modified Lassen durations · {len(order):,} jobs · "
                   f"hybrid backfill R={report['reservation_depth']}, Q={report['reference_queue_depth']}\n"
                   'Normal Fiction clock · lonodex / low node order')
    axis.legend(loc='upper left')
    axis.grid(alpha=0.2)
    for extension in ('png', 'svg', 'pdf'):
        figure.savefig(args.output / f'job-start-times.{extension}', dpi=170)
    plt.close(figure)
    summary = {
        'jobs': len(order), 'same_start_at_millisecond_precision': int(np.sum(
            np.round(starts[0], 3) == np.round(starts[1], 3))),
        'within_one_minute': int(np.sum(difference <= 60)),
        'within_ten_minutes': int(np.sum(difference <= 600)),
        'mean_absolute_difference_seconds': float(difference.mean()),
        'maximum_absolute_difference_seconds': float(difference.max()),
        'job_order': order, 'dr_evt_starts_seconds': starts[0].tolist(),
        'fiction_starts_seconds': starts[1].tolist(),
        'fiction_clock': 'normal',
    }
    if args.preparation:
        preparation = json.loads(args.preparation.read_text())
        summary['trace_modification'] = {name: preparation[name] for name in (
            'source_sha256', 'modified_sha256', 'treatment', 'duration_formula',
            'jobs_cut_by_one_second', 'arrivals_and_limits_unchanged')}
    (args.output / 'start-time-comparison.json').write_text(json.dumps(summary, indent=2) + '\n')
    (args.output / 'README.md').write_text(f'''# Modified Lassen start-time comparison

DR_EVT placement `low` and normal Fiction/Fluxion `lonodex` ran the same
{len(order):,} modified jobs on 756 whole nodes, with hybrid R={report['reservation_depth']}/Q={report['reference_queue_depth']} and no release delay.

| Job-start comparison | Result |
|---|---:|
| Same start at millisecond precision | {summary['same_start_at_millisecond_precision']:,}/{len(order):,} ({100 * summary['same_start_at_millisecond_precision'] / len(order):.2f}%) |
| Within one minute | {summary['within_one_minute']:,}/{len(order):,} ({100 * summary['within_one_minute'] / len(order):g}%) |
| Within ten minutes | {summary['within_ten_minutes']:,}/{len(order):,} ({100 * summary['within_ten_minutes'] / len(order):g}%) |
| Mean absolute difference | {difference.mean():.4f} s |
| Maximum absolute difference | {difference.max():,.3f} s |

Durations include `0.00001 * (zero_based_job_id + 1)` seconds to separate tied
completions. A one-second cut keeps jobs within their limits where needed. Arrivals and
limits are unchanged. See [preparation](../prepared/preparation.json) for every
change and the source and modified hashes. Distinct offsets do not guarantee
distinct completion times after starts change.

The original run had 1,351 matching starts. Normal Fiction's advancing clock
still varies with processing time, so this single comparison cannot assign all
the improvement to offsets. Event-time planning and batch fencing were not
used; native queue-depth accounting is unchanged.

[The plot](job-start-times.png) shows DR_EVT in blue and Fiction in orange,
with jobs ordered by Fiction's starts. The DR_EVT curve can dip when start
orders differ. Matching starts use rounded millisecond values; some duration
offsets are smaller than that precision. PDF and SVG copies are also available.
[Results and plot arrays](start-time-comparison.json) retain the numerical data.

Both schedules include all {len(order):,} jobs. Audit results are in
[the paired report](../validation/paired-report.json).
Optional reservation snapshots were skipped after their lookups caused an
earlier attempt to time out. Resource/job CSV audits allow discrepancies only
within contiguous windows of at most one millisecond. These settings are
recorded in [the run manifest](../validation/workload.json).
''')


if __name__ == '__main__':
    main()
