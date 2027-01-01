"""Opt-in deterministic Fiction timing; normal Fiction is unchanged.

The two original validation traces use whole-second arrivals and durations.
The strict deterministic mode rejects fractional event times. The event-time
mode preserves fractional durations and keeps Fluxion's whole-second planning.
"""
import os

strict = os.environ.get('DR_EVT_FICTION_DETERMINISTIC') == '1'
if strict or os.environ.get('DR_EVT_FICTION_EVENT_TIME') == '1':
    import json
    import math
    import subprocess
    import sys
    import time
    from pathlib import Path

    import flux
    from flux_fiction._core.engine import Simulation
    from flux_fiction._core.faketime import FakeTimeController

    advance = FakeTimeController.advance_to
    quiescent = Simulation.quiescent_cb
    # Diagnostic ablations retain both controls by default for existing callers.
    controls = os.environ.get('DR_EVT_FICTION_TIMING_CONTROLS', 'both')
    if controls not in ('none', 'clock', 'batch', 'both'):
        raise ValueError('Unknown Fiction timing control selection')
    control_clock = controls in ('clock', 'both')
    control_batch = controls in ('batch', 'both')

    def advance_batch(self, timestamp):
        event_time = self.target_time(timestamp)
        if strict and abs(event_time - round(event_time)) > 1e-6:
            raise ValueError('Deterministic validation requires whole-second events')
        advance(self, timestamp)
        if control_clock:
            temporary = Path('/tmp/dr_evt_event_time.new')
            # Match Fluxion's existing conversion to whole seconds; keep the
            # fractional event time for delivery and job durations.
            temporary.write_text(str(round(event_time) if strict else math.floor(event_time)) + '\n')
            temporary.replace('/tmp/dr_evt_event_time')
        # Diagnostic only: hold one whole-second event before delivery so
        # planning reads occur after measurable elapsed real time. Never enabled
        # by ordinary validation; this simulates delay, not native computation.
        delay_event = os.environ.get('DR_EVT_FICTION_TEST_DELAY_EVENT')
        if delay_event is not None and float(timestamp) == float(delay_event):
            delay = float(os.environ['DR_EVT_FICTION_TEST_DELAY_SECONDS'])
            if not 0 < delay <= 5:
                raise ValueError('Diagnostic event delay must be between 0 and 5 seconds')
            before = time.time()
            # A sleep inside the preloaded process can fail after a faketime
            # jump. Run the deliberate real-time delay outside libfaketime,
            # just as Fiction's own clean wall-time reader does.
            real_environment = {key: value for key, value in os.environ.items()
                                if key != 'LD_PRELOAD' and not key.startswith('FAKETIME')}
            subprocess.run([sys.executable, '-c',
                            'import sys, time; time.sleep(float(sys.argv[1]))',
                            str(delay)], env=real_environment, check=True)
            record = {'simulation_event': float(timestamp), 'delay_seconds': delay,
                      'clock_before': before, 'clock_after': time.time()}
            with Path('/tmp/dr_evt_processing_delay.jsonl').open('a') as out:
                out.write(json.dumps(record) + '\n')
        if not control_batch:
            return
        if not hasattr(self, '_validation_handle'):
            self._validation_handle = flux.Flux()
        reply = self._validation_handle.rpc('sched.validation-begin').get()
        if reply != {'validation_version': 1}:
            raise RuntimeError(f'Wrong deterministic scheduler module: {reply}')

    def record_batch(self, reply_epoch, bucket_time, span_id=None):
        if (reply_epoch == self.current_epoch
                and bucket_time == float(self.current_time)
                and not self.failed_reason):
            state = self.adapter._handle.rpc('sched.validation-state').get()
            if state['validation_version'] != 1 or state['closed']:
                raise RuntimeError(f'Unsettled deterministic batch: {state}')
            record = {'time': bucket_time, 'epoch': reply_epoch, **state}
            with (Path(self.output_dir) / 'deterministic-batches.jsonl').open('a') as out:
                out.write(json.dumps(record) + '\n')
        return quiescent(self, reply_epoch, bucket_time, span_id)

    FakeTimeController.advance_to = advance_batch
    if control_batch:
        Simulation.quiescent_cb = record_batch

    # Compose the native ownership observer with this hook. Python loads only
    # one sitecustomize.py, so adding both directories to PYTHONPATH is insufficient.
    if os.environ.get('DR_EVT_OBSERVE_RESOURCES') == '1':
        import runpy
        runpy.run_path(str(Path(__file__).parent.parent / 'resource_observer' / 'sitecustomize.py'))
