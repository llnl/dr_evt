"""Preflight contracts that prevent an invalid deterministic comparison."""
import tempfile
import unittest
import csv
from pathlib import Path
from unittest.mock import patch

from fiction_runner import run_case


class DeterministicPreflight(unittest.TestCase):
    def test_event_time_mode_preserves_fractional_duration(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch('fiction_runner.subprocess.Popen', side_effect=RuntimeError('test launch')):
                with self.assertRaisesRegex(RuntimeError, 'test launch'):
                    run_case(directory, [(0, 1, 10, 9.25)], 'hybrid', event_time_validation=True)
            with (Path(directory) / 'trace.csv').open() as stream:
                row = next(csv.DictReader(stream))
            self.assertEqual(row['Elapsed'], '0-00:00:09.250000')

    def test_event_time_mode_rejects_conflicting_observer(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError, 'cannot combine'):
                run_case(directory, [(0, 1, 10, 9.25)], 'hybrid',
                         event_time_validation=True, observe_reservations=True)

    def test_event_time_mode_rejects_fractional_arrivals_and_limits(self):
        for job in ((0.25, 1, 10, 9.25), (0, 1, 10.25, 9.25)):
            with self.subTest(job=job), tempfile.TemporaryDirectory() as directory:
                with self.assertRaisesRegex(ValueError, 'whole-second arrivals and limits'):
                    run_case(directory, [job], 'hybrid', event_time_validation=True)

    def test_fractional_inputs_are_rejected_before_launch(self):
        for job in ((0.25, 1, 10, 10), (0, 1, 10.25, 10), (0, 1, 10, 9.25)):
            with self.subTest(job=job), tempfile.TemporaryDirectory() as directory:
                with self.assertRaisesRegex(ValueError, 'whole-second'):
                    run_case(directory, [job], 'hybrid', deterministic=True)

    def test_other_scheduler_is_rejected_before_launch(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError, 'requires Fluxion'):
                run_case(directory, [(0, 1, 10, 10)], 'fcfs',
                         scheduler_backend='sched-simple', deterministic=True)

    def test_conflicting_observer_is_rejected_before_launch(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError, 'cannot combine'):
                run_case(directory, [(0, 1, 10, 10)], 'hybrid',
                         observe_reservations=True, deterministic=True)


if __name__ == '__main__':
    unittest.main()
