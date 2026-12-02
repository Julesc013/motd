"""Presentation/session regressions and actual-PTY compatibility with V3 RC2."""
import copy
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

PROJECT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('workshop_motd_presentation', PROJECT / 'workshop-motd.py')
MOTD = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MOTD)
CAPTURE_SPEC = importlib.util.spec_from_file_location('motd_capture_test', PROJECT / 'tools/capture.py')
CAPTURE = importlib.util.module_from_spec(CAPTURE_SPEC)
CAPTURE_SPEC.loader.exec_module(CAPTURE)


class Context:
    """Read-only provider substitute: tests specify observations, never commands."""
    def __init__(self, who='', login='', live=False, env=None, who_rc=0, login_rc=0):
        self.cfg = dict(MOTD.DEFAULTS)
        self.data = {'USER': 'workshop'}
        self.fixture = '' if live else '/nonexistent-test-fixture'
        self.env = env or {}
        self.observations = {'who': (who, who_rc), 'loginctl': (login, login_rc),
                             'loginctl-list': ('10 1000 workshop\n', login_rc)}
        self.source = str(PROJECT / 'workshop-motd.py')
        self.columns = 80
        self.colour = False
        self.unicode = False
        self.width = 76
        self.margin = '  '

    def observe(self, name, argv, timeout_ms=None):
        return self.observations.get(name, ('', 1))

    def read(self, path, limit=1048576):
        return ''

    def command(self, name):
        return '/usr/bin/top' if name == 'top' else None


def logind(session_id='10', name='workshop', tty='', host='192.0.2.15',
           timestamp='Wed 2026-12-02 17:43:00 AEDT', service='sshd',
           seat='', display='', session_class='user', state='active'):
    return ''.join('%s=%s\n' % item for item in (
        ('Id', session_id), ('Name', name), ('TTY', tty), ('RemoteHost', host),
        ('Timestamp', timestamp), ('Service', service), ('Seat', seat),
        ('Display', display), ('Class', session_class), ('State', state))) + '\n'


