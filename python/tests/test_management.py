"""Ownership, migration, rollback and login gates; only private roots are written."""
import contextlib
import gzip
import importlib.util
import io
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = Path(os.environ.get("WORKSHOP_TEST_RUNTIME", str(ROOT / "workshop-motd.py")))
spec = importlib.util.spec_from_file_location("management_runtime", SCRIPT)
motd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(motd)


class ManagementTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="workshop-v4-install-")
        self.root = Path(self.temp.name)
        (self.root / "etc/profile.d").mkdir(parents=True)
        self.profile = self.root / "etc/profile"
        self.original = b"# Private profile\nfor f in /etc/profile.d/*.sh; do . \"$f\"; done\nexport KEEP=original"
        self.profile.write_bytes(self.original)
        self.runtime = self.root / "usr/local/bin/workshop-motd.py"
        self.hook = self.root / "etc/profile.d/workshop-motd.sh"
        self.source = self.root / "source.py"
        self.source.write_bytes(SCRIPT.read_bytes())
        self.out = io.StringIO()
        self.err = io.StringIO()

    def tearDown(self):
        self.temp.cleanup()

    def install(self, mode="preserve", expect=0, source=None):
        with contextlib.redirect_stdout(self.out), contextlib.redirect_stderr(self.err):
            code = motd.install(str(source or self.source), mode, str(self.root))
        self.assertEqual(code, expect, self.out.getvalue() + self.err.getvalue())
        return code

    def uninstall(self, expect=0):
        with contextlib.redirect_stdout(self.out), contextlib.redirect_stderr(self.err):
            code = motd.uninstall(str(self.root))
        self.assertEqual(code, expect, self.out.getvalue() + self.err.getvalue())

    def state(self):
        return tuple(p.read_bytes() if p.is_file() else None for p in (self.runtime, self.hook, self.profile))

    def set_defaults(self, path, changes):
        raw = path.read_bytes()
        values = motd._literal_defaults(raw)
        values.update(changes)
        a, b, _ = motd._company_block(raw)
        path.write_bytes(raw[:a] + motd._DEFAULTS_BEGIN + ("DEFAULTS = %r\n" % values).encode() + motd._DEFAULTS_END + raw[b:])

    def install_rc1(self):
        # Exact Python runtime from Julesc013/motd tag workshop-v4.0.0-rc.1.
        raw = gzip.decompress((ROOT / "tests/fixtures/v4-rc1.py.gz").read_bytes())
        self.assertEqual(motd._digest(raw), "a9a56c9461607c8c578c829e07555e766f2de611c6ab5b26144bf8a71e1bc1cd")
        self.assertEqual(motd._code_digest(raw), motd._RC1_CODE_SHA256)
        previous = self.root / "rc1.py"
        previous.write_bytes(raw)
        self.install(source=previous)
        motd._verify_python(self.runtime.read_bytes())

    def test_fresh_install_has_two_files_and_valid_seal(self):
        self.install()
        self.assertEqual(self.runtime.stat().st_mode & 0o777, 0o755)
        self.assertEqual(self.hook.stat().st_mode & 0o777, 0o644)
        self.assertEqual(self.profile.read_bytes(), self.original)
        motd._verify_python(self.runtime.read_bytes())
        motd._verify_hook(self.hook.read_bytes())
        self.assertEqual(list((self.root / "usr/local/bin").iterdir()), [self.runtime])
        self.assertEqual(list((self.root / "etc/profile.d").iterdir()), [self.hook])

    def test_reinstall_and_uninstall_are_idempotent(self):
        self.install()
        before = self.state()
        self.install()
        self.assertEqual(self.state(), before)
        self.assertFalse((self.root / "var/backups/workshop-motd").exists())
        self.uninstall()
        self.assertEqual(self.state(), (None, None, self.original))
        self.uninstall()
        self.assertEqual(self.state(), (None, None, self.original))

    def test_rc1_default_width_adopts_stable_default_and_adds_new_settings(self):
        self.install_rc1()
        self.set_defaults(self.runtime, {"TOP_COUNT": 1, "COMPANY_NAME": "Local Workshop"})
        self.install()
        values = motd._literal_defaults(self.runtime.read_bytes())
        self.assertEqual(values["MAX_WIDTH"], 100)
        self.assertEqual(values["TOP_COUNT"], 1)
        self.assertEqual(values["COMPANY_NAME"], "Local Workshop")
        self.assertEqual(values["ACCENT_COLOR"], "cyan")
        self.assertTrue(values["COLOR_CODED"])
        self.assertFalse(values["SHOW_PROCESS_DIAGNOSTICS"])
        self.assertFalse(values["SHOW_PROCESS_HINTS"])
        motd._verify_python(self.runtime.read_bytes())

    def test_rc1_custom_width_survives_stable_upgrade(self):
        self.install_rc1()
        self.set_defaults(self.runtime, {"MAX_WIDTH": 120})
        self.install()
        self.assertEqual(motd._literal_defaults(self.runtime.read_bytes())["MAX_WIDTH"], 120)

    def test_rc1_existing_100_column_policy_survives_stable_upgrade(self):
        self.install_rc1()
        self.set_defaults(self.runtime, {"MAX_WIDTH": 100})
        self.install()
        self.assertEqual(motd._literal_defaults(self.runtime.read_bytes())["MAX_WIDTH"], 100)

    def test_rc1_code_drift_is_refused_before_default_migration(self):
        self.install_rc1()
        self.runtime.write_bytes(self.runtime.read_bytes() + b"# unreviewed local change\n")
        before = self.state()
        self.install(expect=1)
        self.assertEqual(self.state(), before)

    def test_reviewed_custom_rc1_code_is_not_mistaken_for_known_defaults(self):
        self.install_rc1()
        raw = self.runtime.read_bytes() + b"# Reviewed local code, same VERSION text\n"
        self.runtime.write_bytes(motd._seal_python(raw))
        self.install()
        self.assertEqual(motd._literal_defaults(self.runtime.read_bytes())["MAX_WIDTH"], 160)

    def test_stable_default_width_and_explicit_160_survive_reinstall(self):
        self.install()
        self.assertEqual(motd._literal_defaults(self.runtime.read_bytes())["MAX_WIDTH"], 100)
        before = self.state()
        self.install()
        self.assertEqual(self.state(), before)
        self.set_defaults(self.runtime, {"MAX_WIDTH": 160})
        self.install()
        self.assertEqual(motd._literal_defaults(self.runtime.read_bytes())["MAX_WIDTH"], 160)

    def test_debian13_run_parts_dispatch_is_recognised(self):
        raw = b"for f in $(run-parts --list --regex '.*\\.sh$' /etc/profile.d); do . \"$f\"; done\n"
        self.profile.write_bytes(raw)
        self.install()
        self.assertEqual(self.profile.read_bytes(), raw)

    def test_nonstandard_profile_fallback_roundtrip_preserves_no_newline(self):
        raw = b"export COMPANY='keep'"
        self.profile.write_bytes(raw)
        self.install()
        first = self.profile.read_bytes()
        self.assertTrue(first.endswith(raw))
        self.assertEqual(first.count(b"# BEGIN WORKSHOP MOTD FALLBACK V3"), 1)
        self.install()
        self.assertEqual(first, self.profile.read_bytes())
        self.uninstall()
        self.assertEqual(raw, self.profile.read_bytes())

    def test_comment_reference_does_not_count_as_dispatch(self):
        self.profile.write_bytes(b"# . /etc/profile.d/workshop-motd.sh\n")
        self.install()
        self.assertIn(motd._profile_block("FALLBACK"), self.profile.read_bytes())

    def test_fastfetch_opt_in_persists_and_can_be_removed(self):
        self.install("suppress")
        self.assertTrue(self.profile.read_bytes().startswith(motd._profile_block("PREPARE")))
        before = self.state()
        self.install()
        self.assertEqual(before, self.state())
        self.install("keep")
        self.assertEqual(self.profile.read_bytes(), self.original)

    def test_edited_owned_block_prevents_install_and_uninstall(self):
        self.install("suppress")
        self.profile.write_bytes(self.profile.read_bytes().replace(b"--prepare-login", b"--edited"))
        before = self.state()
        self.install("keep", expect=1)
        self.uninstall(expect=1)
        self.assertEqual(before, self.state())

    def test_duplicate_block_prevents_publication(self):
        self.profile.write_bytes(motd._profile_block("PREPARE") * 2 + self.original)
        before = self.state()
        self.install(expect=1)
        self.assertEqual(before, self.state())

    def test_hook_drift_prevents_overwrite(self):
        self.install()
        self.hook.write_bytes(self.hook.read_bytes() + b"# local modification\n")
        before = self.state()
        self.install(expect=1)
        self.uninstall(expect=1)
        self.assertEqual(before, self.state())

    def test_runtime_code_drift_prevents_upgrade(self):
        self.install()
        self.runtime.write_bytes(self.runtime.read_bytes() + b"# local code change\n")
        before = self.state()
        self.install(expect=1)
        self.uninstall(expect=1)
        self.assertEqual(before, self.state())

    def test_explicit_reinstall_of_edited_installed_source_reseals_it(self):
        self.install()
        self.runtime.write_bytes(self.runtime.read_bytes() + b"# reviewed local code\n")
        self.install(source=self.runtime)
        motd._verify_python(self.runtime.read_bytes())
        self.assertIn(b"# reviewed local code", self.runtime.read_bytes())
        self.uninstall()

    def test_editable_defaults_survive_upgrade_without_invalidating_code_seal(self):
        self.install()
        self.set_defaults(self.runtime, {"TOP_COUNT": 1, "COMPANY_NAME": "Local Workshop"})
        motd._verify_python(self.runtime.read_bytes())
        self.install()
        values = motd._literal_defaults(self.runtime.read_bytes())
        self.assertEqual(values["TOP_COUNT"], 1)
        self.assertEqual(values["COMPANY_NAME"], "Local Workshop")
        self.uninstall()

    def test_nonliteral_defaults_are_rejected_without_execution(self):
        raw = self.source.read_bytes()
        a, b, _ = motd._company_block(raw)
        payload = b"DEFAULTS = __import__('os').system('touch /tmp/NEVER_EXECUTE_MOTD_TEST')\n"
        self.source.write_bytes(raw[:a] + motd._DEFAULTS_BEGIN + payload + motd._DEFAULTS_END + raw[b:])
        self.install(expect=1)
        self.assertFalse(self.runtime.exists())
        self.assertFalse(Path("/tmp/NEVER_EXECUTE_MOTD_TEST").exists())

    def test_unknown_installed_setting_is_not_silently_discarded(self):
        self.install()
        self.set_defaults(self.runtime, {"MY_CUSTOM_SETTING": "preserve"})
        before = self.state()
        self.install(expect=1)
        self.assertEqual(before, self.state())

    def test_malformed_source_prevents_publication(self):
        self.source.write_bytes(self.source.read_bytes() + b"\nif then\n")
        self.install(expect=1)
        self.assertFalse(self.runtime.exists())
        self.assertFalse(self.hook.exists())

    def test_invalid_profile_syntax_prevents_publication(self):
        self.profile.write_bytes(b"if then\n")
        self.install(expect=1)
        self.assertFalse(self.runtime.exists())
        self.assertFalse(self.hook.exists())

    def test_symlink_hook_is_refused(self):
        victim = self.root / "victim"
        victim.write_bytes(b"unchanged")
        self.hook.symlink_to(victim)
        self.install(expect=1)
        self.assertEqual(victim.read_bytes(), b"unchanged")
        self.assertFalse(self.runtime.exists())

    def test_symlink_profile_is_refused(self):
        victim = self.root / "victim"
        self.profile.rename(victim)
        self.profile.symlink_to(victim)
        self.install(expect=1)
        self.assertEqual(victim.read_bytes(), self.original)

    def test_symlink_parent_directory_is_refused(self):
        (self.root / "usr").mkdir()
        elsewhere = self.root / "elsewhere"
        elsewhere.mkdir()
        (self.root / "usr/local").symlink_to(elsewhere)
        self.install(expect=1)
        self.assertEqual(list(elsewhere.iterdir()), [])

    def test_group_writable_managed_file_is_refused(self):
        self.profile.chmod(0o664)
        self.install(expect=1)
        self.assertFalse(self.runtime.exists())

    def test_user_owned_interpreter_is_rejected_for_production(self):
        candidate = self.root / "python"
        candidate.write_text("#!/bin/sh\n")
        candidate.chmod(0o755)
        if os.geteuid() == 0:
            os.chown(str(candidate), 1000, 1000)
        with self.assertRaisesRegex(motd.ManagementError, "Untrusted Python interpreter"):
            motd._validate_interpreter(str(candidate))

    def test_writable_interpreter_is_rejected(self):
        candidate = self.root / "python"
        candidate.write_text("#!/bin/sh\n")
        candidate.chmod(0o777)
        with self.assertRaisesRegex(motd.ManagementError, "Untrusted Python interpreter"):
            motd._validate_interpreter(str(candidate), owner=os.geteuid())

    def test_writable_interpreter_parent_is_rejected(self):
        parent = self.root / "unsafe-bin"
        parent.mkdir()
        candidate = parent / "python"
        candidate.write_text("#!/bin/sh\n")
        candidate.chmod(0o755)
        parent.chmod(0o777)
        with self.assertRaisesRegex(motd.ManagementError, "unsafe-bin"):
            motd._validate_interpreter(str(candidate), owner=os.geteuid())

    def test_unreviewed_legacy_extension_does_not_get_duplicate_hook(self):
        (self.root / "etc/profile.d/zz-motd.sh").write_text("echo old\n")
        self.install(expect=1)
        self.assertFalse(self.runtime.exists())

    def test_legacy_rc2_migrates_literals_and_expands_only_default_deadlines(self):
        data = gzip.decompress((ROOT / "tests/fixtures/v3-rc2.sh.gz").read_bytes())
        self.assertEqual(motd._digest(data), "b87765dbc846ed8e38dcf957c247635a889d7e64c787660becb0662fe52cef76")
        a, b, _ = motd._company_block(data, legacy=True)
        data = data[:a] + data[a:b].replace(b"TOP_COUNT=3", b"TOP_COUNT=1").replace(b"COMPANY_NAME='Interactive'", b"COMPANY_NAME='Company Local'") + data[b:]
        self.hook.write_bytes(data)
        self.install()
        values = motd._literal_defaults(self.runtime.read_bytes())
        self.assertEqual(values["TOP_COUNT"], 1)
        self.assertEqual(values["COMPANY_NAME"], "Company Local")
        self.assertEqual(values["MAX_WIDTH"], 100)
        for key in ("TOTAL_BUDGET_MS", "PROCESS_BUDGET_MS", "PROBE_TIMEOUT_MS"):
            self.assertEqual(values[key], 0 if key == "PROCESS_BUDGET_MS" else 2000)
        backups = list((self.root / "var/backups/workshop-motd").glob("change-*/etc/profile.d/workshop-motd.sh"))
        self.assertTrue(any(p.read_bytes() == data for p in backups))

    def test_legacy_custom_width_survives_stable_upgrade(self):
        data = gzip.decompress((ROOT / "tests/fixtures/v3-rc2.sh.gz").read_bytes())
        a, b, _ = motd._company_block(data, legacy=True)
        self.hook.write_bytes(data[:a] + data[a:b].replace(b"MAX_WIDTH=160", b"MAX_WIDTH=120") + data[b:])
        self.install()
        self.assertEqual(motd._literal_defaults(self.runtime.read_bytes())["MAX_WIDTH"], 120)

    def test_legacy_nondefault_timeout_is_preserved(self):
        data = gzip.decompress((ROOT / "tests/fixtures/v3-rc2.sh.gz").read_bytes())
        a, b, _ = motd._company_block(data, legacy=True)
        self.hook.write_bytes(data[:a] + data[a:b].replace(b"TOTAL_BUDGET_MS=400", b"TOTAL_BUDGET_MS=3000") + data[b:])
        self.install()
        self.assertEqual(motd._literal_defaults(self.runtime.read_bytes())["TOTAL_BUDGET_MS"], 3000)

    def test_legacy_code_modification_is_refused(self):
        data = gzip.decompress((ROOT / "tests/fixtures/v3-rc2.sh.gz").read_bytes())
        self.hook.write_bytes(data.replace(b"wm_main() {", b"wm_main() { # changed"))
        before = self.state()
        self.install(expect=1)
        self.assertEqual(self.state(), before)

    def test_legacy_computed_shell_settings_are_refused_without_execution(self):
        data = gzip.decompress((ROOT / "tests/fixtures/v3-rc2.sh.gz").read_bytes())
        a, b, _ = motd._company_block(data, legacy=True)
        for expression in (b"$USER", b'"$(hostname)"', b"foo;true", b'"\\$USER"'):
            changed = data[:a] + data[a:b].replace(b"COMPANY_NAME='Interactive'", b"COMPANY_NAME=" + expression) + data[b:]
            with self.subTest(expression=expression), self.assertRaises(motd.ManagementError):
                motd._legacy_defaults(changed)

    def test_legacy_quoted_dollar_and_unquoted_hash_are_preserved_literally(self):
        data = gzip.decompress((ROOT / "tests/fixtures/v3-rc2.sh.gz").read_bytes())
        a, b, _ = motd._company_block(data, legacy=True)
        for expression, expected in ((b"'$USER # literal'", "$USER # literal"), (b"foo#bar", "foo#bar"),
                                     (b"'123'", "123"), (b"'true'", "true"), (b"'()'", "()")):
            changed = data[:a] + data[a:b].replace(b"COMPANY_NAME='Interactive'", b"COMPANY_NAME=" + expression) + data[b:]
            with self.subTest(expression=expression):
                self.assertEqual(motd._legacy_defaults(changed)["COMPANY_NAME"], expected)

    def test_publication_failure_rolls_back_all_applied_changes(self):
        self.install()
        before = self.state()
        self.source.write_bytes(self.source.read_bytes() + b"# New reviewed code\n")
        original = os.replace
        failed = [False]
        def fail_profile(src, dst):
            if str(dst) == str(self.profile) and not failed[0]:
                failed[0] = True
                raise OSError("injected profile publication failure")
            return original(src, dst)
        with mock.patch.object(motd.os, "replace", side_effect=fail_profile):
            self.install("suppress", expect=1)
        self.assertTrue(failed[0])
        self.assertEqual(before, self.state())
        self.assertFalse(list(self.root.rglob(".workshop-stage-*")))
        self.assertIn("rolled back", self.err.getvalue())

    def test_concurrent_change_is_detected_before_publication(self):
        self.install()
        old = motd._snapshot(str(self.runtime), os.geteuid())
        snapshots = {str(self.runtime): old}
        self.runtime.write_bytes(self.runtime.read_bytes() + b"# concurrent admin\n")
        before = self.runtime.read_bytes()
        with self.assertRaises(motd.ManagementError):
            motd._publish_changes([(str(self.runtime), b"new", 0o755)], snapshots, str(self.root), os.geteuid())
        self.assertEqual(before, self.runtime.read_bytes())

    def test_doctor_never_executes_or_prints_startup_contents(self):
        home = self.root / "home"
        home.mkdir()
        marker = self.root / "must-not-exist"
        (home / ".bashrc").write_text("touch %s\nfastfetch # SECRET_MARKER_900\n" % marker)
        with mock.patch.dict(os.environ, {"HOME": str(home)}), contextlib.redirect_stdout(self.out):
            self.assertEqual(motd.doctor(str(self.source)), 0)
        self.assertIn(".bashrc:2", self.out.getvalue())
        self.assertNotIn("SECRET_MARKER_900", self.out.getvalue())
        self.assertFalse(marker.exists())

    def test_hook_is_syntactically_valid_in_bash_and_dash(self):
        self.install()
        for shell in ("/bin/bash", "/bin/dash"):
            if not Path(shell).exists():
                continue
            p = subprocess.run([shell, "-n", str(self.hook)], capture_output=True)
            self.assertEqual(p.returncode, 0, p.stderr)

    def test_executing_hook_is_silent_and_non_bash_source_is_silent(self):
        self.install()
        for argv in (["/bin/bash", str(self.hook)], ["/bin/sh", "-c", '. "$1"; printf SUCCESS', "sh", str(self.hook)]):
            p = subprocess.run(argv, capture_output=True)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertEqual(p.stdout, b"SUCCESS" if argv[0] == "/bin/sh" else b"")


