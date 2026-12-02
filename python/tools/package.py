#!/usr/bin/env python3
"""Build reproducible release assets from committed python/ source and evidence.

Development tooling only. ZIP_STORED and fixed metadata make archive bytes
independent of the packaging host's compression library. No working-tree files
are silently mixed into a committed release.
"""
import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import tarfile
import zipfile


def digest(data):
    return hashlib.sha256(data).hexdigest()


def qualify(files, release):
    runtime_sha = digest(files['workshop-motd.py'])
    if runtime_sha != release['runtime_sha256']:
        raise ValueError('Runtime differs from qualified release metadata')
    for name in ('evidence/tests-matrix.json', 'evidence/integration-ssh.json',
                 'evidence/installation-file-count.json', 'examples/gallery-report.json',
                 'evidence/stress-final.json', 'evidence/stress-versions-final.json',
                 'evidence/stress-contention-final.json', 'evidence/benchmark-summary.json'):
        evidence = json.loads(files[name])
        if evidence['runtime_sha256'] != runtime_sha:
            raise ValueError('Evidence describes another runtime: ' + name)
    tests = json.loads(files['evidence/tests-matrix.json'])
    if not tests['runtime_unchanged'] or not all(run['exit'] == 0 and run['tests'] > 0 for run in tests['runs']):
        raise ValueError('Interpreter matrix failed or changed during execution')
    if not any(run['version'].startswith('Python 3.8.') for run in tests['runs']):
        raise ValueError('Real Python 3.8 compatibility evidence is required')
    ssh = json.loads(files['evidence/integration-ssh.json'])
    if any(check['passed'] is False for check in ssh['checks']):
        raise ValueError('SSH qualification contains failures')
    install = json.loads(files['evidence/installation-file-count.json'])
    if not install['passed'] or install['active_installed_file_count'] != 2 or not install['repeat_install_byte_identical']:
        raise ValueError('Two-file installation qualification failed')
    summary = json.loads(files['evidence/benchmark-summary.json'])
    if summary['counts']['python_nonzero_exits'] or summary['counts']['python_collection_cutoffs']:
        raise ValueError('Final stress qualification contains Python failures/cutoffs')
    for name, checksum in summary['sources'].items():
        if digest(files['evidence/' + name]) != checksum:
            raise ValueError('Benchmark summary source checksum mismatch: ' + name)
    gallery = json.loads(files['examples/gallery-report.json'])
    if not gallery['runtime_unchanged']:
        raise ValueError('Runtime changed during gallery creation')
    for case in gallery['cases']:
        report = json.loads(files['examples/' + case['capture_report']])
        if report['runtime_sha256'] != runtime_sha:
            raise ValueError('Gallery capture describes another runtime')
    loaded = json.loads(files['examples/loaded-final/capture-report.json'])
    if loaded['runtime_sha256'] != runtime_sha:
        raise ValueError('Loaded preview describes another runtime')
    if digest(files['examples/workshop-80x50.ansi']) != '4a44e4fd92eefe93bf3c164e65fbc1bd6d251bda3cb0b222d04c71b00bd1eca9':
        raise ValueError('Default terminal output differs from reviewed V3 RC2')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ref', default='HEAD', help='committed Git revision')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    repo = Path(__file__).resolve().parents[2]
    revision = subprocess.check_output(['git', '-C', str(repo), 'rev-parse', '--verify', args.ref + '^{commit}'], universal_newlines=True).strip()
    raw = subprocess.check_output(['git', '-C', str(repo), 'archive', '--format=tar', revision, 'python'])
    files = {}
    with tarfile.open(fileobj=io.BytesIO(raw), mode='r:') as archive:
        for member in archive:
            if member.isdir():
                continue
            if not member.isfile() or not member.name.startswith('python/'):
                raise ValueError('Unexpected source archive entry: ' + member.name)
            name = member.name[len('python/'):]
            if Path(name).is_absolute() or '..' in Path(name).parts:
                raise ValueError('Unsafe source archive path: ' + name)
            files[name] = archive.extractfile(member).read()
    release = json.loads(files['release.json'])
    version = release['version']
    if not re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+-rc\.[0-9]+', version):
        raise ValueError('This publisher accepts release candidates only')
    if release['tag'] != 'workshop-v' + version or release['prerelease'] is not True:
        raise ValueError('Inconsistent prerelease metadata')
    qualify(files, release)
    if 'SHA256SUMS' in files:
        raise ValueError('Do not track the generated archive checksum manifest')
    files['SHA256SUMS'] = ''.join('%s  %s\n' % (digest(data), name) for name, data in sorted(files.items())).encode()
    args.out.mkdir(parents=True, exist_ok=True)
    if any(args.out.iterdir()):
        raise ValueError('Output directory must be empty; existing assets are not overwritten')
    target = args.out / ('workshop-motd-' + version + '.zip')
    with zipfile.ZipFile(target, 'w', compression=zipfile.ZIP_STORED) as archive:
        for name, data in sorted(files.items()):
            info = zipfile.ZipInfo('workshop-motd/' + name, (1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, data)
    selected = {
        'workshop-motd.py': 'workshop-motd.py',
        'README.md': 'INSTALL.md',
        'VERIFICATION.md': 'VERIFICATION.md',
        'BENCHMARKS.md': 'BENCHMARKS.md',
        'POSTMORTEM.md': 'POSTMORTEM.md',
        'V5-PREMORTEM.md': 'V5-PREMORTEM.md',
        'examples/workshop-80x50.png': 'workshop-80x50.png',
        'examples/workshop-80x50-light.png': 'workshop-80x50-light.png',
        'examples/workshop-80x50.ansi': 'workshop-80x50.ansi',
        'examples/loaded-final/loaded-80x50.png': 'loaded-80x50.png',
        'examples/loaded-final/loaded-80x50.ansi': 'loaded-80x50.ansi',
        'examples/one-item/one-item-80x50.png': 'one-item-80x50.png',
        'examples/two-items/two-items-80x50.png': 'two-items-80x50.png',
    }
    for source, name in selected.items():
        (args.out / name).write_bytes(files[source])
    checksum_text = ''.join('%s  %s\n' % (digest(path.read_bytes()), path.name) for path in sorted(args.out.iterdir()))
    (args.out / 'SHA256SUMS-release.txt').write_text(checksum_text)
    with zipfile.ZipFile(target) as archive:
        if archive.testzip() is not None:
            raise ValueError('Archive CRC verification failed')
        for line in archive.read('workshop-motd/SHA256SUMS').decode().splitlines():
            checksum, name = line.split('  ', 1)
            if digest(archive.read('workshop-motd/' + name)) != checksum:
                raise ValueError('Archive checksum mismatch: ' + name)
    print(json.dumps({'revision': revision, 'tag': release['tag'], 'runtime_sha256': release['runtime_sha256'],
                      'archive_sha256': digest(target.read_bytes()), 'archive_bytes': target.stat().st_size,
                      'files_in_archive': len(files), 'assets': len(list(args.out.iterdir()))}, indent=2))


if __name__ == '__main__':
    main()
