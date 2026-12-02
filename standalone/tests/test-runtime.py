#!/usr/bin/env python3
"""Development-only contracts for the complete shipped Bash runtime."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'workshop-motd.sh'
FIXTURE = ROOT / 'tests/fixtures/workshop'
ANSI = re.compile(r'\x1b\[[0-9;]*m')


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='workshop-runtime-')
        self.data = Path(self.temp.name) / 'fixture'
        shutil.copytree(FIXTURE, self.data)

    def tearDown(self):
        self.temp.cleanup()

    def run_motd(self, *args, script=SCRIPT, env=None):
        environment = dict(os.environ, TERM='xterm-256color', LC_ALL='C.UTF-8')
        if env:
            environment.update(env)
        result = subprocess.run(['bash', str(script), '--show', '--fixture', str(self.data),
                                 '--width', '80', *args], env=environment,
                                capture_output=True, text=True, timeout=4)
        self.assertEqual(result.returncode, 0, result.stderr)
        if '--profile' not in args:
            self.assertEqual(result.stderr, '')
        return result

    def test_fixture_full_width_boundaries_and_screen_budget(self):
        text = self.run_motd().stdout
        lines = text.splitlines()
        self.assertLessEqual(len(lines) + 1, 50)
        self.assertIn('Interactive | Workshop', text)
        self.assertIn('x86_64', text)
        self.assertIn('SIMULATED fixture', text)
        borders = [x for x in lines if x.lstrip().startswith(('╭', '╰'))]
        dividers = [x for x in lines if x.startswith('  ─── ') and x.count('─── ') == 1 and x.endswith('─')]
        self.assertGreaterEqual(len(dividers), 5)
        self.assertTrue(all(len(x) == 78 for x in borders + dividers))
        self.assertTrue(all(len(x) <= 78 for x in lines))

    def test_width_matrix_preserves_all_sections(self):
        for width in (20, 40, 60, 79, 80, 120, 160, 240):
            with self.subTest(width=width):
                text = self.run_motd('--width', str(width)).stdout
                self.assertTrue(all(len(x) <= width for x in text.splitlines()))
                self.assertIn('memtester', text)
                self.assertIn('technician', text)

    def test_ascii_fallback_and_plain_transcript(self):
        text = self.run_motd('--ascii', '--plain').stdout
        self.assertTrue(text.isascii())
        self.assertNotIn('\x1b', text)
        self.assertIn('+---', text)

    def test_dumb_terminal_is_ascii_and_uncoloured(self):
        text = self.run_motd(env={'TERM': 'dumb'}).stdout
        self.assertTrue(text.isascii())
        self.assertNotIn('\x1b', text)

    def test_sessions_deduplicate_but_keep_shared_account_logins(self):
        text = self.run_motd().stdout
        self.assertIn('Current sessions (3;', text)
        self.assertEqual(text.count('workshop     pts/0'), 1)
        self.assertEqual(text.count('workshop     pts/1'), 1)

    def test_all_30_session_rows_retained(self):
        (self.data / 'who').write_text(''.join(f'user{i:02} pts/{i} 2026-12-01 09:00 (192.0.2.{i+1})\n' for i in range(30)))
        (self.data / 'loginctl').write_text('')
        text = self.run_motd().stdout
        self.assertIn('Current sessions (30;', text)
        for i in range(30):
            self.assertIn(f'user{i:02}', text)
        self.assertGreater(len(text.splitlines()), 50)

    def test_logind_only_graphical_session_is_kept(self):
        (self.data / 'who').unlink()
        (self.data / 'loginctl').write_text('Id=7\nName=desktop\nTTY=\nRemoteHost=\nTimestamp=2026-12-01 09:00\nClass=user\nState=active\nType=x11\n\n')
        text = self.run_motd().stdout
        self.assertIn('desktop', text)
        self.assertIn('session:7', text)
        self.assertIn('who unavailable', text)

    def test_missing_session_sources_not_claimed_complete(self):
        (self.data / 'who').unlink()
        (self.data / 'loginctl').unlink()
        self.assertIn('session sources unavailable', self.run_motd().stdout)

    def test_missing_memory_is_hidden_without_invented_usage(self):
        (self.data / 'proc/meminfo').unlink()
        result = self.run_motd('--profile')
        self.assertNotRegex(result.stdout, r'(?m)^\s*(RAM|Swap)(:|\s{2,})')
        self.assertNotIn('100%', result.stdout.split('Resources', 1)[1].split('Services', 1)[0])
        self.assertIn('# memory\t', result.stderr)

    def test_missing_available_memory_does_not_report_full_usage(self):
        (self.data / 'proc/meminfo').write_text('MemTotal: 32768000 kB\nSwapTotal: 0 kB\nSwapFree: 0 kB\n')
        text = self.run_motd().stdout
        self.assertNotRegex(text, r'(?m)^\s*RAM(:|\s{2,})')
        self.assertIn('none configured', text)
        self.assertNotIn('100%', text.split('Resources', 1)[1].split('Services', 1)[0])

    def test_missing_update_cache_is_unknown(self):
        (self.data / 'updates').unlink()
        result = self.run_motd('--profile')
        self.assertNotIn('Updates:', result.stdout)
        self.assertIn('unknown (no readable local cache)', result.stderr)
        self.assertNotIn('Up to date', result.stdout)

    def test_zero_updates_is_a_real_known_zero(self):
        (self.data / 'updates').write_text('Optional product preamble.\n\n0 updates can be applied immediately.\n0 security updates.\n')
        self.assertIn('0 available (0 security); local cache', self.run_motd().stdout)

    def test_root_filesystem_kept_even_when_tmpfs(self):
        (self.data / 'df').write_text('Filesystem Type 1024-blocks Used Available Capacity Mounted on\nrootfs tmpfs 1048576 524288 524288 50% /\ntmpfs tmpfs 1048576 0 1048576 0% /dev/shm\n')
        text = self.run_motd().stdout
        self.assertIn('Root / ', text)
        self.assertIn('512.0 MiB / 1.0 GiB', text)
        self.assertNotIn('/dev/shm', text)

    def test_missing_root_filesystem_is_hidden_and_diagnosable(self):
        (self.data / 'df').unlink()
        result = self.run_motd('--profile')
        self.assertNotIn('Root /', result.stdout)
        self.assertNotIn('unavailable (local mounted filesystems)', result.stdout)
        self.assertIn('# storage\t', result.stderr)

    def test_long_nonroot_mount_name_is_excluded_without_breaking_width(self):
        (self.data / 'df').write_text('Filesystem Type 1024-blocks Used Available Capacity Mounted on\n/dev/a ext4 1048576 524288 524288 50% /a very long workshop path with spaces\n/dev/b ext4 2097152 524288 1572864 25% /\n')
        text = self.run_motd().stdout
        self.assertTrue(all(len(x) <= 78 for x in text.splitlines()))
        self.assertNotIn('/a very long workshop path with spaces', text)
        self.assertIn('Root / ', text)
        self.assertIn('512.0 MiB / 2.0 GiB', text)

    def test_similar_whole_device_names_remain_distinguishable(self):
        for name in ('nvme100n1', 'nvme100n2'):
            path = self.data / 'sys/class/block' / name
            (path / 'device').mkdir(parents=True)
            (path / 'size').write_text('2097152\n')
        text = self.run_motd().stdout
        self.assertIn('/dev/nvme100n1', text)
        self.assertIn('/dev/nvme100n2', text)
        self.assertNotIn('/dev/nvme100...', text)

    def test_numeric_configuration_accepts_decimal_leading_zeros(self):
        script = Path(self.temp.name) / 'configured.sh'
        source = SCRIPT.read_text().replace('MAX_WIDTH=160', 'MAX_WIDTH=080', 1).replace('PROBE_TIMEOUT_MS=150', 'PROBE_TIMEOUT_MS=0150', 1).replace('TOTAL_BUDGET_MS=400', 'TOTAL_BUDGET_MS=0400', 1)
        script.write_text(source)
        self.assertIn('Interactive | Workshop', self.run_motd(script=script).stdout)

    def test_missing_services_are_not_marked_up(self):
        (self.data / 'services').unlink()
        result = self.run_motd('--profile')
        self.assertIn('service state unavailable', result.stderr)
        self.assertNotIn('service state unavailable', result.stdout)
        self.assertNotIn('SSH:up', result.stdout)

    def test_service_alias_uses_canonical_state(self):
        (self.data / 'services').write_text('Id=canonical-ssh.service\nNames=canonical-ssh.service ssh.service sshd.service\nLoadState=loaded\nActiveState=active\n\n')
        text = self.run_motd().stdout
        self.assertEqual(text.count('SSH:up'), 1)

    def test_failed_service_distinct_from_inactive(self):
        path = self.data / 'services'
        path.write_text(path.read_text().replace('ActiveState=inactive', 'ActiveState=failed'))
        self.assertIn('RDP:failed', self.run_motd().stdout)

    def test_large_ram_value_keeps_mib_units(self):
        path = self.data / 'ps'
        path.write_text(path.read_text().replace('8388608', '536870912'))
        text = self.run_motd().stdout
        self.assertIn('524288', text)
        self.assertNotIn('512MiB', text)

    def test_untrusted_text_cannot_emit_terminal_controls(self):
        (self.data / 'proc/sys/kernel/hostname').write_text('host\x1b]52;c;payload\x07%n$(touch injected)\n')
        (self.data / 'last').write_text('workshop \x1b[31mBAD\x1b[0m backslash\\n literal %s\n')
        text = self.run_motd('--plain').stdout
        self.assertNotIn('\x1b', text)
        self.assertIn('%n$(touch injected)', text)
        self.assertIn('backslash\\n', text)
        self.assertFalse((ROOT / 'injected').exists())

    def test_missing_process_snapshot_remains_unavailable(self):
        (self.data / 'ps').unlink()
        result = self.run_motd('--profile')
        self.assertIn('Process snapshot unavailable', result.stderr)
        self.assertNotIn('Process snapshot unavailable', result.stdout)
        self.assertNotIn('CPU % (lifetime avg)', result.stdout)
        self.assertNotIn('RAM (RSS MiB)', result.stdout)
        self.assertNotIn('Top disk I/O', result.stdout)
        self.assertNotIn('0.0 codex', result.stdout)

    def test_profile_timings_separate_from_terminal_output(self):
        result = self.run_motd('--profile')
        self.assertIn('stage\tmicroseconds', result.stderr)
        self.assertRegex(result.stderr, r'total\t[0-9]+')
        self.assertNotIn('microseconds', result.stdout)

    def test_invalid_cli_is_rejected(self):
        for args in (['--width', '0'], ['--width', 'abc'], ['--width', str(2**64 + 80)],
                     ['--width', '9' * 200], ['--width'], ['--top', '0'], ['--top', '11'],
                     ['--top', '-1'], ['--top', 'abc'], ['--top', '9' * 200], ['--top'],
                     ['--nonsense'], ['--install', '--show']):
            with self.subTest(args=args):
                result = subprocess.run(['bash', str(SCRIPT), *args], capture_output=True, timeout=3)
                self.assertNotEqual(result.returncode, 0)

    def test_environment_width_cannot_wrap_signed_integer_arithmetic(self):
        result = subprocess.run(['bash', str(SCRIPT), '--show', '--fixture', str(self.data),
                                 '--plain', '--ascii'], capture_output=True, text=True,
                                env=dict(os.environ, TERM='dumb', COLUMNS=str(2**64 + 40)), timeout=4)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(result.stdout.splitlines()[0]), 78)

    def test_thresholds_accept_decimal_zeros_and_reject_reversed_ranges(self):
        script = Path(self.temp.name) / 'thresholds.sh'
        source = SCRIPT.read_text().replace('COLOR=auto', 'COLOR=always', 1)
        for warn, critical in [('008', '009'), ('100', '20'), ('999', '999')]:
            with self.subTest(warn=warn, critical=critical):
                script.write_text(source.replace('WARN_PERCENT=70', 'WARN_PERCENT=' + warn, 1)
                                  .replace('CRIT_PERCENT=90', 'CRIT_PERCENT=' + critical, 1))
                output = self.run_motd(script=script).stdout
                self.assertIn('Interactive | Workshop', output)
                if warn == '008':
                    self.assertIn('\x1b[31m', output)
                else:
                    # Invalid/reversed thresholds fall back to 70/90; fixture RAM62% is green.
                    ram = next(line for line in output.splitlines() if line.startswith('  RAM '))
                    self.assertIn('\x1b[32m', ram)

    def test_bounded_command_timeout_and_status(self):
        source = SCRIPT.read_text()
        helpers = []
        for name in ('wm_now_ms', 'wm_budget_left', 'wm_run'):
            helpers.append(name + '() {' + source.split(name + '() {', 1)[1].split('\n}\n', 1)[0] + '\n}\n')
        code = '\n'.join(helpers) + '\nwm_now_ms; WM_DEADLINE_MS=$((WM_NOW_MS+400)); wm_run 40 sleep 2; printf "%s" "$WM_RC"\n'
        start = time.monotonic()
        result = subprocess.run(['bash', '-c', code], capture_output=True, text=True, timeout=2)
        self.assertEqual(result.stdout, '124')
        self.assertLess(time.monotonic() - start, .5)


if __name__ == '__main__':
    before = hashlib.sha256(SCRIPT.read_bytes()).hexdigest()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(RuntimeTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    after = hashlib.sha256(SCRIPT.read_bytes()).hexdigest()
    report = {'runtime_sha256': before, 'source_unchanged': before == after,
              'tests_run': result.testsRun, 'failures': len(result.failures),
              'errors': len(result.errors), 'passed': result.wasSuccessful() and before == after}
    (ROOT / 'evidence/runtime.json').write_text(json.dumps(report, indent=2) + '\n')
    raise SystemExit(0 if report['passed'] else 1)
