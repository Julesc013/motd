#!/usr/bin/env python3
"""V3 startup regressions; all system-file changes use private bwrap mounts."""
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'workshop-motd.sh'
spec = importlib.util.spec_from_file_location('integration', ROOT / 'tests/test-integration.py')
integration = importlib.util.module_from_spec(spec)
spec.loader.exec_module(integration)


class StartupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not shutil.which('bwrap'):
            raise unittest.SkipTest('bwrap is required; never write the host login files')
        probe = subprocess.run(['bwrap', '--unshare-user', '--uid', '0', '--gid', '0',
                                '--ro-bind', '/', '/', 'true'], capture_output=True)
        if probe.returncode:
            raise unittest.SkipTest('bwrap user namespaces unavailable: ' + probe.stderr.decode().strip())

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='workshop-v3-startup-')
        self.box = integration.Sandbox(Path(self.temp.name), SCRIPT, root=True)
        self.profile = self.box.path / 'etc/profile'
        self.target = self.box.path / 'etc/profile.d/workshop-motd.sh'
        self.original = self.profile.read_bytes()

    def tearDown(self):
        self.temp.cleanup()

    def install(self, *options, succeeds=True, source=SCRIPT):
        p = self.box.run('/bin/bash', str(source), '--install', *options)
        self.assertEqual(p.returncode == 0, succeeds, p.stdout + p.stderr)
        return p

    def uninstall(self, succeeds=True):
        p = self.box.run('/bin/bash', str(SCRIPT), '--uninstall')
        self.assertEqual(p.returncode == 0, succeeds, p.stdout + p.stderr)
        return p

    def test_debian13_run_parts_profile_is_recognised_without_trailing_slash(self):
        raw = b'''# Debian 13 form
if [ -d /etc/profile.d ]; then
  for i in $(run-parts --list --regex '^[a-zA-Z0-9_][a-zA-Z0-9._-]*\\.sh$' /etc/profile.d); do
    if [ -r "$i" ]; then . "$i"; fi
  done
  unset i
fi
'''
        self.profile.write_bytes(raw)
        self.install()
        self.assertEqual(self.profile.read_bytes(), raw)
        self.assertEqual(self.target.read_bytes(), SCRIPT.read_bytes())
        self.assertNotIn('PREPARE V3', self.profile.read_text())

    def test_explicit_previous_local_hook_is_preserved(self):
        self.install()
        self.assertEqual(self.profile.read_bytes(), self.original)

    def test_fallback_is_idempotent_and_uninstall_preserves_no_final_newline(self):
        raw = b'# Nonstandard profile\nexport COMPANY_SETTING=kept'
        self.profile.write_bytes(raw)
        self.install()
        installed = self.profile.read_bytes()
        self.assertTrue(installed.endswith(raw))
        self.assertEqual(installed.count(b'# BEGIN WORKSHOP MOTD FALLBACK V3'), 1)
        self.install()
        self.assertEqual(self.profile.read_bytes(), installed)
        self.uninstall()
        self.assertEqual(self.profile.read_bytes(), raw)
        self.assertFalse(self.target.exists())
        self.uninstall()
        self.assertEqual(self.profile.read_bytes(), raw)

    def test_comment_only_profile_reference_does_not_disable_fallback(self):
        self.profile.write_text('# . /etc/profile.d/workshop-motd.sh\nexport KEEP=yes\n')
        self.install()
        self.assertIn('# BEGIN WORKSHOP MOTD FALLBACK V3', self.profile.read_text())

    def test_explicit_fastfetch_opt_in_persists_then_can_be_undone(self):
        self.install('--suppress-fastfetch-ssh')
        raw = self.profile.read_bytes()
        self.assertTrue(raw.startswith(b'# BEGIN WORKSHOP MOTD PREPARE V3\n'))
        self.assertTrue(raw.endswith(self.original))
        self.assertEqual(self.target.read_bytes(), SCRIPT.read_bytes())
        self.install()
        self.assertEqual(self.profile.read_bytes(), raw)
        self.install('--keep-fastfetch-ssh')
        self.assertEqual(self.profile.read_bytes(), self.original)
        self.install('--keep-fastfetch-ssh')
        self.assertEqual(self.profile.read_bytes(), self.original)

    def test_opt_in_uninstall_restores_original_profile_exactly(self):
        self.install('--suppress-fastfetch-ssh')
        self.uninstall()
        self.assertEqual(self.profile.read_bytes(), self.original)

    def test_modified_owned_block_refuses_install_and_uninstall(self):
        self.install('--suppress-fastfetch-ssh')
        self.profile.write_text(self.profile.read_text().replace('--prepare-login', '--hand-edited'))
        before = self.profile.read_bytes(), self.target.read_bytes()
        self.install('--keep-fastfetch-ssh', succeeds=False)
        self.uninstall(succeeds=False)
        self.assertEqual((self.profile.read_bytes(), self.target.read_bytes()), before)

    def test_duplicate_owned_block_is_refused_without_publication(self):
        self.install('--suppress-fastfetch-ssh')
        text = self.profile.read_text()
        block = text.split('# END WORKSHOP MOTD PREPARE V3\n')[0] + '# END WORKSHOP MOTD PREPARE V3\n'
        self.profile.write_text(block + text)
        before = self.profile.read_bytes(), self.target.read_bytes()
        self.install(succeeds=False)
        self.assertEqual((self.profile.read_bytes(), self.target.read_bytes()), before)

    def test_symlink_profile_needing_change_is_refused(self):
        elsewhere = self.box.path / 'etc/custom-profile'
        elsewhere.write_text('# untouched\n')
        self.profile.unlink()
        self.profile.symlink_to('/etc/custom-profile')
        self.install(succeeds=False)
        self.assertFalse(self.target.exists())
        self.assertEqual(elsewhere.read_text(), '# untouched\n')

    def test_invalid_profile_syntax_prevents_runtime_publication(self):
        self.profile.write_text('if then\n')
        self.install(succeeds=False)
        self.assertFalse(self.target.exists())
        self.assertEqual(self.profile.read_text(), 'if then\n')

    def test_failed_profile_publication_reports_partial_change_and_keeps_backup(self):
        self.install()
        before = self.target.read_bytes()
        injected = self.box.path / 'tmp/injected-profile-failure.sh'
        injected.write_text(SCRIPT.read_text().replace(
            'wm_profile_publish() {\n', 'wm_profile_publish() {\n    return 1 # test fault\n', 1))
        p = self.install('--suppress-fastfetch-ssh', succeeds=False, source=Path('/tmp/injected-profile-failure.sh'))
        self.assertIn('Runtime was replaced, but profile integration failed', p.stderr)
        self.assertEqual(self.profile.read_bytes(), self.original)
        self.assertEqual(self.target.read_bytes(), injected.read_bytes())
        backups = (self.box.path / 'var/backups/workshop-motd').glob('change-*/etc/profile.d/workshop-motd.sh')
        self.assertTrue(any(p.read_bytes() == before for p in backups))
        self.assertFalse(list((self.box.path / 'etc').glob('.workshop-profile.*')))

    def test_upgrade_and_profile_changes_have_restorable_backups(self):
        self.install()
        old = self.target.read_bytes() + b'\n# Local prior-release configuration\n'
        self.target.write_bytes(old)
        self.install('--suppress-fastfetch-ssh')
        backups = list((self.box.path / 'var/backups/workshop-motd').glob('change-*'))
        self.assertTrue(any((b / 'etc/profile').is_file() and
                            (b / 'etc/profile').read_bytes() == self.original and
                            (b / 'etc/profile.d/workshop-motd.sh').is_file() and
                            (b / 'etc/profile.d/workshop-motd.sh').read_bytes() == old for b in backups))
        result = self.box.run('stat', '-c', '%u:%g:%a', '/etc/profile')
        self.assertEqual(result.stdout.strip(), '0:0:644')

    def fastfetch_environment(self):
        integration.write(self.box.path / 'local/bin/fastfetch', '#!/bin/sh\nprintf "REAL_FASTFETCH\\n"\n', 0o755)
        self.profile.write_text('''export PATH=/usr/local/bin:/usr/bin:/bin
fastfetch
if [ -r /etc/profile.d/workshop-motd.sh ]; then . /etc/profile.d/workshop-motd.sh; fi
''')
        self.install('--suppress-fastfetch-ssh')

    def shell(self, flags, text, ssh=False):
        env = ['env', 'PATH=/usr/local/bin:/usr/bin:/bin', 'TERM=xterm-256color',
               'HOME=' + integration.LOGIN_HOME, 'LC_ALL=C.UTF-8']
        if ssh:
            env += ['SSH_CONNECTION=192.0.2.1 12345 192.0.2.2 22', 'SSH_TTY=/dev/pts/9']
        else:
            env += ['-u', 'SSH_CONNECTION', '-u', 'SSH_TTY']
            # GNU env requires options before environment assignments.
            env = ['env', '-u', 'SSH_CONNECTION', '-u', 'SSH_TTY'] + env[1:-4]
        return integration.terminal(self.box.command(*env, '/bin/bash', flags, text), timeout=8)

    def test_ssh_login_suppresses_plain_call_and_allows_manual_command_bypass(self):
        self.fastfetch_environment()
        rc, out = self.shell('-lic', 'fastfetch; command fastfetch; printf "END_TEST\\n"', ssh=True)
        self.assertEqual(rc, 0, out)
        self.assertEqual(out.count('REAL_FASTFETCH'), 1, out)
        self.assertEqual(integration.header_count(out), 1, out)
        self.assertIn('END_TEST', out)

    def test_local_login_retains_fastfetch_and_has_no_dashboard(self):
        self.fastfetch_environment()
        rc, out = self.shell('-lic', 'fastfetch', ssh=False)
        self.assertEqual(rc, 0, out)
        self.assertEqual(out.count('REAL_FASTFETCH'), 2, out)
        self.assertEqual(integration.header_count(out), 0, out)

    def test_ssh_noninteractive_command_is_not_suppressed(self):
        self.fastfetch_environment()
        rc, out = self.shell('-lc', 'fastfetch', ssh=True)
        self.assertEqual(rc, 0, out)
        self.assertEqual(out.count('REAL_FASTFETCH'), 2, out)
        self.assertEqual(integration.header_count(out), 0, out)

    def test_nonlogin_child_shell_does_not_inherit_wrapper(self):
        self.fastfetch_environment()
        rc, out = self.shell('-lic', '/bin/bash -c fastfetch', ssh=True)
        self.assertEqual(rc, 0, out)
        self.assertEqual(out.count('REAL_FASTFETCH'), 1, out)

    def test_doctor_reads_references_without_executing_or_printing_file_text(self):
        home = self.box.path / 'home'
        (home / '.bashrc').write_text('touch /tmp/DOCTOR_MUST_NOT_EXECUTE\nfastfetch # PRIVATE_TOKEN_123\n')
        p = self.box.run('env', 'HOME=' + integration.LOGIN_HOME, '/bin/bash', str(SCRIPT), '--doctor')
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn('.bashrc:2', p.stdout)
        self.assertNotIn('PRIVATE_TOKEN_123', p.stdout + p.stderr)
        self.assertFalse((self.box.path / 'tmp/DOCTOR_MUST_NOT_EXECUTE').exists())
        self.assertIn('stage\tmicroseconds', p.stderr)


if __name__ == '__main__':
    unittest.main(verbosity=2)
