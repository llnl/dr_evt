"""Isolate the two validation controls using real Fluxion modules.

No trace duration is altered. The clock test holds a reservation fixed while
elapsed real time crosses an exact-fit boundary. The delivery test applies the
same two releases with and without an explicit scheduling boundary. These tests
establish mechanism effects; they do not establish improved Lassen agreement.
"""
import json
from pathlib import Path
import subprocess
import sys
import time

import flux
from flux.job import JobID, JobspecV1, submit

output = Path(sys.argv[1])
output.mkdir(parents=True, exist_ok=True)
handle = flux.Flux()
clock = Path('/tmp/dr_evt_event_time')
clock.unlink(missing_ok=True)


def command(*args):
    return subprocess.check_output(['flux', *args], text=True).strip()


def reset(cores, manager=False):
    names = {module['name'] for module in handle.rpc('module.list').get()['mods']}
    for name in ('sched-fluxion-qmanager', 'sched-fluxion-feasibility',
                 'sched-fluxion-resource', 'sched-simple'):
        if name in names:
            command('module', 'remove', name)
    resources = output / 'resources.json'
    resources.write_text(command('R', 'encode', '--ranks=0',
                                 f'--cores=0-{cores - 1}') + '\n')
    command('resource', 'reload', '--force', str(resources))
    command('module', 'load', 'sched-fluxion-resource', 'prune-filters=ALL:core',
            'subsystems=containment', 'policy=low')
    if manager:
        command('module', 'load', 'sched-fluxion-qmanager', 'queue-policy=hybrid',
                'queue-params=queue-depth=64', 'policy-params=reservation-depth=32')
        command('queue', 'start', '--all')
        handle.rpc('sched.quiescent').get()


def spec(quantity, duration):
    job = JobspecV1.from_command(['true'], num_tasks=quantity)
    job.duration = duration
    job.setattr('system.exec.test', {})
    return job


def match(identifier, quantity, duration, action):
    return handle.rpc('sched-fluxion-resource.match', {
        'cmd': action, 'jobid': identifier,
        'jobspec': spec(quantity, duration).dumps(),
    }).get()


reset(2)
event = int(time.time())
clock.write_text(f'{event}\n')
occupant = match(1, 1, 20, 'allocate')
reservation = match(2, 2, 10, 'allocate_orelse_reserve')
assert occupant['at'] == event, occupant
assert reservation['at'] == event + 20, reservation
handle.rpc('sched-fluxion-resource.cancel', {'jobid': 1}).get()
# Deliberately cross whole seconds while keeping the reservation unchanged.
time.sleep(2.1)
fixed = match(3, 1, 20, 'without_allocating')
assert fixed['at'] == event, fixed
clock.unlink()
try:
    match(4, 1, 20, 'without_allocating')
except OSError as error:
    assert error.errno == 16, error  # EBUSY: no fit before the reservation.
else:
    raise AssertionError('Advancing-clock exact-fit control unexpectedly fitted')
report = {'clock': {
    'event_time': event, 'reservation_start': reservation['at'],
    'backfill_limit_seconds': 20, 'elapsed_delay_seconds': 2.1,
    'event_time_control': 'fits', 'advancing_clock_control': 'does not fit',
    'same_reservation_and_job_limit': True,
}}


def wait(identifier, event_name):
    command('job', 'wait-event', '-t', '15', str(identifier), event_name)


def running():
    stats = handle.rpc('sched-fluxion-qmanager.stats-get').get()
    return {int(JobID(identifier)) for queue in stats['queues'].values()
            for identifier in queue['scheduled_queues']['running']}


report['release_delivery'] = {}
for gated in (False, True):
    reset(4, manager=True)
    occupants = [submit(handle, spec(2, 600)) for _ in range(2)]
    for identifier in occupants:
        wait(identifier, 'start')
    head = submit(handle, spec(4, 600))
    backfill = submit(handle, spec(1, 60))
    for identifier in (head, backfill):
        wait(identifier, 'depend')
    handle.rpc('sched.quiescent').get()
    if gated:
        handle.rpc('sched.validation-begin').get()
    command('cancel', str(occupants[0]))
    wait(occupants[0], 'clean')
    if not gated:
        handle.rpc('sched.quiescent').get()
        wait(backfill, 'start')
    after_first = running()
    assert (int(backfill) in after_first) == (not gated), after_first
    command('cancel', str(occupants[1]))
    wait(occupants[1], 'clean')
    if gated:
        assert not running(), 'Allocation occurred before the delivery fence'
    handle.rpc('sched.quiescent').get()
    if gated:
        wait(head, 'start')
    after_second = running()
    assert (int(head) in after_second) == gated, after_second
    assert (int(backfill) in after_second) == (not gated), after_second
    report['release_delivery']['gated' if gated else 'ungated'] = {
        'backfill_started_after_first_release': int(backfill) in after_first,
        'head_started_after_second_release': int(head) in after_second,
        'occupant_core_counts': [2, 2], 'head_cores': 4, 'backfill_cores': 1,
        'occupant_limits_seconds': [600, 600],
        'head_limit_seconds': 600, 'backfill_limit_seconds': 60,
    }
    command('cancel', '--all')
    for identifier in (head, backfill):
        wait(identifier, 'clean')
    handle.rpc('sched.quiescent').get()

report['scope'] = ('Native mechanism controls with unchanged job limits; '
                   'sequential release delivery models the interval between '
                   'two same-event completions. This does not measure a '
                   'Lassen matching improvement or exercise Fiction delivery.')
(output / 'timing-effects.json').write_text(json.dumps(report, indent=2) + '\n')
print('PASS isolated clock and release-delivery effects', flush=True)
