#!/usr/bin/env python3
"""V3 regressions derived from the supplied Debian workshop terminal capture.

Development-only Python; the installed MOTD remains a single Bash file.
The sysfs tree and sessions below are synthetic and contain no host data.
"""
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


class DisplayV3Tests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='motd-v3-display-')
        self.data = Path(self.temp.name) / 'fixture'
        shutil.copytree(FIXTURE, self.data)
        self.blocks = self.data / 'sys/class/block'
        if self.blocks.exists():
            shutil.rmtree(self.blocks)
        self.blocks.mkdir(parents=True)

    def tearDown(self):
        self.temp.cleanup()

    def run_motd(self, *args, script=SCRIPT):
        environment = dict(os.environ, TERM='xterm-256color', LC_ALL='C.UTF-8')
        result = subprocess.run(['bash', str(script), '--show', '--fixture', str(self.data),
                                 '--width', '80', '--plain', *args], env=environment,
                                capture_output=True, text=True, timeout=5)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, '')
        return result.stdout

    def disk(self, name, sectors=1048576000, *, partition=False, hidden=False,
             device=True, logical_sector=512):
        path = self.blocks / name
        path.mkdir()
        (path / 'size').write_text(str(sectors) + '\n')
        (path / 'hidden').write_text(('1' if hidden else '0') + '\n')
        if partition:
            (path / 'partition').write_text('1\n')
        if device:
            (path / 'device').mkdir()
            (path / 'device/model').write_text('Workshop test disk\n')
        (path / 'queue').mkdir()
        (path / 'queue/logical_block_size').write_text(str(logical_sector) + '\n')

    def test_mountpoint_noise_removed_and_root_filesystem_kept(self):
        (self.data / 'df').write_text(
            'Filesystem Type 1024-blocks Used Available Capacity Mounted on\n'
            '/dev/sda2 ext4 104857600 10485760 89128960 11% /\n'
            '/dev/sda1 vfat 1048576 9216 1039360 1% /boot/efi\n'
            'efivarfs efivarfs 128 40 88 32% /sys/firmware/efi/efivars\n'
            '/dev/sdb1 ext4 104857600 52428800 52428800 50% /mnt/workshop\n')
        text = self.run_motd()
        self.assertIn('Root /', text)
        self.assertIn('10.0 GiB / 100.0 GiB', text)
        for unwanted in ('/boot/efi', 'efivars', '/mnt/workshop', '/dev/sda2'):
            self.assertNotIn(unwanted, text)

    def test_whole_devices_include_unmounted_disks_without_invented_usage(self):
        self.disk('sda', 1048576000)
        self.disk('sda1', 1048576, partition=True)
        self.disk('nvme0n1', 2097152000, logical_sector=4096)
        self.disk('nvme0n1p1', 1048576, partition=True)
        text = self.run_motd()
        for expected in ('/dev/sda', '/dev/nvme0n1', '500.0 GiB', '1000.0 GiB'):
            self.assertIn(expected, text)
        for unwanted in ('/dev/sda1', '/dev/nvme0n1p1'):
            self.assertNotIn(unwanted, text)
        for line in text.splitlines():
            if '/dev/sda' in line or '/dev/nvme0n1' in line:
                self.assertNotIn('%', line)
                self.assertNotIn('░', line)

    def test_virtual_stacks_partitions_hidden_paths_and_empty_media_excluded(self):
        self.disk('sda')
        self.disk('loop0')
        self.disk('ram0')
        self.disk('zram0')
        self.disk('dm-0')
        self.disk('md0')
        self.disk('sr0')
        self.disk('mmcblk0boot0')
        self.disk('mmcblk0rpmb')
        self.disk('nvme0c0n1', hidden=True)
        self.disk('sdb', 0)
        self.disk('sdc', device=False)
        text = self.run_motd()
        self.assertIn('/dev/sda', text)
        for name in ('loop0', 'ram0', 'zram0', 'dm-0', 'md0', 'sr0',
                     'mmcblk0boot0', 'mmcblk0rpmb', 'nvme0c0n1', 'sdb', 'sdc'):
            self.assertNotIn('/dev/' + name, text)

    def test_invalid_or_vanished_device_attributes_fail_quietly(self):
        self.disk('sda', sectors='$(touch injected)')
        self.disk('sdb', sectors='999999999999999999999999999999')
        self.disk('sdc', sectors=-1)
        self.disk('sdd')
        (self.blocks / 'sdd/size').unlink()
        text = self.run_motd()
        for name in ('sda', 'sdb', 'sdc', 'sdd'):
            self.assertNotIn('/dev/' + name, text)
        self.assertFalse((ROOT / 'injected').exists())

    def test_guest_whole_disks_and_mmc_main_device_remain_visible(self):
        for name in ('vda', 'xvda', 'mmcblk0'):
            self.disk(name)
        text = self.run_motd()
        for name in ('vda', 'xvda', 'mmcblk0'):
            self.assertIn('/dev/' + name, text)

    def test_unknown_optional_observations_do_not_create_empty_sections(self):
        for name in ('ps', 'services', 'updates', 'last'):
            (self.data / name).unlink(missing_ok=True)
        (self.data / 'reboot-required').unlink(missing_ok=True)
        text = self.run_motd()
        for unwanted in ('CPU % (lifetime avg)', 'RAM (RSS MiB)', 'Top disk I/O',
                         'Services ─', 'Updates:', 'Recent logins',
                         'Process snapshot unavailable', 'No readable',
                         'service state unavailable', 'unknown (no readable local cache)'):
            self.assertNotIn(unwanted, text)
        self.assertIn('Current sessions', text)
        self.assertIn('Resources', text)

    def test_known_zero_updates_retained(self):
        (self.data / 'updates').write_text('0 updates can be applied immediately.\n0 security updates.\n')
        text = self.run_motd()
        self.assertIn('0 available (0 security)', text)

    def test_one_observed_process_does_not_add_placeholder_rows(self):
        first = (self.data / 'ps').read_text().splitlines()[0]
        (self.data / 'ps').write_text(first + '\n')
        text = self.run_motd()
        self.assertIn('CPU % (lifetime avg)', text)
        self.assertIn('RAM (RSS MiB)', text)
        self.assertFalse(any(re.fullmatch(r'\s*-\s*-?\s*', line)
                             for line in text.splitlines()))

    def test_malformed_optional_service_state_cannot_emit_terminal_controls(self):
        (self.data / 'services').write_text(
            'Id=ssh.service\nLoadState=loaded\nActiveState=active\x1b[31mINJECTED\n\n'
            'Id=xrdp.service\nLoadState=loaded\nActiveState=inactive\n\n')
        text = self.run_motd()
        self.assertNotIn('\x1b', text)
        self.assertNotIn('INJECTED', text)
        self.assertNotIn('SSH:', text)
        self.assertIn('RDP:inactive', text)

    def test_unknown_optional_services_are_hidden_but_required_unknown_is_kept(self):
        (self.data / 'services').write_text('Id=ssh.service\nLoadState=loaded\n\n')
        text = self.run_motd()
        self.assertNotIn('SSH:', text)
        script = Path(self.temp.name) / 'required.sh'
        script.write_text(SCRIPT.read_text().replace('REQUIRED_SERVICES=()',
                                                    "REQUIRED_SERVICES=('SSH|ssh.service')", 1))
        self.assertIn('SSH:unknown', self.run_motd(script=script))
        (self.data / 'services').unlink()
        self.assertIn('SSH:unknown', self.run_motd(script=script))

    def test_required_missing_and_known_load_errors_remain_explicit(self):
        script = Path(self.temp.name) / 'required.sh'
        script.write_text(SCRIPT.read_text().replace('REQUIRED_SERVICES=()',
                                                    "REQUIRED_SERVICES=('SSH|ssh.service')", 1))
        (self.data / 'services').write_text(
            'Id=ssh.service\nLoadState=not-found\nActiveState=inactive\n\n'
            'Id=xrdp.service\nLoadState=bad-setting\nActiveState=inactive\n\n'
            'Id=smbd.service\nLoadState=loaded\nActiveState=refreshing\n\n')
        text = self.run_motd(script=script)
        self.assertIn('SSH:missing', text)
        self.assertIn('RDP:bad-setting', text)
        self.assertIn('Samba:refreshing', text)

    def test_physical_inventory_keeps_width_and_all_whole_device_names(self):
        for name in ('sda', 'sdb', 'nvme0n1', 'nvme12n123', 'mmcblk0'):
            self.disk(name)
        for width in (40, 79, 80, 120, 160, 240):
            with self.subTest(width=width):
                text = self.run_motd('--width', str(width))
                self.assertTrue(all(len(line) <= min(width, 160) for line in text.splitlines()))
                for name in ('sda', 'sdb', 'nvme0n1', 'nvme12n123', 'mmcblk0'):
                    self.assertIn('/dev/' + name, text)


if __name__ == '__main__':
    before = hashlib.sha256(SCRIPT.read_bytes()).hexdigest()
    result = unittest.TextTestRunner(verbosity=2).run(
        unittest.defaultTestLoader.loadTestsFromTestCase(DisplayV3Tests))
    after = hashlib.sha256(SCRIPT.read_bytes()).hexdigest()
    report = {'runtime_sha256': before, 'source_unchanged': before == after,
              'tests_run': result.testsRun, 'failures': len(result.failures),
              'errors': len(result.errors), 'passed': result.wasSuccessful() and before == after}
    (ROOT / 'evidence').mkdir(exist_ok=True)
    (ROOT / 'evidence/v3-display.json').write_text(json.dumps(report, indent=2) + '\n')
    raise SystemExit(0 if report['passed'] else 1)
