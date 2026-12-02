#!/usr/bin/env python3
"""Reproduce the RC1/RC2 synthetic CPU-parser comparison, not a login benchmark.

Accepts trusted release files instead of relying on the current Git HEAD. The
extracted parser code, synthetic fields and timing loop match the recorded
rc2-cpu-parser-comparison.json experiment. Production requires no Python.
"""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import statistics
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[1]


def block(source, start):
    source = source[source.index('wm_collect_system() {'):]
    return source[source.index(start):source.index('\n    if wm_read "$WM_PROC/uptime"')]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline', required=True, type=Path)
    parser.add_argument('--candidate', type=Path, default=ROOT / 'workshop-motd.sh')
    parser.add_argument('--output', type=Path, default=ROOT / 'evidence/rc2-cpu-parser-recheck.json')
    args = parser.parse_args()
    baseline = args.baseline.read_bytes()
    candidate = args.candidate.read_bytes()
    oldblock = block(baseline.decode(), '    if [[ -r $WM_PROC/cpuinfo ]]')
    newblock = block(candidate.decode(), '    if $SHOW_HARDWARE; then')
    record = {
        'scope': 'Synthetic CPU parser only; excludes other collection, rendering and process startup; does not represent the workshop machine',
        'baseline_sha256': hashlib.sha256(baseline).hexdigest(),
        'candidate_sha256': hashlib.sha256(candidate).hexdigest(),
        'baseline_block_sha256': hashlib.sha256(oldblock.encode()).hexdigest(),
        'candidate_block_sha256': hashlib.sha256(newblock.encode()).hexdigest(),
        'kernel': platform.release(),
        'bash': subprocess.check_output(['bash', '--version'], text=True).splitlines()[0],
        'method': '20 alternating-order pairs after one warm-up pair; Bash EPOCHREALTIME; microseconds; synthetic x86-like cpuinfo with 20 metadata lines per processor; values checked on every iteration',
        'results': {},
    }
    with tempfile.TemporaryDirectory(prefix='motd-cpu-parser-') as directory:
        path = Path(directory)
        script = path / 'bench.sh'
        script.write_text('set +e +u\nexport LC_ALL=C\nSHOW_HARDWARE=true\nWM_PROC=$1\nold() {\nlocal key value rest model="" count=0 counted=0\n' + oldblock + '\n}\nnew() {\nlocal key value rest model="" count=0 counted=0\n' + newblock + '\n}\nclock() { local t=${EPOCHREALTIME/./}; REPLY=$((10#$t)); }\nold; new\nfor ((i=0;i<20;i++)); do\n if ((i%2)); then order="new old"; else order="old new"; fi\n for fn in $order; do\n  clock; start=$REPLY; "$fn"; clock; elapsed=$((REPLY-start))\n  [[ $WM_CORES == "$2" && $WM_CPU_MODEL == "Synthetic CPU fixture" ]] || exit 7\n  printf "%s %s\\n" "$fn" "$elapsed"\n done\ndone\n')
        for count in (9, 32, 256):
            proc = path / str(count)
            proc.mkdir()
            (proc / 'cpuinfo').write_text(''.join(
                f'processor\t: {index}\nmodel name\t: Synthetic CPU fixture\n'
                + ''.join(f'field{field}\t: 1\n' for field in range(20)) + '\n'
                for index in range(count)))
            (proc / 'stat').write_text('cpu 1 2 3 4\n' + ''.join(
                f'cpu{index} 1 2 3 4\n' for index in range(count)) + 'intr 1\n')
            result = subprocess.run(['bash', str(script), str(proc), str(count)],
                                    capture_output=True, text=True, check=True, timeout=10)
            if result.stderr:
                raise RuntimeError(result.stderr)
            rows = {'old': [], 'new': []}
            for line in result.stdout.splitlines():
                label, value = line.split()
                rows[label].append(int(value))
            record['results'][str(count)] = {
                'raw_us': rows,
                'median_us': {label: statistics.median(values) for label, values in rows.items()},
                'paired_median_saved_us': statistics.median(a - b for a, b in zip(rows['old'], rows['new'])),
            }
    if args.baseline.read_bytes() != baseline or args.candidate.read_bytes() != candidate:
        raise RuntimeError('Input source changed during the comparison')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(record, indent=2) + '\n')
    print(json.dumps({'evidence_path': str(args.output), 'results': {
        count: {key: value for key, value in row.items() if key != 'raw_us'}
        for count, row in record['results'].items()}}, indent=2))


if __name__ == '__main__':
    main()
