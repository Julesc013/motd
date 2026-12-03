"""System/provider/CLI regressions, using local fixtures and bounded child tasks."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / "workshop-motd.py"
SPEC = importlib.util.spec_from_file_location("motd_core_tests", RUNTIME)
M = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(M)
FIXTURE = ROOT / "tests/fixtures/workshop"


class Core(unittest.TestCase):
    def context(self, **settings):
        cfg = dict(M.DEFAULTS)
        cfg.update(settings)
        return M.Context(cfg, str(FIXTURE), 80)

    def test_company_default_budget_is_two_seconds(self):
        ctx = M.Context()
        self.assertEqual(ctx.cfg['TOTAL_BUDGET_MS'], 2000)
        self.assertEqual(ctx.cfg['PROCESS_BUDGET_MS'], 0)
        self.assertGreater(ctx.deadline - ctx.started, 1.99)
        self.assertLess(ctx.deadline - ctx.started, 2.01)

    def test_system_fixture_values(self):
        ctx = self.context()
        M.collect_system(ctx)
        self.assertEqual(ctx.data['OS'], 'Debian GNU/Linux 13 (trixie)')
        self.assertEqual(ctx.data['CORES'], 16)
        self.assertEqual(ctx.data['MEM_TOTAL'], 33554432)
        self.assertEqual(ctx.data['TYPE'], 'Bare metal')
        self.assertEqual(ctx.data['USER'], 'workshop')

    def test_system_malformed_numbers_do_not_become_zero(self):
        ctx = self.context()
        original = ctx.read
        ctx.read = lambda path, limit=1048576: ('MemTotal: -1 kB\nMemAvailable: nan kB\nSwapTotal: 0 kB\nSwapFree: 0 kB' if str(path).endswith('/meminfo') else original(path, limit))
        M.collect_system(ctx)
        self.assertEqual(ctx.data['MEM_TOTAL'], -1)
        self.assertEqual(ctx.data['MEM_AVAILABLE'], -1)
        self.assertEqual(ctx.data['SWAP_TOTAL'], 0)

    def test_root_filesystem_and_whole_disk_capacity_are_separate(self):
        ctx = self.context()
        M.collect_disks(ctx)
        self.assertEqual(ctx.data['DISKS'], [('/', 67108864, 524288000, 457179136)])
        self.assertEqual(ctx.data['DRIVES'], ['/dev/nvme0n1 4.0 TiB', '/dev/sda 512.0 GiB'])
        self.assertNotIn('/tests', str(ctx.data['DISKS']))

    def test_native_root_statvfs_uses_free_and_available_correctly(self):
        ctx = M.Context()
        values = mock.Mock(f_frsize=4096, f_blocks=1000, f_bfree=400, f_bavail=300)
        with mock.patch.object(M.os, 'statvfs', return_value=values), mock.patch.object(M.os, 'scandir', side_effect=PermissionError):
            M.collect_disks(ctx)
        self.assertEqual(ctx.data['DISKS'], [('/', 2400, 4000, 1200)])

    def test_native_root_unavailable_has_no_fabricated_zero(self):
        ctx = M.Context()
        with mock.patch.object(M.os, 'statvfs', side_effect=OSError('unavailable')), mock.patch.object(M.os, 'scandir', side_effect=OSError):
            M.collect_disks(ctx)
        self.assertEqual(ctx.data['DISKS'], [])
        self.assertTrue(ctx.diagnostics)

    def test_disk_inventory_filters_partitions_virtual_and_hidden_devices(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            block = root / 'sys/class/block'
            for name in ('sda', 'sda1', 'loop0', 'dm-0', 'nvme0n1', 'mmcblk0boot0'):
                device = block / name
                (device / 'device').mkdir(parents=True)
                (device / 'size').write_text('2097152\n')
            (block / 'sda1/partition').write_text('1\n')
            (block / 'nvme0n1/hidden').write_text('1\n')
            ctx = M.Context(fixture=directory)
            M.collect_disks(ctx)
            self.assertEqual(ctx.data['DRIVES'], ['/dev/sda 1.0 GiB'])

    def test_network_filters_transient_interfaces_and_duplicate_addresses(self):
        ctx = self.context()
        output = ('1: lo inet 127.0.0.1/8\n2: eno1 inet 192.0.2.1/24\n'
                  '2: eno1 inet6 fe80::1/64\n3: docker0 inet 172.17.0.1/16\n'
                  '4: br-test inet 192.0.2.99/24\n5: eth0 inet 192.0.2.1/24\n'
                  '2: eno1 inet6 2001:db8::1/64\n')
        ctx.observe = lambda *args: (output, 0)
        M.collect_network(ctx)
        self.assertEqual(ctx.data['IPS'], 'eno1 192.0.2.1; eno1 2001:db8::1')

    def test_network_failed_observation_is_unknown(self):
        ctx = self.context()
        ctx.observe = lambda *args: ('', 124)
        M.collect_network(ctx)
        self.assertEqual(ctx.data['IPS'], 'unavailable or no relevant address')

    def test_services_are_one_batched_query_and_aliases_deduplicate(self):
        ctx = self.context()
        original, calls = ctx.observe, []
        def observe(name, argv, timeout_ms=None):
            calls.append(argv)
            return original(name, argv, timeout_ms)
        ctx.observe = observe
        M.collect_services(ctx)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][0], 'systemctl')
        self.assertEqual([row for row in ctx.data['SERVICE_ROWS'] if row[0] == 'SSH'], [('SSH', 'active')])

    def test_optional_unavailable_hidden_and_required_unavailable_explicit(self):
        ctx = self.context(SERVICE_CANDIDATES=['SSH|ssh.service'], REQUIRED_SERVICES=['FTP|vsftpd.service'])
        ctx.observe = lambda *args: ('', 124)
        M.collect_services(ctx)
        self.assertEqual(ctx.data['SERVICE_ROWS'], [('FTP', 'unknown')])

    def test_missing_required_unit_is_missing_not_inactive(self):
        ctx = self.context(SERVICE_CANDIDATES=[], REQUIRED_SERVICES=['FTP|vsftpd.service'])
        ctx.observe = lambda *args: ('Id=vsftpd.service\nLoadState=not-found\nActiveState=inactive\n', 1)
        M.collect_services(ctx)
        self.assertEqual(ctx.data['SERVICE_ROWS'], [('FTP', 'missing')])

    def test_recent_count_zero_skips_provider_and_larger_count_changes_request(self):
        ctx = self.context(RECENT_COUNT=0)
        ctx.data['USER'] = 'workshop'
        with mock.patch.object(ctx, 'observe') as provider:
            M.collect_history_updates(ctx)
            provider.assert_not_called()
        ctx.cfg['RECENT_COUNT'] = 20
        with mock.patch.object(ctx, 'observe', return_value=('\n'.join('user record %d' % i for i in range(25)), 0)) as provider:
            M.collect_history_updates(ctx)
            self.assertEqual(provider.call_args[0][1][3], '80')
        self.assertEqual(len(ctx.data['HISTORY']), 20)

    def test_stages_can_be_disabled_without_executing_providers(self):
        cfg = dict(M.DEFAULTS)
        for key in cfg:
            if key.startswith('SHOW_'):
                cfg[key] = False
        ctx = M.Context(cfg, str(FIXTURE))
        with mock.patch.object(M, 'collect_processes') as processes, mock.patch.object(M, 'collect_services') as services, mock.patch.object(M, 'collect_sessions') as sessions:
            M.collect(ctx)
            processes.assert_not_called()
            services.assert_not_called()
            sessions.assert_not_called()


class CommandBoundary(unittest.TestCase):
    def context(self, **settings):
        cfg = dict(M.DEFAULTS)
        cfg.update(settings)
        ctx = M.Context(cfg)
        ctx._commands['probe'] = sys.executable
        return ctx

    def test_default_probe_can_take_longer_than_old_150ms_limit(self):
        ctx = self.context()
        output, code = ctx.observe('slow', ['probe', '-I', '-S', '-c', 'import time; time.sleep(.22); print("ready")'])
        self.assertEqual((output, code), ('ready', 0))

    def test_probe_is_capped_by_remaining_total_allowance(self):
        ctx = self.context(TOTAL_BUDGET_MS=80)
        start = time.monotonic()
        output, code = ctx.observe('slow', ['probe', '-I', '-S', '-c', 'import time; time.sleep(10)'])
        self.assertEqual((output, code), ('', 124))
        self.assertLess(time.monotonic() - start, 1.0)
        self.assertTrue(any('timed out' in value for value in ctx.diagnostics))

    def test_timeout_kills_descendants_holding_output_pipe(self):
        ctx = self.context(TOTAL_BUDGET_MS=100)
        command = 'import os,time; child=os.fork(); time.sleep(10)'
        start = time.monotonic()
        self.assertEqual(ctx.observe('forking', ['probe', '-I', '-S', '-c', command])[1], 124)
        self.assertLess(time.monotonic() - start, 1.0)

    def test_exhausted_budget_does_not_start_a_command(self):
        ctx = self.context()
        ctx.deadline = time.monotonic() - 1
        with mock.patch.object(subprocess, 'Popen') as launch:
            self.assertEqual(ctx.observe('probe', ['probe'])[1], 124)
            launch.assert_not_called()

    def test_commands_do_not_use_ssh_client_path(self):
        with tempfile.TemporaryDirectory() as directory:
            fake = Path(directory) / 'unique-motd-client-command'
            fake.write_text('#!/bin/sh\nexit0\n')
            fake.chmod(0o755)
            ctx = M.Context(env={'PATH': directory})
            self.assertIsNone(ctx.command(fake.name))


class CLI(unittest.TestCase):
    def test_numeric_and_boolean_settings_fail_closed(self):
        for args in (['--top', '0'], ['--top', '101'], ['--top', '3;true'],
                     ['--width', '9'], ['--width', '501'], ['--timeout-ms', '-1'],
                     ['--set', 'SHOW_TOP_IO=maybe'], ['--color', 'rainbow'],
                     ['--set', 'WARN_PERCENT=95'], ['--set', 'REQUIRED_SERVICES=["bad"]']):
            with self.subTest(args=args), self.assertRaises(ValueError):
                M.parse_options(args)

    def test_edited_default_type_does_not_disable_schema(self):
        with mock.patch.dict(M.DEFAULTS, {'TOP_COUNT': 'three'}):
            with self.assertRaises(ValueError):
                M.parse_options([])
        with mock.patch.dict(M.DEFAULTS, {'SHOW_TOP_IO': 'false'}):
            with self.assertRaises(ValueError):
                M.parse_options([])

    def test_missing_and_unknown_company_keys_are_configuration_errors(self):
        for key in ('TOTAL_BUDGET_MS', 'SHOW_TOP_CPU'):
            with self.subTest(key=key), mock.patch.dict(M.DEFAULTS, dict(M.DEFAULTS), clear=True):
                del M.DEFAULTS[key]
                with self.assertRaisesRegex(ValueError, 'missing setting'):
                    M.parse_options([])
        with mock.patch.dict(M.DEFAULTS, {'SHOW_MADE_UP': True}):
            with self.assertRaisesRegex(ValueError, 'unknown setting'):
                M.parse_options([])

    def test_docker_detail_is_explicitly_local(self):
        ctx = M.Context(dict(M.DEFAULTS, SHOW_SECURITY_DETAIL=True, SHOW_RECENT_LOGINS=False))
        ctx.command = lambda name: '/usr/bin/docker' if name == 'docker' else None
        with mock.patch.object(ctx, 'observe', return_value=('running\nexited', 0)) as probe:
            M.collect_history_updates(ctx)
            self.assertEqual(probe.call_args[0][1][:3], ['docker', '--host', 'unix:///var/run/docker.sock'])
        self.assertEqual(ctx.data['SECURITY'], ['Docker: 1 running / 2 containers'])
        with self.assertRaises(ValueError):
            M.parse_options(['--set', 'DOCKER_SOCKET=tcp://192.0.2.1:2375'])

    def test_timeout_zero_and_top_one_are_supported(self):
        cfg, _ = M.parse_options(['--timeout-ms', '0', '--top', '1'])
        ctx = M.Context(cfg)
        self.assertEqual(ctx.deadline, float('inf'))
        self.assertEqual(cfg['TOP_COUNT'], 1)

    def test_management_and_display_flags_are_not_silently_mixed(self):
        for args in (['--install', '--top', '1'], ['--show', '--install'],
                     ['--install', '--show'], ['--show', '--keep-fastfetch-ssh'],
                     ['--version', '--json'], ['--top'], ['--install', '--accent', 'blue'],
                     ['--install', '--no-color-coded']):
            with self.subTest(args=args), self.assertRaises(ValueError):
                M.parse_options(args)

    def test_colour_policy_cli_and_invalid_accents(self):
        cfg, _ = M.parse_options(['--accent', 'magenta', '--no-color-coded'])
        self.assertEqual(cfg['ACCENT_COLOR'], 'magenta')
        self.assertFalse(cfg['COLOR_CODED'])
        self.assertFalse(cfg['SHOW_PROCESS_DIAGNOSTICS'])
        self.assertFalse(cfg['SHOW_PROCESS_HINTS'])
        for value in ('orange', '36', '\x1b[31m', '', 'CYAN'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                M.parse_options(['--accent', value])

    def test_hidden_process_notes_remain_available_in_profile(self):
        command = [sys.executable, '-I', '-S', str(RUNTIME), '--show', '--plain',
                   '--fixture', str(FIXTURE), '--profile']
        result = subprocess.run(command, capture_output=True, timeout=5)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn(b'CPU/I/O:', result.stdout)
        self.assertIn(b'# process_note\tCPU/I/O:', result.stderr)
        self.assertIn(b'# process_stats\t', result.stderr)
        self.assertTrue(result.stdout.endswith(b'\n\n'))

    def test_json_reports_observations_and_coverage(self):
        result = subprocess.run([sys.executable, '-I', '-S', str(RUNTIME), '--json', '--fixture', str(FIXTURE)], capture_output=True, timeout=5)
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertTrue(data['simulated'])
        self.assertEqual(data['data']['TOP_CPU'][0][0], '2520')
        self.assertEqual(data['data']['PROCESS_STATS']['io_readable'], 6)
        self.assertFalse(data['budget_exhausted'])

    def test_isolated_launch_does_not_import_sitecustomize(self):
        with tempfile.TemporaryDirectory() as directory:
            marker = Path(directory) / 'should-not-exist'
            (Path(directory) / 'sitecustomize.py').write_text('open(%r,"w").write("executed")' % str(marker))
            env = dict(os.environ, PYTHONPATH=directory)
            result = subprocess.run([sys.executable, '-I', '-S', str(RUNTIME), '--version'], env=env, capture_output=True, timeout=5)
            self.assertEqual(result.returncode, 0)
            self.assertFalse(marker.exists())


if __name__ == '__main__':
    unittest.main()
