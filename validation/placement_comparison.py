"""Run and audit DR_EVT's exact-placement validation driver.

This module is shared by native scheduler harnesses.  It sends a normalized
whole-node workload to ``test_flux_placement_driver`` (the driver exercises the
main Simulation implementation despite its historical name), captures exact
allocations and reservation snapshots, and returns a scheduler-neutral record.
Inputs are ``(submit, nodes, limit, runtime)`` tuples.  Outputs contain one
schedule entry per input job plus the driver's transition snapshots.

It also provides the benchmark path: ``time_simulator`` runs the plain DR_EVT
simulator once, writing only its schedule, and ``placement_command`` converts a
capacity command to the placement driver's settings.
"""
import csv
import json
import os
from pathlib import Path
import subprocess
import time

# Capacity options that placement rejects. The placement driver leaves the
# corresponding settings at their defaults: exact planning times and no
# per-pass accounting.
CAPACITY_ONLY = {'--per_pass_accounting': 0, '--planning_time_resolution': 1,
                 '--planning_horizon': 1}


def placement_command(command):
    """Convert a capacity simulator command to the placement driver's settings.

    Drops the capacity-only options and selects placement with low node order;
    the driver leaves every other setting at its default.
    """
    result, skip = [], 0
    for arg in command:
        if skip:
            skip -= 1
        elif arg in CAPACITY_ONLY:
            skip = CAPACITY_ONLY[arg]
        else:
            result.append(arg)
    return result + ['--resource_model', 'placement', '--placement_order', 'low']


def time_simulator(command, outfile, timeout=900):
    """Run one simulator command, timed, writing only its schedule.

    The schedule goes to ``outfile`` and the resource trace to the null device.
    Returns the command as run, start/end times per job, and elapsed seconds.
    """
    command = list(command)
    command[command.index('--outfile') + 1] = str(outfile)
    command[command.index('--resource_trace') + 1] = os.devnull
    started = time.perf_counter()
    subprocess.run(command, check=True, stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL, timeout=timeout)
    elapsed = time.perf_counter() - started
    with Path(outfile).open() as stream:
        schedule = [[float(row['begin_time']), float(row['end_time'])]
                    for row in csv.DictReader(stream)]
    return command, schedule, elapsed


def audit_schedule(jobs, schedule, capacity):
    """Audit exact exclusive-node ownership and return normalized allocations."""
    if len(jobs) != len(schedule):
        raise AssertionError('placement schedule job count differs from input')
    intervals = {node: [] for node in range(capacity)}
    normalized = []
    for index, (job, record) in enumerate(zip(jobs, schedule)):
        submit, quantity, _, runtime = job
        nodes = sorted(record['node_ids'])
        if (record['job'] != index or record['start'] < submit or
                record['finish'] - record['start'] != runtime or
                len(nodes) != quantity or len(set(nodes)) != quantity or
                any(type(node) is not int or not 0 <= node < capacity for node in nodes)):
            raise AssertionError(('invalid exact placement', index, record))
        for node in nodes:
            for start, finish in intervals[node]:
                if record['start'] < finish and start < record['finish']:
                    raise AssertionError(('overlapping exact placement', node, index))
            intervals[node].append((record['start'], record['finish']))
        normalized.append({'start': record['start'], 'end': record['finish'],
                           'nodes': quantity, 'node_ids': nodes})
    return normalized


def run_dr_evt_placement(directory, jobs, driver, capacity, policy='hybrid',
                         reservations=32, order='low', timeout=900,
                         backfill_interval=0, queue_depth=0,
                         priority_policy='fcfs'):
    """Execute one placement run and retain its command protocol and output."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=False)
    if policy not in ('none', 'easy', 'hybrid', 'conservative'):
        raise ValueError('unsupported placement policy: ' + policy)
    if order not in ('low', 'high'):
        raise ValueError('placement order must be low or high')
    if priority_policy not in ('fcfs', 'fcfs_1s_evt_group'):
        raise ValueError('unsupported placement priority: ' + priority_policy)
    slots = {'none': 0, 'easy': 1, 'hybrid': reservations,
             'conservative': len(jobs)}[policy]
    strict = int(policy == 'none')
    request = f'{capacity} {slots} {strict} {order} {len(jobs)}\n'
    request += ''.join(' '.join(map(str, job)) + '\n' for job in jobs)
    command = [str(Path(driver).resolve()), '--exact-only', '--queue-depth',
               str(queue_depth), '--backfill-interval', str(backfill_interval),
               '--priority-policy', priority_policy]
    (directory / 'command.json').write_text(json.dumps(command, indent=2) + '\n')
    (directory / 'request.txt').write_text(request)
    started = time.perf_counter()
    result = subprocess.run(command, input=request, text=True, capture_output=True,
                            timeout=timeout)
    elapsed = time.perf_counter() - started
    (directory / 'stdout.jsonl').write_text(result.stdout)
    (directory / 'stderr.log').write_text(result.stderr)
    if result.returncode:
        raise RuntimeError(f'placement driver exited {result.returncode}: {result.stderr}')
    records = [json.loads(line) for line in result.stdout.splitlines()]
    schedule = sorted((row['schedule'] for row in records if 'schedule' in row),
                      key=lambda row: row['job'])
    snapshots = [row['snapshot'] for row in records if 'snapshot' in row]
    normalized = audit_schedule(jobs, schedule, capacity)
    report = {'resource_model': 'placement', 'policy': policy,
              'reservation_depth': slots, 'placement_order': order,
              'backfill_interval_seconds': backfill_interval,
              'backfill_queue_depth': queue_depth,
              'priority_policy': priority_policy,
              'elapsed_seconds': elapsed, 'schedule': normalized,
              'snapshots': snapshots}
    (directory / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    return normalized, snapshots, elapsed
