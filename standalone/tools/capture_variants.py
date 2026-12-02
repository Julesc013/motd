#!/usr/bin/env python3
"""Capture 80x50 terminal output with one, two, three or zero observations.

These are labelled synthetic inputs to the production collectors. Temporary
fixtures are removed; raw ANSI, PNGs and capture metadata are retained.
"""
from pathlib import Path
import json
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'tests/fixtures/workshop'


def main():
    reports = {}
    for count in (0, 1, 2, 3):
        with tempfile.TemporaryDirectory(prefix='motd-rows-') as temp:
            fixture = Path(temp) / 'fixture'
            shutil.copytree(BASE, fixture)
            ps = (fixture / 'ps').read_text().splitlines()[:count]
            (fixture / 'ps').write_text(''.join(line + '\n' for line in ps))
            who = (fixture / 'who').read_text().splitlines()[:count]
            (fixture / 'who').write_text(''.join(line + '\n' for line in who))
            (fixture / 'loginctl').write_text('')
            # Make a missing snapshot explicit in the empty case. This tests
            # the same fallback as a timeout without injecting a fake delay.
            if count == 0:
                (fixture / 'ps').unlink()
            out = ROOT / 'examples/cardinality' / str(count)
            subprocess.run(['python3', str(ROOT / 'tools/capture.py'),
                            '--fixture', str(fixture), '--size', '80x50',
                            '--out', str(out), '--prefix', 'rows-' + str(count)], check=True)
            report = json.loads((out / 'capture-report.json').read_text())
            reports[str(count)] = {'process_records': count, 'session_records': count,
                                   'process_snapshot': 'available' if count else 'unavailable',
                                   'default_process_maximum': 3,
                                   'runtime_sha256': report['runtime_sha256'],
                                   'fixture_sha256': report['fixture_sha256'],
                                   'capture': report['runs'][0]}
    target = ROOT / 'examples/cardinality/report.json'
    target.write_text(json.dumps({'data_origin': 'SIMULATED fixture cardinalities, not workshop measurements',
                                  'variants': reports}, indent=2) + '\n')


if __name__ == '__main__':
    main()
