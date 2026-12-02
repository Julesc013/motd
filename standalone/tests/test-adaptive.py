#!/usr/bin/env python3
"""Adaptive row-count and actionable-fallback contracts for the shipped MOTD."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'workshop-motd.sh'
FIXTURE = ROOT / 'tests/fixtures/workshop'


class AdaptiveTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='motd-adaptive-')
        self.path = Path(self.temp.name)
        self.data = self.path / 'fixture'
        shutil.copytree(FIXTURE, self.data)

    def tearDown(self):
        self.temp.cleanup()

    def run_motd(self, *args, success=True):
        env = dict(os.environ, TERM='xterm-256color', LC_ALL='C.UTF-8')
        p = subprocess.run(['bash', str(SCRIPT), '--show', '--fixture', str(self.data),
                            '--width', '80', '--plain', *args],
                           capture_output=True, text=True, env=env, timeout=5)
        self.assertEqual(p.returncode == 0, success, p.stderr)
        if success:
            self.assertEqual(p.stderr, '')
        return p.stdout

    def process_fixture(self, count, zero=False):
        for path in (self.data / 'proc').iterdir():
            if path.is_dir() and path.name.isdigit():
                shutil.rmtree(path)
        uptime = int((self.data / 'proc/uptime').read_text().split('.')[0])
        source = (FIXTURE / 'proc/2140/stat').read_text()
        rows = []
        for i in range(count):
            pid, name = 10001 + i, 'job%02d' % (i + 1)
            cpu, ram, rate = (0, 0, 0) if zero else (i + 1, count - i, i + 1)
            rows.append('%d 1000 %d.0 %d 120 %s\n' % (pid, cpu, ram * 1024, name))
            directory = self.data / 'proc' / str(pid)
            directory.mkdir()
            # The existing fixture uses a 120-second age and 100 clock ticks.
            fields = source.split(') ', 1)[1].split()
            fields[19] = str((uptime - 120) * 100)
            (directory / 'stat').write_text('%d (%s) %s\n' % (pid, name, ' '.join(fields)))
            (directory / 'status').write_text('Name:\t%s\nUid:\t1000\t1000\t1000\t1000\n' % name)
            (directory / 'io').write_text('read_bytes: 0\nwrite_bytes: %d\n' % (rate * 1048576 * 120))
        (self.data / 'ps').write_text(''.join(rows))

    def session_fixture(self, count):
        (self.data / 'who').write_text(''.join(
            'person%02d pts/%d Dec 2 10:00 (192.0.2.%d)\n' % (i, i, i + 1)
            for i in range(count)))
        (self.data / 'loginctl').write_text('')

    def render(self, body, width=80):
        source = SCRIPT.read_text()
        definitions = source[source.index('set +e +u\n'):source.index('\nif ((BASH_VERSINFO[0]')]
        harness = self.path / 'render harness.sh'
        harness.write_text(definitions + '\nWM_COLUMNS=%d; COLOR=never; UNICODE=never; wm_capabilities\n' % width + body)
        p = subprocess.run(['bash', str(harness)], capture_output=True, text=True, timeout=3)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(p.stderr, '')
        return p.stdout

    def process_rows(self, text):
        if 'CPU % (lifetime avg)' not in text:
            return []
        panel = text.split('CPU % (lifetime avg)', 1)[1].split('Top disk I/O', 1)[0]
        return [line for line in panel.splitlines() if re.match(r'^\s+\d+\s+', line)]

    def io_rows(self, text):
        if 'Top disk I/O' not in text:
            return []
        panel = text.split('Top disk I/O', 1)[1].split('Current sessions', 1)[0]
        return [line for line in panel.splitlines() if re.match(r'^\s+\d+\s+', line)]

    def test_actual_zero_one_two_three_and_excess_process_counts(self):
        for available in (0, 1, 2, 3, 5):
            with self.subTest(available=available):
                self.process_fixture(available)
                text = self.run_motd()
                self.assertEqual(len(self.process_rows(text)), min(available, 3))
                self.assertEqual(len(self.io_rows(text)), min(available, 3))
                self.assertFalse(any(re.fullmatch(r'\s*-\s*-?\s*', line) for line in text.splitlines()))
                if available == 0:
                    self.assertIn('Top processes: run ', text)
                    self.assertNotIn('PID USER', text)
                else:
                    self.assertNotIn('Top processes: run ', text)

    def test_configurable_maximum_one_two_three_and_ten(self):
        self.process_fixture(12)
        for maximum in (1, 2, 3, 10):
            with self.subTest(maximum=maximum):
                text = self.run_motd('--top', str(maximum))
                self.assertEqual(len(self.process_rows(text)), maximum)
                self.assertEqual(len(self.io_rows(text)), maximum)
                # CPU/I/O leaders occur at the end of the observed list.
                self.assertIn('job12', self.process_rows(text)[0])
                self.assertIn('job12', self.io_rows(text)[0])
                # RAM is ranked independently, with the opposite leader.
                self.assertIn('job01', self.process_rows(text)[0])

    def test_session_count_zero_one_two_three_and_thirty_is_not_process_capped(self):
        for count in (0, 1, 2, 3, 30):
            with self.subTest(count=count):
                self.session_fixture(count)
                text = self.run_motd('--top', '1')
                rows = re.findall(r'^\s*person\d+\s+pts/\d+', text, re.MULTILINE)
                self.assertEqual(len(rows), count)
                if count:
                    self.assertIn('Current sessions (%d;' % count, text)
                else:
                    self.assertIn('Sessions:    none reported (who + logind)', text)
                    self.assertNotIn('USER         TTY', text)
                    self.assertNotIn('Current sessions (', text)

    def test_unavailable_sessions_are_not_reported_as_zero(self):
        (self.data / 'who').unlink()
        (self.data / 'loginctl').unlink()
        text = self.run_motd()
        self.assertIn('Sessions:    session sources unavailable', text)
        self.assertNotIn('none reported', text)
        self.assertNotIn('USER         TTY', text)

    def test_real_zero_process_measurements_keep_their_rows(self):
        self.process_fixture(1, zero=True)
        text = self.run_motd()
        self.assertEqual(len(self.process_rows(text)), 1)
        self.assertEqual(len(self.io_rows(text)), 1)
        self.assertIn('0.0', self.process_rows(text)[0])
        self.assertIn('0.0', self.io_rows(text)[0])
        self.assertNotIn('run ', text)

    def test_missing_snapshot_has_one_hint_and_no_empty_process_panels(self):
        (self.data / 'ps').unlink()
        text = self.run_motd()
        self.assertEqual(text.count('Top processes: run '), 1)
        for title in ('CPU % (lifetime avg)', 'RAM (RSS MiB)', 'Top disk I/O', 'PID USER'):
            self.assertNotIn(title, text)

    def test_unreadable_io_keeps_cpu_ram_and_adds_only_io_hint(self):
        self.process_fixture(2)
        for path in (self.data / 'proc').glob('*/io'):
            path.unlink()
        text = self.run_motd()
        self.assertEqual(len(self.process_rows(text)), 2)
        self.assertNotIn('Top disk I/O', text)
        self.assertEqual(text.count('Disk I/O: run '), 1)
        self.assertNotIn('Top processes: run ', text)

    def test_asymmetric_panels_use_only_the_larger_actual_row_count(self):
        text = self.render('''
WM_TOP_CPU=('101|user|100|onecpu')
WM_TOP_RAM=('201|user|3072|ramone' '202|user|2048|ramtwo' '203|user|1024|ramthree')
WM_TOP_IO=(); SHOW_TOP_IO=false
wm_render_processes
''')
        rows = [line for line in text.splitlines() if re.search(r'\b(onecpu|ramone|ramtwo|ramthree)\b', line)]
        self.assertEqual(len(rows), 3)
        self.assertEqual(text.count('onecpu'), 1)
        self.assertFalse(any(re.fullmatch(r'\s*-\s*-?\s*', line) for line in text.splitlines()))
        self.assertTrue(all(len(line) <= 78 for line in text.splitlines()))

    def test_partial_io_retains_observations_and_offers_inspection(self):
        text = self.render('''
WM_TOP_CPU=('101|user|100|cpuload'); WM_TOP_RAM=('101|user|1024|cpuload')
WM_TOP_IO=('102|user|0|1048576|1048576|writer')
WM_PROC_PARTIAL=1; WM_PROCESS_NOTE='I/O coverage 1/12; time budget reached'
wm_render_processes
''')
        self.assertIn('writer', text)
        self.assertIn('I/O coverage 1/12; time budget reached', text)
        self.assertEqual(text.count('Disk I/O: run '), 1)

    def test_disabled_process_sections_have_no_hint(self):
        text = self.render('''
SHOW_TOP_CPU=false; SHOW_TOP_RAM=false; SHOW_TOP_IO=false
WM_TOP_CPU=(); WM_TOP_RAM=(); WM_TOP_IO=()
wm_render_processes
''')
        self.assertEqual(text, '')

    def test_snapshot_timeout_shows_one_actionable_hint_without_empty_tables(self):
        text = self.render('''
wm_budget_left() { return 0; }
wm_run() { WM_OUT=''; WM_RC=124; return 124; }
wm_collect_processes /proc /dev/null
wm_render_processes
''')
        self.assertEqual(text.count('Top processes: run '), 1)
        for title in ('CPU % (lifetime avg)', 'RAM (RSS MiB)', 'Top disk I/O', 'PID USER'):
            self.assertNotIn(title, text)
        self.assertNotIn('0.0', text)

    def test_hint_prefers_available_viewer_without_running_it(self):
        text = self.render('''
htop() { printf 'MUST_NOT_RUN' >&2; }
top() { printf 'MUST_NOT_RUN' >&2; }
wm_process_hint processes
unset -f htop
PATH=''; wm_process_hint processes
''')
        self.assertIn('Top processes: run htop\n', text)
        self.assertIn('Top processes: run top\n', text)
        self.assertNotIn('MUST_NOT_RUN', text)

    def test_hint_fallback_quotes_actual_source_path_and_does_not_assume_install(self):
        text = self.render('PATH=""; wm_process_hint io\n', width=160)
        self.assertIn('render\\ harness.sh --doctor', text)
        self.assertNotIn('/etc/profile.d/', text)
        self.assertNotIn('sudo', text)

    def test_narrow_hints_keep_the_entire_command_visible(self):
        expected = 'bash %s --doctor' % str(self.path / 'render harness.sh').replace(' ', '\\ ')
        for width in (20, 40, 80):
            with self.subTest(width=width):
                text = self.render('PATH=""; wm_process_hint io\n', width=width)
                # Hard line wrapping must retain every command character.
                self.assertIn(''.join(expected.split()), ''.join(text.split()))
                self.assertTrue(all(len(line) <= width for line in text.splitlines()))

    def test_io_hint_only_suggests_installed_monitor_and_does_not_run_it(self):
        text = self.render('''
iotop() { printf 'MUST_NOT_RUN' >&2; }
wm_process_hint io
''')
        self.assertIn('Disk I/O: run iotop (may need sudo)', text)
        self.assertNotIn('MUST_NOT_RUN', text)

    def test_narrow_fallback_and_rows_stay_inside_terminal_width(self):
        self.process_fixture(2)
        for width in (20, 40, 79, 80, 160):
            with self.subTest(width=width):
                text = self.run_motd('--width', str(width))
                self.assertTrue(all(len(line) <= width for line in text.splitlines()))
                (self.data / 'ps').unlink(missing_ok=True)
                text = self.run_motd('--width', str(width))
                self.assertTrue(all(len(line) <= width for line in text.splitlines()))
                self.process_fixture(2)

    def test_invalid_process_maxima_fail_instead_of_silently_expanding(self):
        for value in ('0', '11', '-1', '1.5', '01', '$(touch injected)'):
            with self.subTest(value=value):
                self.run_motd('--top', value, success=False)


if __name__ == '__main__':
    before = hashlib.sha256(SCRIPT.read_bytes()).hexdigest()
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(AdaptiveTests))
    after = hashlib.sha256(SCRIPT.read_bytes()).hexdigest()
    report = {'runtime_sha256': before, 'source_unchanged': before == after,
              'tests_run': result.testsRun, 'failures': len(result.failures),
              'errors': len(result.errors), 'passed': result.wasSuccessful() and before == after}
    (ROOT / 'evidence/adaptive.json').write_text(json.dumps(report, indent=2) + '\n')
    raise SystemExit(0 if report['passed'] else 1)
