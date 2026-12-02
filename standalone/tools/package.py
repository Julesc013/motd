#!/usr/bin/env python3
"""Build deterministic release assets from committed standalone/ source.

Development/release tooling only; never installed or called during login.
ZIP_STORED plus fixed metadata keeps bytes identical across zlib versions.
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


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ref', default='HEAD', help='committed Git revision')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    repo = Path(__file__).resolve().parents[2]
    revision = subprocess.check_output(['git', '-C', str(repo), 'rev-parse', '--verify',
                                        args.ref + '^{commit}'], text=True).strip()
    raw = subprocess.check_output(['git', '-C', str(repo), 'archive', '--format=tar',
                                   revision, 'standalone'])
    files = {}
    with tarfile.open(fileobj=io.BytesIO(raw), mode='r:') as archive:
        for member in archive:
            if member.isdir():
                continue
            if not member.isfile() or not member.name.startswith('standalone/'):
                raise ValueError('Unexpected archive member: ' + member.name)
            relative = member.name[len('standalone/'):]
            if '..' in Path(relative).parts or Path(relative).is_absolute():
                raise ValueError('Unsafe source path: ' + relative)
            files[relative] = archive.extractfile(member).read()
    release = json.loads(files['release.json'])
    version = release['version']
    if not re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+-rc\.[0-9]+', version):
        raise ValueError('This publisher accepts release candidates only')
    if release['tag'] != 'workshop-v' + version or release['prerelease'] is not True:
        raise ValueError('Inconsistent prerelease metadata')
    if sha256(files['workshop-motd.sh']) != release['runtime_sha256']:
        raise ValueError('Runtime differs from qualified release metadata')
    if 'SHA256SUMS' in files:
        raise ValueError('Do not track generated archive manifest')
    files['SHA256SUMS'] = ''.join('{}  {}\n'.format(sha256(data), name)
                                 for name, data in sorted(files.items())).encode()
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
        'workshop-motd.sh': 'workshop-motd.sh',
        'README.md': 'INSTALL.md',
        'verification-report.md': 'verification-report.md',
        'benchmark-results.md': 'benchmark-results.md',
        'evidence/rc2-comparison.md': 'rc2-comparison.md',
        'examples/workshop-80x50.png': 'workshop-80x50.png',
        'examples/workshop-80x50-light.png': 'workshop-80x50-light.png',
        'examples/workshop-80x50.ansi': 'workshop-80x50.ansi',
        'examples/live/live-80x50.png': 'live-80x50.png',
        'examples/live/live-80x50.ansi': 'live-80x50.ansi',
        'examples/cardinality/0/rows-0-80x50.png': 'unavailable-80x50.png',
        'examples/cardinality/1/rows-1-80x50.png': 'one-row-80x50.png',
        'examples/cardinality/2/rows-2-80x50.png': 'two-rows-80x50.png',
    }
    for source, name in selected.items():
        (args.out / name).write_bytes(files[source])
    sums = ''.join('{}  {}\n'.format(sha256(path.read_bytes()), path.name)
                   for path in sorted(args.out.iterdir()))
    (args.out / 'SHA256SUMS-release.txt').write_text(sums)
    with zipfile.ZipFile(target) as archive:
        if archive.testzip() is not None:
            raise ValueError('Archive CRC verification failed')
        for line in archive.read('workshop-motd/SHA256SUMS').decode().splitlines():
            digest, name = line.split('  ', 1)
            if sha256(archive.read('workshop-motd/' + name)) != digest:
                raise ValueError('Archive manifest mismatch: ' + name)
    print(json.dumps({'revision': revision, 'tag': release['tag'],
                      'files_in_archive': len(files), 'assets': len(list(args.out.iterdir())),
                      'archive_bytes': target.stat().st_size,
                      'archive_sha256': sha256(target.read_bytes()),
                      'runtime_sha256': release['runtime_sha256']}, indent=2))


if __name__ == '__main__':
    main()
