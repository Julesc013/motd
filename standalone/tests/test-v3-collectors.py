#!/usr/bin/env python3
"""V3 regressions from the Debian 13 workshop capture (addresses redacted).

Tests execute the shipped functions, not another collector implementation.
Provider fixtures are synthetic; the deadline test uses real bounded commands.
"""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'workshop-motd.sh'
FIXTURE = ROOT / 'tests/fixtures/workshop'


def logind(session_id='10', name='workshop', tty='', host='192.0.2.15',
           timestamp='Wed 2026-12-02 17:43:25 AEDT', service='sshd',
           seat='', display='', session_class='user', state='active'):
    return '\n'.join('{}={}'.format(k, v) for k, v in (
        ('Id', session_id), ('Name', name), ('TTY', tty), ('RemoteHost', host),
        ('Timestamp', timestamp), ('Service', service), ('Seat', seat),
        ('Display', display), ('Class', session_class), ('State', state))) + '\n\n'


class CollectorV3Tests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='motd-v3-collectors-')
        self.path = Path(self.temp.name)
        self.data = self.path / 'fixture'
        shutil.copytree(FIXTURE, self.data)
        (self.data / 'loginctl').write_text('')

    def tearDown(self):
        self.temp.cleanup()

    def invoke(self, code, env=None):
        source = SCRIPT.read_text()
        definitions = source[source.index('set +e +u\n'):source.index('\nif ((BASH_VERSINFO[0]')]
        harness = self.path / 'harness.sh'
        harness.write_text(definitions + '\n' + code)
        environment = dict(os.environ, TERM='dumb', LC_ALL='C')
        for name in ('SSH_TTY', 'SSH_CONNECTION', 'XDG_SESSION_ID'):
            environment.pop(name, None)
        if env:
            environment.update(env)
        result = subprocess.run(['bash', str(harness), str(self.data)],
                                capture_output=True, text=True, timeout=5, env=environment)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, '')
        return result.stdout

    def sessions(self, who, logins='', live=False, env=None):
        (self.data / 'who').write_text(who)
        (self.data / 'loginctl').write_text(logins)
        code = 'WM_FIXTURE=$1; WM_USER=workshop\n'
        if live:
            code += r'''
SESSION_DATA=$1; WM_FIXTURE=''
wm_observe() { wm_read "$SESSION_DATA/$1"; }
wm_run() {
    if [[ $2 == loginctl && $3 == list-sessions ]]; then WM_OUT='10 1000 workshop'; return 0; fi
    if [[ $2 == loginctl && $3 == show-session ]]; then wm_read "$SESSION_DATA/loginctl"; return $?; fi
    return 1
}
'''
        code += r'''
wm_collect_sessions
printf 'NOTE\t%s\n' "$WM_SESSIONS_NOTE"
for row in "${WM_SESSION_ROWS[@]}"; do printf 'ROW\t%s\n' "$row"; done
'''
        output = self.invoke(code, env=env)
        rows = [line.split('\t', 1)[1].split('|') for line in output.splitlines() if line.startswith('ROW\t')]
        return rows, output

    def test_classic_iso_who(self):
        rows, _ = self.sessions('workshop pts/1 2026-12-02 17:43 (192.0.2.15)\n')
        self.assertEqual(rows, [['workshop', 'pts/1', '2026-12-02 17:43', '192.0.2.15']])

    def test_classic_c_locale_month_who(self):
        rows, _ = self.sessions('workshop pts/1 Dec  2 17:43 (192.0.2.15)\n')
        self.assertEqual(rows, [['workshop', 'pts/1', 'Dec 2 17:43', '192.0.2.15']])

    def test_systemd_service_prefix_with_iso_date(self):
        rows, _ = self.sessions('workshop sshd pts/1 2026-12-02 17:43 (192.0.2.15)\n')
        self.assertEqual(rows[0][1:], ['pts/1', '2026-12-02 17:43', '192.0.2.15'])

    def test_workshop_capture_shape(self):
        rows, _ = self.sessions('workshop sshd pts/1 Dec  2 17:43 (192.0.2.15)\n'
                                'workshop seat0 Nov 30 16:30 (:0)\n')
        self.assertEqual(rows, [['workshop', 'pts/1', 'Dec 2 17:43', '192.0.2.15'],
                                ['workshop', 'seat0', 'Nov 30 16:30', ':0']])

    def test_missing_logind_tty_matches_who_by_minute_and_source(self):
        rows, _ = self.sessions('workshop sshd pts/1 Dec 2 17:43 (192.0.2.15)\n', logind())
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][1], 'pts/1')

    def test_graphical_seat_and_display_merge(self):
        rows, _ = self.sessions('workshop seat0 Nov 30 16:30 (:0)\n',
                                logind(host='', timestamp='Mon 2026-11-30 16:30:00 AEDT',
                                       service='lightdm', seat='seat0', display=':0'))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][1:], ['seat0', 'Nov 30 16:30', ':0'])

    def test_distinct_same_account_remote_sessions_retained(self):
        who = ('workshop sshd pts/1 Dec 2 17:43 (192.0.2.15)\n'
               'workshop sshd pts/2 Dec 2 17:44 (192.0.2.15)\n')
        data = logind() + logind(session_id='11', timestamp='Wed 2026-12-02 17:44:03 AEDT')
        rows, _ = self.sessions(who, data)
        self.assertEqual([r[1] for r in rows], ['pts/1', 'pts/2'])

    def test_same_minute_same_host_merge_is_one_to_one(self):
        who = ('workshop sshd pts/1 Dec 2 17:43 (192.0.2.15)\n'
               'workshop sshd pts/2 Dec 2 17:43 (192.0.2.15)\n')
        data = logind() + logind(session_id='11') + logind(session_id='12')
        rows, _ = self.sessions(who, data)
        self.assertEqual([r[1] for r in rows], ['pts/1', 'pts/2', 'session:12'])

    def test_same_host_with_different_login_minute_is_not_collapsed(self):
        rows, _ = self.sessions('workshop sshd pts/1 Dec 2 17:42 (192.0.2.15)\n', logind())
        self.assertEqual(len(rows), 2)

    def test_different_hosts_are_not_collapsed(self):
        rows, _ = self.sessions('workshop sshd pts/1 Dec 2 17:43 (192.0.2.16)\n', logind())
        self.assertEqual(len(rows), 2)

    def test_explicit_different_years_are_not_collapsed(self):
        rows, _ = self.sessions('workshop sshd pts/1 2025-12-02 17:43 (192.0.2.15)\n', logind())
        self.assertEqual(len(rows), 2)

    def test_no_pty_sessions_keep_multiplicity(self):
        who = 'workshop sshd Dec 2 17:43 (192.0.2.15)\n' * 2
        rows, _ = self.sessions(who, logind() + logind(session_id='11'))
        self.assertEqual(len(rows), 2)
        self.assertTrue(all(r[1] == 'no-tty' for r in rows))

    def test_malformed_who_is_skipped_and_marked_partial(self):
        rows, text = self.sessions('bad malicious 2026-12-02\nworkshop pts/1 Dec 2 17:43 (192.0.2.15)\n')
        self.assertEqual(len(rows), 1)
        self.assertIn('who partial', text)

    def test_greeter_and_closing_logind_records_excluded(self):
        data = logind(session_class='greeter') + logind(session_id='11', state='closing')
        rows, _ = self.sessions('', data)
        self.assertEqual(rows, [])

    def test_current_ssh_does_not_duplicate_service_prefixed_who(self):
        env = {'SSH_TTY': '/dev/pts/1', 'SSH_CONNECTION': '192.0.2.15 45678 192.0.2.20 22'}
        rows, _ = self.sessions('workshop sshd pts/1 Dec 2 17:43 (192.0.2.15)\n', logind(), live=True, env=env)
        self.assertEqual(len(rows), 1)

    def test_exact_xdg_session_recovers_missing_current_tty(self):
        env = {'SSH_TTY': '/dev/pts/1', 'SSH_CONNECTION': '192.0.2.15 45678 192.0.2.20 22', 'XDG_SESSION_ID': '10'}
        rows, _ = self.sessions('', logind(), live=True, env=env)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][1], 'pts/1')

    def test_exact_xdg_session_enriches_no_tty_who(self):
        env = {'SSH_TTY': '/dev/pts/1', 'SSH_CONNECTION': '192.0.2.15 45678 192.0.2.20 22', 'XDG_SESSION_ID': '10'}
        rows, _ = self.sessions('workshop sshd Dec 2 17:43 (192.0.2.15)\n', logind(), live=True, env=env)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][1], 'pts/1')

    def test_process_snapshot_precedes_slow_optional_providers(self):
        output = self.invoke(r'''
stages=()
wm_stage() { stages+=("$1"); shift; "$@"; }
wm_observe() { wm_run 150 sleep 0.25; }
wm_main --show --plain --ascii >/dev/null
printf 'FIRST=%s\nCOUNT=%s\nSOURCE=%s\n' "${stages[0]}" "$WM_PROC_COUNT" "$WM_PROCESS_SOURCE_OK"
printf '%s\n' "${WM_DIAGNOSTICS[@]}"
''')
        self.assertIn('FIRST=processes', output)
        self.assertIn('SOURCE=1', output)
        count = int(next(line.split('=', 1)[1] for line in output.splitlines() if line.startswith('COUNT=')))
        self.assertGreater(count, 0)
        self.assertIn('timed out', output)

    def test_process_allowance_preserves_overall_deadline_and_state(self):
        output = self.invoke(r'''
wm_now_ms; WM_DEADLINE_MS=$((WM_NOW_MS+60)); original=$WM_DEADLINE_MS
wm_collect_processes() {
    wm_now_ms
    printf 'REMAINING=%s\n' "$((WM_DEADLINE_MS-WM_NOW_MS))"
    WM_BUDGET_EXHAUSTED=true
}
wm_collect_priority_processes
printf 'PRESERVED=%s\nEXHAUSTED=%s\n' "$((WM_DEADLINE_MS==original))" "$WM_BUDGET_EXHAUSTED"
''')
        remaining = int(output.splitlines()[0].split('=', 1)[1])
        self.assertLessEqual(remaining, 60)
        self.assertGreaterEqual(remaining, 0)
        self.assertIn('PRESERVED=1', output)
        self.assertIn('EXHAUSTED=false', output)

    def test_probe_reasons_distinguish_timeout_missing_and_budget(self):
        output = self.invoke(r'''
wm_now_ms; WM_DEADLINE_MS=$((WM_NOW_MS+500))
wm_run 20 sleep 0.2
wm_run 30 workshop-motd-test-command-that-does-not-exist
WM_DEADLINE_MS=0; wm_run 30 true
printf '%s\n' "${WM_DIAGNOSTICS[@]}"
''')
        self.assertIn('sleep: timed out (20 ms allowance)', output)
        self.assertIn('command not installed', output)
        self.assertIn('collection allowance exhausted', output)


if __name__ == '__main__':
    unittest.main(verbosity=2)
