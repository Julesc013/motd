#!/usr/bin/env python3
"""Reproduce the V4 terminal gallery from real PTY output and explicit fixtures.

The main workshop fixture is unchanged from V3 RC2. Adaptive fixtures remove
observations; they do not inject or edit rendered rows. The many-session case
intentionally scrolls an 80x50 viewport, because sessions are never truncated.
All fixture captures carry the runtime's SIMULATED label. The live capture is
from the machine executing this tool, never assumed to be Interactive's server.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    project = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=project / 'examples/stable')
    parser.add_argument('--skip-live', action='store_true')
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    fixture = project / 'tests/fixtures/workshop'
    runtime = project / 'workshop-motd.py'
    capture = project / 'tools/capture.py'
    report = {'runtime_sha256': digest(runtime), 'cases': []}

    def run(name, source=None, matrix=False, size='80x50', options=()):
        out = args.out / name if name != 'workshop' else args.out
        argv = [sys.executable, '-I', '-S', str(capture), '--out', str(out), '--prefix', name,
                '--size', size] + list(options)
        if source:
            argv += ['--fixture', str(source)]
        if matrix:
            argv.append('--matrix')
        subprocess.run(argv, check=True)
        details = json.loads((out / 'capture-report.json').read_text())
        if details['runtime_sha256'] != report['runtime_sha256']:
            raise RuntimeError('runtime changed during gallery generation')
        report['cases'].append({'case': name, 'capture_report': str((out / 'capture-report.json').relative_to(args.out)),
                                'rows': {item['name']: item['renderer']['total_rows_including_cursor'] for item in details['runs']},
                                'data_origin': details['data_origin']})

    run('workshop', fixture, matrix=True)
    run('accent-magenta', fixture, size='100x50', options=('--accent', 'magenta'))
    run('accent-blue-monochrome', fixture, size='100x50',
        options=('--accent', 'blue', '--no-color-coded'))
    with tempfile.TemporaryDirectory(prefix='motd-preview-fixtures-') as temporary:
        temporary = Path(temporary)
        keep = ('2140', '2510', '2308')
        for count, name in enumerate(('zero-items', 'one-item', 'two-items', 'three-items')):
            changed = temporary / name
            shutil.copytree(str(fixture), str(changed))
            for entry in (changed / 'proc').iterdir():
                if entry.name.isdigit() and entry.name not in keep[:count]:
                    shutil.rmtree(str(entry))
            ps = [line for line in (changed / 'ps').read_text().splitlines() if line.split()[0] in keep[:count]]
            (changed / 'ps').write_text('\n'.join(ps) + ('\n' if ps else ''))
            who = (changed / 'who').read_text().splitlines()[:count]
            (changed / 'who').write_text('\n'.join(who) + ('\n' if who else ''))
            blocks = (changed / 'loginctl').read_text().strip().split('\n\n')[:count]
            (changed / 'loginctl').write_text('\n\n'.join(blocks) + ('\n' if blocks else ''))
            run(name, changed)
        unavailable = temporary / 'unavailable-io'
        shutil.copytree(str(fixture), str(unavailable))
        for entry in (unavailable / 'proc').iterdir():
            counter = entry / 'io'
            if entry.name.isdigit() and counter.is_file():
                counter.unlink()
        run('unavailable-io', unavailable, size='100x50')
        rendered = (args.out / 'unavailable-io/unavailable-io-100x50.full.txt').read_text()
        if not all(title in rendered for title in ('CPU % (lifetime avg)', 'RAM (RSS MiB)')):
            raise RuntimeError('Unavailable I/O must preserve CPU and RAM panels')
        if any(title in rendered for title in ('Top disk I/O', 'CPU/I/O:', 'Disk I/O:')):
            raise RuntimeError('Unavailable I/O must collapse without routine diagnostics')
        many = temporary / 'many-sessions'
        shutil.copytree(str(fixture), str(many))
        (many / 'who').write_text(''.join('user%d pts/%d Dec 2 17:43 (192.0.2.15)\n' % (i, i) for i in range(150)))
        (many / 'loginctl').write_text('')
        run('many-sessions', many)
    if not args.skip_live:
        run('live')
    report['runtime_unchanged'] = digest(runtime) == report['runtime_sha256']
    if not report['runtime_unchanged']:
        raise RuntimeError('runtime changed while capturing gallery')
    (args.out / 'gallery-report.json').write_text(json.dumps(report, indent=2) + '\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