class BashLoginGateTests(unittest.TestCase):
    """Actual interactive Bash shells over PTYs in private system mounts."""
    @classmethod
    def setUpClass(cls):
        if not shutil.which("bwrap"):
            raise unittest.SkipTest("bwrap unavailable; never alter the host login files")
        checked = subprocess.run(["bwrap", "--unshare-user", "--uid", "0", "--gid", "0", "--ro-bind", "/", "/", "true"], capture_output=True)
        if checked.returncode:
            raise unittest.SkipTest("bwrap user namespaces unavailable: " + checked.stderr.decode().strip())
        loader = importlib.util.spec_from_file_location("ssh_test_helpers", ROOT / "tools/test_ssh.py")
        cls.helpers = importlib.util.module_from_spec(loader)
        loader.loader.exec_module(cls.helpers)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="workshop-v4-bash-")
        self.box = self.helpers.Sandbox(Path(self.temp.name), SCRIPT, root=True)
        self.profile = self.box.path / "etc/profile"
        self.profile.write_text("export PATH=/usr/local/bin:/usr/bin:/bin\nfastfetch\n. /etc/profile.d/workshop-motd.sh\n")
        self.helpers.write(self.box.path / "local/bin/fastfetch", '#!/bin/sh\nprintf "REAL_FASTFETCH\\n"\n', 0o755)
        result = self.box.run(self.box.python, str(SCRIPT), "--install", "--suppress-fastfetch-ssh")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def tearDown(self):
        self.temp.cleanup()

    def shell(self, flags, code, ssh=True, terminal=True):
        command = ["/usr/bin/env", "-u", "_WORKSHOP_MOTD_SESSION", "-u", "SSH_CONNECTION", "-u", "SSH_TTY",
                   "HOME=" + self.helpers.LOGIN_HOME, "TERM=xterm-256color", "LANG=C.UTF-8"]
        if ssh:
            command += ["SSH_CONNECTION=192.0.2.1 1234 192.0.2.2 22", "SSH_TTY=/dev/pts/9"]
        command += ["/bin/bash", flags, code]
        if terminal:
            return self.helpers.terminal(self.box.command(*command), timeout=8)
        result = self.box.run(*command)
        return result.returncode, result.stdout + result.stderr

    def test_interactive_ssh_suppresses_plain_fastfetch_but_keeps_command_bypass(self):
        code, output = self.shell("-lic", "fastfetch; command fastfetch; printf '__DONE__\\n'")
        self.assertEqual(code, 0, output)
        self.assertEqual(output.count("REAL_FASTFETCH"), 1, output)
        self.assertEqual(self.helpers.header_count(output), 1, output)
        self.assertIn("__DONE__", output)

    def test_local_login_keeps_fastfetch_without_dashboard(self):
        code, output = self.shell("-lic", "fastfetch", ssh=False)
        self.assertEqual(code, 0, output)
        self.assertEqual(output.count("REAL_FASTFETCH"), 2, output)
        self.assertEqual(self.helpers.header_count(output), 0, output)

    def test_noninteractive_ssh_command_keeps_fastfetch_without_dashboard(self):
        code, output = self.shell("-lc", "fastfetch")
        self.assertEqual(code, 0, output)
        self.assertEqual(output.count("REAL_FASTFETCH"), 2, output)
        self.assertEqual(self.helpers.header_count(output), 0, output)

    def test_nonlogin_child_does_not_inherit_fastfetch_wrapper(self):
        code, output = self.shell("-lic", "bash -c fastfetch")
        self.assertEqual(code, 0, output)
        self.assertEqual(output.count("REAL_FASTFETCH"), 1, output)
        self.assertEqual(self.helpers.header_count(output), 1, output)

    def test_interactive_nonlogin_shell_is_silent(self):
        code, output = self.shell("-ic", ". /etc/profile.d/workshop-motd.sh; printf '__DONE__\\n'")
        self.assertEqual(code, 0, output)
        self.assertEqual(self.helpers.header_count(output), 0, output)
        self.assertIn("__DONE__", output)

    def test_interactive_shell_with_piped_stdout_is_silent(self):
        code, output = self.shell("-lic", "printf '__DONE__\\n'", terminal=False)
        self.assertEqual(code, 0, output)
        self.assertEqual(self.helpers.header_count(output), 0, output)
        self.assertIn("__DONE__", output)


if __name__ == "__main__":
    unittest.main(verbosity=2)
