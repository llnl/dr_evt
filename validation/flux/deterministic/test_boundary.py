"""Exercise the real batch RPC and prove it gates allocations and releases."""
import json
from pathlib import Path
import subprocess
import sys

import flux
from flux.job import JobspecV1, submit

output = Path(sys.argv[1])
handle = flux.Flux()


def command(*args):
    return subprocess.check_output(['flux', *args], text=True).strip()


def wait(job, event):
    command('job', 'wait-event', '-t', '15', str(job), event)


def job(quantity):
    spec = JobspecV1.from_command(['true'], num_tasks=quantity)
    spec.duration = 600
    spec.setattr('system.exec.test', {})
    return submit(handle, spec)


def running():
    stats = handle.rpc('sched-fluxion-qmanager.stats-get').get()
    return sum(len(queue['scheduled_queues']['running'])
               for queue in stats['queues'].values())


names = {module['name'] for module in handle.rpc('module.list').get()['mods']}
for name in ('sched-fluxion-qmanager', 'sched-fluxion-feasibility',
             'sched-fluxion-resource', 'sched-simple'):
    if name in names:
        command('module', 'remove', name)
resources = output / 'resources.json'
resources.write_text(command('R', 'encode', '--ranks=0', '--cores=0-3') + '\n')
command('resource', 'reload', '--force', str(resources))
command('module', 'load', 'sched-fluxion-resource', 'prune-filters=ALL:core',
        'subsystems=containment', 'policy=low')
command('module', 'load', 'sched-fluxion-qmanager', 'queue-policy=hybrid',
        'queue-params=queue-depth=64', 'policy-params=reservation-depth=32')
command('queue', 'start', '--all')
handle.rpc('sched.quiescent').get()
checks = []

handle.rpc('sched.validation-begin').get()
occupants = [job(2), job(2)]
for identifier in occupants:
    wait(identifier, 'depend')
assert running() == 0, 'A job allocated inside a closed submission batch'
try:
    handle.rpc('sched.validation-begin').get()
except OSError:
    pass
else:
    raise AssertionError('Nested batch accepted')
assert handle.rpc('sched.quiescent').get()['alloc_current'] == 2
for identifier in occupants:
    wait(identifier, 'start')
checks.append('submissions gated; nested begin rejected; original two jobs start')

head, backfill = job(3), job(1)
for identifier in (head, backfill):
    wait(identifier, 'depend')
handle.rpc('sched.quiescent').get()
handle.rpc('sched.validation-begin').get()
command('cancel', str(occupants[0]))
wait(occupants[0], 'clean')
assert running() == 1, 'Backfill allocated between same-batch releases'
command('cancel', str(occupants[1]))
wait(occupants[1], 'clean')
assert running() == 0, 'Waiting jobs allocated before the batch fence'
assert handle.rpc('sched.quiescent').get()['alloc_current'] == 2
for identifier in (head, backfill):
    wait(identifier, 'start')
state = handle.rpc('sched.validation-state').get()
assert state == {'validation_version': 1, 'closed': False, 'batches': 2}, state
checks.append('two releases applied before head and backfill allocate')
command('cancel', '--all')
for identifier in (head, backfill):
    wait(identifier, 'clean')
assert handle.rpc('sched.quiescent').get()['alloc_current'] == 0
checks.append('ordinary quiescence still works outside an explicit batch')
(output / 'boundary.json').write_text(json.dumps(checks, indent=2) + '\n')
print('PASS explicit batch boundaries', flush=True)
