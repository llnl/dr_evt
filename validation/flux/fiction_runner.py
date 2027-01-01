"""Run reproducible policy cases through the real reference backend."""
import csv
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import signal
import subprocess
import time
import uuid

EPOCH = 1700000000
CAPACITY = 4


def duration_text(seconds):
    """Fiction's D-HH:MM:SS format, preserving durations beyond 24 hours."""
    whole, fraction = divmod(round(seconds * 1_000_000), 1_000_000)
    days, remainder = divmod(whole, 86400)
    hours, remainder = divmod(remainder, 3600)
    minutes, seconds = divmod(remainder, 60)
    suffix = f'.{fraction:06}' if fraction else ''
    return f'{days}-{hours:02}:{minutes:02}:{seconds:02}{suffix}'


def run_case(case, jobs, policy, queue_depth=100, reservation_depth=None, timeout=120,
             match_policy='lonodex', total_nodes=CAPACITY, scheduler_backend='fluxion',
             observe_reservations=False, deterministic=False, event_time_validation=False):
    """Return raw transition rows, ordered by input job index.

    Jobs are (submission offset, nodes, time limit, actual runtime).
    Each node has one core; jobs own complete nodes. Priorities are equal,
    and runtime estimates are the submitted limits.
    observe_reservations captures native allocations and future reservations
    at quiescent boundaries; it is available only with Fluxion.
    deterministic requires the test-only clock/batch modules and whole-second
    inputs. It changes the validation reference, not the production scheduler.
    event_time_validation uses those modules with unchanged fractional runtimes;
    Fluxion still plans in whole seconds, so this does not align planning precision.
    """
    case = Path(case)
    if scheduler_backend not in ('fluxion', 'sched-simple'):
        raise ValueError(f'Unknown scheduler backend: {scheduler_backend}')
    if scheduler_backend == 'sched-simple' and (policy != 'fcfs' or reservation_depth):
        raise ValueError('sched-simple supports FCFS without backfill')
    if observe_reservations and scheduler_backend != 'fluxion':
        raise ValueError('Reservation snapshots require Fluxion')
    controlled_timing = deterministic or event_time_validation
    if controlled_timing:
        if scheduler_backend != 'fluxion':
            raise ValueError('Deterministic validation requires Fluxion')
        if observe_reservations:
            raise ValueError('Deterministic validation cannot combine reservation observers')
        if deterministic and any(value != round(value) for job in jobs
               for value in (job[0], job[2], job[3])):
            raise ValueError('Deterministic validation requires whole-second inputs')
        if event_time_validation and any(value != round(value) for job in jobs
                                        for value in (job[0], job[2])):
            raise ValueError('Event-time validation requires whole-second arrivals and limits')
    case.mkdir(parents=True, exist_ok=True)
    trace = case / 'trace.csv'
    with trace.open('w', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(['JobID', 'NNodes', 'NCPUS', 'Timelimit', 'Submit', 'Elapsed'])
        for jobid, (arrival, nodes, limit, actual) in enumerate(jobs):
            submitted = datetime.fromtimestamp(EPOCH + arrival, timezone.utc).strftime(
                '%Y-%m-%dT%H:%M:%S')
            writer.writerow([jobid, nodes, nodes, duration_text(limit),
                             submitted, duration_text(actual)])
    queue = {'queue-policy': policy, 'queue-params': f'queue-depth={queue_depth}'}
    if reservation_depth is not None:
        queue['policy-params'] = f'reservation-depth={reservation_depth}'
    scheduler = case / 'scheduler.json'
    scheduler_config = {
        'sched-fluxion-resource': {'match-policy': match_policy, 'subsystems': 'containment',
                                  'prune-filters': 'ALL:core'},
        'sched-fluxion-qmanager': queue,
    } if scheduler_backend == 'fluxion' else {'sched-simple': {'queue-depth': queue_depth}}
    scheduler.write_text(json.dumps(scheduler_config, indent=2) + '\n')
    config = case / 'config.toml'
    config.write_text('\n'.join([
        '[flux_fiction]', f'job_traces = {json.dumps(str(trace))}',
        f'config_json = {json.dumps(str(scheduler))}',
        f'nnodes = {total_nodes}', 'ncpus = 1', 'ngpus = 0', 'backend = "flux"',
        'exclusive = true', 'account_system_latency = false',
        'quiescent_accumulation_window = 0.0', 'batch_job_starts = true',
        'make_plots = false', 'jobtap_logging = true', 'quiet = true', '',
    ]))
    run_dir = case / ('run-' + uuid.uuid4().hex[:12])
    (case / 'run-directory.txt').write_text(str(run_dir) + '\n')
    environment = os.environ.copy()
    if controlled_timing:
        support = Path(__file__).parent / 'deterministic'
        environment['PYTHONPATH'] = str(support) + ':' + environment.get('PYTHONPATH', '')
        environment['DR_EVT_FICTION_DETERMINISTIC' if deterministic
                    else 'DR_EVT_FICTION_EVENT_TIME'] = '1'
    if scheduler_backend == 'sched-simple' or observe_reservations:
        support = Path(__file__).parent
        environment['PYTHONPATH'] = (str(support / 'resource_observer') + ':' + str(support)
                                     + ':' + environment.get('PYTHONPATH', ''))
    if scheduler_backend == 'sched-simple':
        environment['DR_EVT_FICTION_SCHEDULER'] = 'sched-simple'
    if observe_reservations:
        environment.pop('DR_EVT_FICTION_SCHEDULER', None)
        environment['DR_EVT_OBSERVE_RESOURCES'] = '1'
        environment['DR_EVT_OBSERVE_RESERVATIONS'] = '1'
    with (case / 'run.log').open('w') as log:
        started = time.perf_counter()
        with subprocess.Popen(['flux-fiction-run', str(config), '--run-dir', str(run_dir)],
                              stdout=log, stderr=subprocess.STDOUT,
                              env=environment,
                              start_new_session=True) as process:
            try:
                status = process.wait(timeout=timeout)
            except BaseException:
                # A timed-out emulator can leave its broker and scheduling
                # daemons running. Terminate this run's entire process group.
                try:
                    os.killpg(process.pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    pass
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                process.wait()
                raise
            if status:
                raise subprocess.CalledProcessError(status, process.args)
        (case / 'fiction-process-timing.json').write_text(json.dumps({
            'elapsed_seconds': time.perf_counter() - started,
            'scope': 'flux-fiction-run process launch through exit',
            'scheduler_backend': scheduler_backend,
            'deterministic_validation': deterministic,
            'event_time_validation': event_time_validation,
        }, indent=2) + '\n')
    with (run_dir / 'output/job_transitions.csv').open() as stream:
        transitions = sorted(csv.DictReader(stream), key=lambda row: int(row['trace_idx']))
    if [int(row['trace_idx']) for row in transitions] != list(range(len(jobs))):
        raise AssertionError(('missing/duplicate reference transitions', transitions))
    return transitions
