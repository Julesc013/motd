"""Benchmark evidence must distinguish quiet output from a verified full scan."""
import importlib.util
import json
from pathlib import Path
import subprocess
import unittest
from unittest import mock

SPEC = importlib.util.spec_from_file_location('motd_benchmark_test', Path(__file__).resolve().parents[1] / 'tools/stress_benchmark.py')
BENCH = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(BENCH)


class Evidence(unittest.TestCase):
    def test_quiet_timed_output_does_not_claim_complete_collection(self):
        result = subprocess.CompletedProcess([], 0, b'ordinary dashboard\n\n', b'')
        with mock.patch.object(BENCH.subprocess, 'run', return_value=result):
            row, _ = BENCH.measure([], {})
        self.assertIsNone(row['partial'])
        self.assertIsNone(row['io_seen'])
        self.assertIsNone(row['io_readable'])
        summary = BENCH.summarize([row])
        self.assertEqual(summary['complete_io_runs'], 0)
        self.assertEqual(summary['status_unknown_runs'], 1)

    def test_profile_proves_observations_and_preserves_partial_status(self):
        for partial in (0, 1):
            with self.subTest(partial=partial):
                stats = dict(partial=partial, seen=1003, io_readable=999)
                error = ('# process_stats\t' + json.dumps(stats) + '\n').encode()
                result = subprocess.CompletedProcess([], 0, b'quiet dashboard\n\n', error)
                with mock.patch.object(BENCH.subprocess, 'run', return_value=result):
                    row, _ = BENCH.measure([], {})
                self.assertIs(row['partial'], bool(partial))
                self.assertEqual((row['io_readable'], row['io_seen']), (999, 1003))
                self.assertEqual(row['process_stats'], stats)


if __name__ == '__main__':
    unittest.main()
