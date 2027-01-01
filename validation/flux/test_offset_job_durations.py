"""Test duration-offset preparation using small synthetic traces.

Check job ordering, distinct offsets, time-limit cuts, and invalid time origins.
Also check the validator's rounding tolerance. This tests preparation and
validation checks without running DR_EVT or Fiction.
"""
import csv
from decimal import Decimal
import json
from pathlib import Path
import tempfile
import unittest

from offset_job_durations import prepare
from test_paired import profiles_agree


class LassenPreparation(unittest.TestCase):
    def test_rounding_tolerance_does_not_hide_longer_discrepancies(self):
        expected = [[0, 1], [10, 0]]
        self.assertFalse(profiles_agree(expected, [[0, 1], [10.001, 0]]))
        self.assertTrue(profiles_agree(expected, [[0, 1], [10.001, 0]], .001))
        self.assertFalse(profiles_agree(expected, [[0, 1], [10.002, 0]], .001))
        self.assertFalse(profiles_agree(expected, [[0, 2], [10, 0]], .001))

    def test_stable_prefix_and_limits(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'source.csv'
            source.write_text('job_submit_time,begin_time,end_time,num_nodes,time_limit\n'
                              '102,102,103.25,2,3\n'
                              '100,100,101,1,1\n'
                              '100,100,102.125,3,5\n')
            manifest = prepare(source, root / 'prepared', max_jobs=2)
            with (root / 'prepared/jobs.csv').open() as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual([change['source_row'] for change in manifest['changes']], [1, 2])
            self.assertEqual([row['job_submit_time'] for row in rows], ['100', '100'])
            self.assertEqual(Decimal(rows[0]['actual_run_time']), Decimal('0.00001'))
            self.assertEqual(Decimal(rows[1]['actual_run_time']), Decimal('2.12502'))
            self.assertEqual(manifest['jobs_cut_by_one_second'], 1)
            self.assertTrue(all(0 < Decimal(row['actual_run_time']) <= Decimal(row['time_limit'])
                                for row in rows))
            self.assertEqual(json.loads((root / 'prepared/jobs.json').read_text()),
                             [[0, 1, 1, .00001], [0, 3, 5, 2.12502]])

    def test_fractional_origin_is_not_silently_truncated(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'source.csv'
            source.write_text('job_submit_time,num_nodes,time_limit,actual_run_time\n'
                              '100.5,1,5,2\n')
            with self.assertRaisesRegex(ValueError, 'whole-second arrivals'):
                prepare(source, root / 'prepared')

    def test_offsets_do_not_repeat_after_one_thousand_jobs(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'source.csv'
            source.write_text('job_submit_time,num_nodes,time_limit,actual_run_time\n'
                              + '100,1,10,10\n' * 1100)
            prepare(source, root / 'prepared', max_jobs=0)
            jobs = json.loads((root / 'prepared/jobs.json').read_text())
            self.assertEqual(len({job[3] for job in jobs}), 1100)
            self.assertTrue(all(0 < job[3] < job[2] for job in jobs))


if __name__ == '__main__':
    unittest.main()
