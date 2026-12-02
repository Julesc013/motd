#!/usr/bin/env python3
"""System collector regressions: kernel CPU count and bounded model parsing."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'workshop-motd.sh'
FIXTURE = ROOT / 'tests/fixtures/workshop'


class SystemTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='motd-system-')
        self.path = Path(self.temp.name)
        self.data = self.path / 'fixture'
        shutil.copytree(FIXTURE, self.data)

    def tearDown(self):
        self.temp.cleanup()

    def collect(self, hardware=True):
        source = SCRIPT.read_text()
        definitions = source[source.index('set +e +u\n'):source.index('\nif ((BASH_VERSINFO[0]')]
        program = self.path / 'collect.sh'
        program.write_text(definitions + '\n' + r'''
WM_FIXTURE=$1; WM_PROC=$1/proc; WM_PASSWD=$1/passwd; SHOW_HARDWARE=$2
wm_collect_system
printf '%s\n%s\n' "$WM_CORES" "$WM_CPU_MODEL"
''')
        result = subprocess.run(['bash', str(program), str(self.data), 'true' if hardware else 'false'],
                                capture_output=True, text=True, timeout=4,
                                env=dict(os.environ, LC_ALL='C', TERM='dumb'))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, '')
        count, model = result.stdout.splitlines()
        return int(count), model

    def cpu_stat(self, ids):
        (self.data / 'proc/stat').write_text('cpu 1 2 3 4\n' +
            ''.join(f'cpu{i} 1 2 3 4\n' for i in ids) + 'intr 123 456\nprocesses 98765\n')

    def test_kernel_cpu_count_handles_sparse_ids_and_ignores_other_statistics(self):
        self.cpu_stat((0, 2, 7))
        self.assertEqual(self.collect(), (3, 'Workshop CPU fixture'))

    def test_missing_stat_falls_back_to_complete_cpuinfo_count(self):
        (self.data / 'proc/stat').unlink(missing_ok=True)
        self.assertEqual(self.collect(), (16, 'Workshop CPU fixture'))

    def test_stat_without_cpu_rows_falls_back_to_cpuinfo(self):
        (self.data / 'proc/stat').write_text('cpu 1 2 3 4\nintr 999\n')
        self.assertEqual(self.collect(), (16, 'Workshop CPU fixture'))

    def test_model_can_precede_processor_rows_and_keeps_first_value(self):
        self.cpu_stat((0, 1))
        (self.data / 'proc/cpuinfo').write_text('Hardware : ARM fixture\nprocessor : 0\nmodel name : later model\n')
        self.assertEqual(self.collect(), (2, 'ARM fixture'))

    def test_missing_model_does_not_lose_known_cpu_count(self):
        self.cpu_stat((0, 1, 2, 3))
        (self.data / 'proc/cpuinfo').write_text('processor : 0\nfeatures : none\n')
        self.assertEqual(self.collect(), (4, 'unknown'))

    def test_empty_model_field_keeps_searching_for_a_value(self):
        self.cpu_stat((0, 1))
        (self.data / 'proc/cpuinfo').write_text('model name:\nprocessor : 0\nHardware : ARM fixture\n')
        self.assertEqual(self.collect(), (2, 'ARM fixture'))

    def test_missing_cpuinfo_keeps_kernel_count(self):
        self.cpu_stat((0, 1))
        (self.data / 'proc/cpuinfo').unlink()
        self.assertEqual(self.collect(), (2, 'unknown'))

    def test_disabled_hardware_does_not_open_cpu_sources(self):
        for filename in ('cpuinfo', 'stat'):
            path = self.data / 'proc' / filename
            path.unlink(missing_ok=True)
            os.mkfifo(path)
        # Reading either FIFO would block and fail the subprocess deadline.
        self.assertEqual(self.collect(hardware=False), (0, 'unknown'))


if __name__ == '__main__':
    unittest.main(verbosity=2)
