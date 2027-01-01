"""Measure whole-second allocations and execution deadlines in real Flux.

Runs real sleep commands through job-exec, without Fiction, libfaketime, timing
patches, or injected delay. An eight-second job tests deadline enforcement; a
one-second job tests Flux's adjustment for significantly delayed short starts.
Each case has two cores, two occupants, a two-core head, and one-core backfill.
"""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

import flux
from flux.job import JobspecV1, submit

root = Path(sys.argv[1])
root.mkdir(parents=True, exist_ok=True)
if (root / 'native-precision.json').exists():
    raise SystemExit('Choose a fresh output directory; a native precision report already exists.')
handle = flux.Flux()


def command(*args):
    return subprocess.check_output(['flux', *args], text=True).strip()


names = {module['name'] for module in handle.rpc('module.list').get()['mods']}
for name in ('sched-fluxion-qmanager', 'sched-fluxion-feasibility',
             'sched-fluxion-resource', 'sched-simple'):
    if name in names:
        command('module', 'remove', name)
resources = root / 'resources.json'
resources.write_text(command('R', 'encode', '--ranks=0', '--cores=0-1') + '\n')
command('resource', 'reload', '--force', str(resources))
command('module', 'load', 'sched-fluxion-resource', 'prune-filters=ALL:core',
        'subsystems=containment', 'policy=low')
command('module', 'load', 'sched-fluxion-qmanager', 'queue-policy=hybrid',
        'queue-params=queue-depth=64', 'policy-params=reservation-depth=32')
command('queue', 'start', '--all')
handle.rpc('sched.quiescent').get()
report = {'scope': 'Real Flux execution; no Fiction, libfaketime, or timing patches.',
          'libfaketime_loaded': 'faketime' in Path('/proc/self/maps').read_text(),
          'time_units': 'seconds; offsets from each case origin',
          'timestamp_source': 'job-manager start and finish events',
          'scheduler': {'policy': 'hybrid', 'queue_depth': 64,
                        'reservation_depth': 32, 'match_policy': 'low', 'cores': 2},
          'flux_version': command('--version'),
          'source_sha256': {},
          'cases': {}}
assert not report['libfaketime_loaded']
for name in ('flux-sched/resource/modules/resource_match.cpp',
             'flux-core/src/modules/job-exec/job-exec.c'):
    source = Path('/workspace') / name
    if source.exists():
        report['source_sha256'][name] = hashlib.sha256(source.read_bytes()).hexdigest()

for name, inputs in {
    'eight-second-limit': [(1, 10, 10), (1, 3, 2.2), (2, 1, .1), (1, 8, 8)],
    'one-second-limit': [(1, 1, 1), (1, 1, .3), (2, 1, .1), (1, 1, 1)],
}.items():
    # Start near a whole-second boundary so the shorter occupant releases
    # before the head's original planned second. All clocks here are real.
    now = time.time()
    target = int(now) + 1 + .04
    time.sleep(target - now)
    origin = int(target)
    identifiers = []
    for cores, limit, runtime in inputs:
        spec = JobspecV1.from_command(['sleep', str(runtime)], num_tasks=cores)
        spec.duration = limit
        identifiers.append(submit(handle, spec))
    for identifier in identifiers[:2]:
        command('job', 'wait-event', '-t', '15', str(identifier), 'start')
    handle.rpc('sched.quiescent').get()
    head_reservation = handle.rpc('sched-fluxion-resource.info', {
        'jobid': int(identifiers[2]),
    }).get()
    for identifier in identifiers:
        command('job', 'wait-event', '-t', '30', str(identifier), 'clean')
    case = {'origin': origin, 'inputs_cores_limit_runtime': inputs,
            'initial_head_reservation': head_reservation, 'jobs': []}
    for index, identifier in enumerate(identifiers):
        events = [json.loads(line) for line in
                  command('job', 'info', str(identifier), 'eventlog').splitlines()]
        allocation = json.loads(command('job', 'info', str(identifier), 'R'))
        execution = allocation['execution']
        start = next(event['timestamp'] for event in events if event['name'] == 'start')
        finish = next(event['timestamp'] for event in events if event['name'] == 'finish')
        record = {
            'job': index, 'id': int(identifier), 'requested_limit': inputs[index][1],
            'command_runtime': inputs[index][2], 'start_offset': start - origin,
            'finish_offset': finish - origin, 'run_to_finish_seconds': finish - start,
            'allocation_start_offset': execution['starttime'] - origin,
            'allocation_expiration_offset': execution['expiration'] - origin,
            'exceptions': [event for event in events if event['name'] == 'exception'],
            'reservation_annotations': [event for event in events if event['name'] == 'annotations'],
        }
        case['jobs'].append(record)
        directory = root / name
        directory.mkdir(exist_ok=True)
        (directory / f'job-{index}-events.json').write_text(json.dumps(events, indent=2) + '\n')
        (directory / f'job-{index}-R.json').write_text(json.dumps(allocation, indent=2) + '\n')
    backfill, head = case['jobs'][3], case['jobs'][2]
    reserved = head_reservation['at'] - origin
    timed_out = any(event['context'].get('type') == 'timeout'
                    for event in backfill['exceptions'])
    case['observations'] = {
        'initial_head_reservation_offset': reserved,
        'initial_head_status': head_reservation['status'],
        'backfill_timed_out': timed_out,
        'backfill_start_later_than_allocation_start': (
            backfill['start_offset'] > backfill['allocation_start_offset']),
        'backfill_start_to_finish_shorter_than_limit': (
            backfill['run_to_finish_seconds'] < backfill['requested_limit']),
        'head_start_later_than_initial_reservation': head['start_offset'] > reserved,
        'backfill_finish_later_than_initial_reservation': backfill['finish_offset'] > reserved,
    }
    report['cases'][name] = case
    (root / 'native-precision.json').write_text(json.dumps(report, indent=2) + '\n')
    print(name, [(job['job'], round(job['start_offset'], 6),
                  round(job['finish_offset'], 6),
                  [event['context'].get('type') for event in job['exceptions']])
                 for job in case['jobs']], flush=True)
    handle.rpc('sched.quiescent').get()