class Sessions(unittest.TestCase):
    def collect(self, who, login='', **kw):
        ctx = Context(who, login, **kw)
        MOTD.collect_sessions(ctx)
        return ctx.data

    def test_traditional_and_systemd_who_dates(self):
        for source in ('workshop pts/1 2026-12-02 17:43 (192.0.2.15)',
                       'workshop pts/1 Dec  2 17:43 (192.0.2.15)',
                       'workshop sshd pts/1 2026-12-02 17:43 (192.0.2.15)',
                       'workshop sshd pts/1 Dec  2 17:43 (192.0.2.15)'):
            with self.subTest(source=source):
                row = self.collect(source)['SESSION_ROWS'][0]
                self.assertEqual(row[:2], ('workshop', 'pts/1'))
                self.assertEqual(row[3], '192.0.2.15')

    def test_missing_logind_tty_matches_minute_and_host(self):
        d = self.collect('workshop sshd pts/1 Dec 2 17:43 (192.0.2.15)\n', logind())
        self.assertEqual(len(d['SESSION_ROWS']), 1)
        self.assertEqual(d['SESSIONS_NOTE'], 'who + logind')

    def test_graphical_seat_is_not_an_ssh_session(self):
        d = self.collect('workshop seat0 Nov 30 16:30 (:0)\n', logind(seat='seat0', display=':0', host='', service='lightdm'))
        self.assertEqual(len(d['SESSION_ROWS']), 1)

    def test_repeated_account_same_host_distinct_minutes(self):
        who = 'workshop sshd pts/1 Dec 2 17:43 (192.0.2.15)\nworkshop sshd pts/2 Dec 2 17:44 (192.0.2.15)\n'
        d = self.collect(who, logind() + logind(session_id='11', timestamp='Wed 2026-12-02 17:44:03 AEDT'))
        self.assertEqual([r[1] for r in d['SESSION_ROWS']], ['pts/1', 'pts/2'])

    def test_matching_is_one_to_one_not_host_deduplication(self):
        who = 'workshop sshd pts/1 Dec 2 17:43 (192.0.2.15)\nworkshop sshd pts/2 Dec 2 17:43 (192.0.2.15)\n'
        d = self.collect(who, logind() + logind(session_id='11') + logind(session_id='12'))
        self.assertEqual([r[1] for r in d['SESSION_ROWS']], ['pts/1', 'pts/2', 'session:12'])

    def test_mismatching_time_host_or_year_does_not_merge(self):
        for who in ('workshop sshd pts/1 Dec 2 17:42 (192.0.2.15)\n',
                    'workshop sshd pts/1 Dec 2 17:43 (192.0.2.16)\n',
                    'workshop sshd pts/1 2025-12-02 17:43 (192.0.2.15)\n'):
            with self.subTest(who=who):
                self.assertEqual(len(self.collect(who, logind())['SESSION_ROWS']), 2)

    def test_no_pty_sessions_keep_multiplicity(self):
        d = self.collect('workshop sshd Dec 2 17:43 (192.0.2.15)\n' * 2, logind() + logind(session_id='11'))
        self.assertEqual([r[1] for r in d['SESSION_ROWS']], ['no-tty', 'no-tty'])

    def test_malformed_who_is_partial(self):
        d = self.collect('bad malicious 2026-12-02\nworkshop pts/1 Dec 2 17:43 (192.0.2.15)\n')
        self.assertEqual(len(d['SESSION_ROWS']), 1)
        self.assertIn('who partial', d['SESSIONS_NOTE'])

    def test_closing_and_greeter_sessions_are_excluded(self):
        self.assertEqual(self.collect('', logind(session_class='greeter') + logind(session_id='11', state='closing'))['SESSION_ROWS'], [])

    def test_current_ssh_does_not_duplicate_registered_session(self):
        env = {'SSH_TTY': '/dev/pts/1', 'SSH_CONNECTION': '192.0.2.15 123 192.0.2.1 22'}
        d = self.collect('workshop sshd pts/1 Dec 2 17:43 (192.0.2.15)\n', logind(), live=True, env=env)
        self.assertEqual(len(d['SESSION_ROWS']), 1)

    def test_xdg_session_links_missing_tty(self):
        env = {'SSH_TTY': '/dev/pts/1', 'SSH_CONNECTION': '192.0.2.15 123 192.0.2.1 22', 'XDG_SESSION_ID': '10'}
        for who in ('', 'workshop sshd Dec 2 17:43 (192.0.2.15)\n'):
            with self.subTest(who=who):
                d = self.collect(who, logind(), live=True, env=env)
                self.assertEqual(len(d['SESSION_ROWS']), 1)
                self.assertEqual(d['SESSION_ROWS'][0][1], 'pts/1')

    def test_current_ssh_survives_unavailable_providers(self):
        env = {'SSH_TTY': '/dev/pts/9', 'SSH_CONNECTION': '192.0.2.15 123 192.0.2.1 22'}
        d = self.collect('', '', live=True, env=env, who_rc=1, login_rc=1)
        self.assertEqual(d['SESSION_ROWS'], [('workshop', 'pts/9', 'current SSH', '192.0.2.15')])
        self.assertEqual(d['SESSIONS_NOTE'], 'session sources unavailable + current SSH')

    def test_zero_unavailable_and_empty_success_are_distinct(self):
        self.assertEqual(self.collect('', '', who_rc=1, login_rc=1)['SESSIONS_NOTE'], 'session sources unavailable')
        self.assertEqual(self.collect('', '')['SESSIONS_NOTE'], 'who + logind')

    def test_sessions_are_never_capped_by_top_count(self):
        who = ''.join('user%d pts/%d Dec 2 17:43 (192.0.2.15)\n' % (i, i) for i in range(150))
        ctx = Context(who)
        ctx.cfg['TOP_COUNT'] = 1
        MOTD.collect_sessions(ctx)
        self.assertEqual(len(ctx.data['SESSION_ROWS']), 150)
        output = MOTD.render(ctx)
        self.assertIn('user149', output)

    def test_terminal_escape_input_is_sanitized(self):
        ctx = Context('workshop pts/1 Dec 2 17:43 (\x1b[31mevil)\n')
        MOTD.collect_sessions(ctx)
        self.assertNotIn('\x1b', MOTD.render(ctx))


