#!/usr/bin/env python3
"""Run the same actual-runtime suite under specified installed interpreters."""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import re
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--python', action='append', required=True, dest='interpreters')
    parser.add_argument('--out', type=Path, default=ROOT / 'evidence')
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    report = {'runtime_sha256': hashlib.sha256((ROOT / 'workshop-motd.py').read_bytes()).hexdigest(),
              'started_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
              'platform': platform.platform(), 'runs': []}
    for interpreter in args.interpreters:
        version = subprocess.check_output([interpreter, '-VV'], universal_newlines=True).strip()
        command = [interpreter, '-I', '-S', '-B', '-m', 'unittest', 'discover', '-s', str(ROOT / 'tests'), '-v']
        result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                universal_newlines=True, timeout=90)
        version_number = version.split()[1]
        name = 'tests-python-' + version_number + '.txt'
        (args.out / name).write_text(version + '\n' + result.stdout)
        matches = re.findall(r'Ran (\d+) tests', result.stdout)
        report['runs'].append({'interpreter': interpreter, 'version': version, 'exit': result.returncode,
                               'tests': int(matches[-1]) if matches else None, 'log': name})
        print(version_number, result.returncode, matches[-1] if matches else 'unknown', flush=True)
    report['runtime_unchanged'] = report['runtime_sha256'] == hashlib.sha256((ROOT / 'workshop-motd.py').read_bytes()).hexdigest()
    (args.out / 'tests-matrix.json').write_text(json.dumps(report, indent=2) + '\n')
    return 0 if report['runtime_unchanged'] and all(row['exit'] == 0 for row in report['runs']) else 1


if __name__ == '__main__':
    raise SystemExit(main())