class Presentation(unittest.TestCase):
    def test_metric_format_uses_integer_truncation(self):
        self.assertEqual(MOTD.human(1024), '1.0 KiB')
        self.assertEqual(MOTD.human(1999), '1.9 KiB')
        self.assertEqual(MOTD.human(1024**5), '1.0 PiB')
        self.assertEqual(MOTD.number(1999, 1024), '1.9')
        self.assertEqual(MOTD.number(-1, 1), '?')

    def test_clipping_and_cell_safe_values(self):
        self.assertEqual(MOTD.fit('abcdef', 5), 'ab...')
        self.assertEqual(MOTD.fit('abcdef', 3), 'abc')
        self.assertEqual(MOTD.fit('7', 3, True), '  7')
        self.assertEqual(MOTD.clean('a\x1b[31m\né|b'), 'a [31m ?/b')

    def test_adaptive_process_sections_have_no_blank_dummy_rows(self):
        for count in (0, 1, 2, 3):
            with self.subTest(count=count):
                ctx = Context()
                ctx.data.update(TOP_CPU=[(str(100+i), 'user', 100, 'cpu%d' % i) for i in range(count)],
                                TOP_RAM=[(str(200+i), 'user', 1024, 'ram%d' % i) for i in range(count)],
                                TOP_IO=[(str(300+i), 'user', 1024, 2048, 3072, 'io%d' % i) for i in range(count)])
                output = MOTD.render(ctx)
                self.assertNotIn('\n  -\n', output)
                if count:
                    self.assertEqual(sum('cpu' + str(i) in output for i in range(3)), count)
                    self.assertEqual(sum('ram' + str(i) in output for i in range(3)), count)
                    self.assertEqual(sum('io' + str(i) in output for i in range(3)), count)
                else:
                    self.assertIn('Top processes: run top', output)
                    self.assertNotIn('CPU % (lifetime avg)', output)
                    self.assertNotIn('Top disk I/O', output)

    def test_partial_cpu_only_is_explicit_and_offers_a_command(self):
        ctx = Context()
        ctx.cfg['SHOW_TOP_IO'] = False
        ctx.data.update(TOP_CPU=[('123', 'user', 100, 'busy')], TOP_RAM=[('123', 'user', 1024, 'busy')],
                        PROC_PARTIAL=1, PROCESS_NOTE='CPU: lifetime avg; RAM: current RSS; time budget reached')
        output = MOTD.render(ctx)
        self.assertIn('Partial process snapshot', output)
        self.assertIn('time budget reached', ' '.join(output.split()))
        self.assertIn('Top processes: run top', output)

    def test_disabled_collectors_do_not_generate_hints(self):
        ctx = Context()
        for key in ('SHOW_TOP_CPU', 'SHOW_TOP_RAM', 'SHOW_TOP_IO'):
            ctx.cfg[key] = False
        self.assertNotIn('run top', MOTD.render(ctx))

    def test_terminal_capabilities_and_no_color(self):
        cases = (
            ({'TERM': 'xterm-256color', 'LANG': 'C.UTF-8'}, True, True, True),
            ({'TERM': 'xterm-256color', 'LANG': 'C.UTF-8', 'NO_COLOR': '1'}, True, False, True),
            ({'TERM': 'xterm-256color', 'LANG': 'C.UTF-8', 'NO_COLOR': ''}, True, True, True),
            ({'TERM': 'xterm-256color', 'LANG': 'C.UTF-8'}, False, False, True),
            ({'TERM': 'dumb', 'LANG': 'C.UTF-8'}, True, False, False),
            ({'TERM': 'xterm', 'LANG': 'C.UTF-8', 'LC_ALL': 'C'}, True, True, False),
            ({'TERM': 'linux-unknown', 'LANG': 'C'}, True, False, False),
        )
        for env, tty, colour, unicode in cases:
            with self.subTest(env=env, tty=tty), mock.patch.object(MOTD.os, 'isatty', return_value=tty):
                ctx = Context(env=env)
                MOTD.capabilities(ctx)
                self.assertEqual((ctx.colour, ctx.unicode), (colour, unicode))

    def test_header_and_dividers_share_edges_and_never_wrap(self):
        for width in (10, 20, 40, 59, 60, 79, 80, 81, 120, 160, 500):
            with self.subTest(width=width):
                ctx = Context()
                ctx.columns = width
                ctx.cfg['COLOR'] = 'never'
                ctx.cfg['UNICODE'] = 'always'
                MOTD.capabilities(ctx)
                text = MOTD.render(ctx)
                self.assertLessEqual(max(map(len, text.splitlines())), width)
                CAPTURE.geometry(text)

    def test_actual_pty_output_matches_thirty_released_rc2_transcripts(self):
        manifest = json.loads((PROJECT / 'tests/golden/manifest.json').read_text())
        for case in manifest['cases']:
            with self.subTest(width=case['width'], plain=case['plain'], ascii=case['ascii']):
                argv = [sys.executable, '-I', '-S', str(PROJECT / 'workshop-motd.py'), '--show',
                        '--fixture', str(PROJECT / 'tests/fixtures/workshop'), '--width', str(case['width'])]
                if case['ascii']:
                    argv.append('--ascii')
                actual, _ = CAPTURE.capture(argv, case['width'], 50, plain=case['plain'])
                self.assertEqual(actual, (PROJECT / 'tests/golden' / case['file']).read_bytes())


if __name__ == '__main__':
    unittest.main()
