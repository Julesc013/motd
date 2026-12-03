#!/usr/bin/env python3
"""Build reproducible release assets from committed python/ source and evidence.

Development tooling only. ZIP_STORED and fixed metadata make archive bytes
independent of the packaging host's compression library. No working-tree files
are silently mixed into a committed release.
"""
import argparse
import ast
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
    versions = [ast.literal_eval(node.value) for node in ast.parse(files['workshop-motd.py']).body
                if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name)
                and target.id == 'VERSION' for target in node.targets)]
    if versions != [release['version']]:
        raise ValueError('Runtime VERSION does not match release metadata')
    if release.get('qualification'):
        return qualify_current(files, release)
    if release['prerelease'] is not True:
        raise ValueError('A stable release requires fresh qualification metadata')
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


def qualify_current(files, release):
    """Bind this release's tests/captures/timings; RC1 records remain historical."""
    qualification = json.loads(files[release['qualification']])
    runtime_sha = release['runtime_sha256']
    if (qualification.get('schema') != 1 or qualification.get('version') != release['version']
            or qualification.get('runtime_sha256') != runtime_sha):
        raise ValueError('Stable qualification identity does not match the release')
    if (qualification.get('reference_tag') != release['presentation_reference']
            or qualification.get('reference_runtime_sha256') != json.loads(files['evidence/tests-matrix.json'])['runtime_sha256']):
        raise ValueError('Historical reference identity does not match retained evidence')
    checksums = qualification['files']
    if not isinstance(checksums, dict) or not checksums:
        raise ValueError('Qualification needs a nonempty evidence checksum map')
    for name, checksum in checksums.items():
        if name not in files or digest(files[name]) != checksum:
            raise ValueError('Qualification checksum mismatch: ' + name)

    def checked(name, source=True):
        if name not in checksums:
            raise ValueError('Unbound qualification input: ' + name)
        result = json.loads(files[name])
        if source and result.get('runtime_sha256') != runtime_sha:
            raise ValueError('Qualification input describes another runtime: ' + name)
        return result

    matrix_name = qualification['tests_matrix']
    matrix = checked(matrix_name)
    runs = matrix['runs']
    if (matrix.get('runtime_unchanged') is not True or not runs
            or any(run['exit'] != 0 or not run['tests'] for run in runs)):
        raise ValueError('Current interpreter matrix failed or source changed')
    if not any(run['version'].startswith('Python 3.8.') for run in runs):
        raise ValueError('Actual Python 3.8 compatibility evidence is required')
    for run in runs:
        if str(Path(matrix_name).parent / run['log']) not in checksums:
            raise ValueError('Interpreter matrix log is not checksum-bound')

    observed = set()
    if not qualification['capture_reports']:
        raise ValueError('Current terminal captures are required')
    for name in qualification['capture_reports']:
        report = checked(name)
        if not report['runs']:
            raise ValueError('Empty terminal capture report')
        parent = Path(name).parent
        for run in report['runs']:
            if run['exit_code'] != 0 or run['max_logical_line_cells'] > run['columns']:
                raise ValueError('Terminal capture failed or exceeded its width')
            ansi = str(parent / run['ansi'])
            if ansi not in checksums or digest(files[ansi]) != run['ansi_sha256']:
                raise ValueError('Terminal transcript checksum mismatch')
            for renderer in (run['renderer'], run.get('light_theme')):
                if renderer is None:
                    continue
                png = str(parent / renderer['png'])
                if (png not in checksums or digest(files[png]) != renderer['png_sha256']
                        or renderer['source_sha256'] != run['ansi_sha256']
                        or renderer.get('unsupported_glyphs')):
                    raise ValueError('Terminal image does not match its qualified transcript')
            if run['name'] in ('workshop-80x50', 'workshop-100x50'):
                observed.add(run['name'])
    if observed != {'workshop-80x50', 'workshop-100x50'}:
        raise ValueError('Default 80x50 and 100x50 terminal captures are required')

    benchmark = checked(qualification['benchmark'])
    if not benchmark['cases']:
        raise ValueError('A current end-to-end benchmark is required')
    measured = 0
    for case in benchmark['cases']:
        if case['created'] != case['requested']:
            raise ValueError('Benchmark did not create its declared population')
        for candidate, rows in case['measurements'].items():
            if benchmark['candidates'][candidate]['kind'] != 'python':
                continue
            if not rows or any(row['exit'] != 0 or row.get('partial') is True for row in rows):
                raise ValueError('Current runtime benchmark contains a failed or explicitly partial invocation')
            measured += len(rows)
            # Quiet default output carries no coverage footer. Completeness is
            # checked in the separate diagnostic call, never invented for each
            # uninstrumented timing sample.
            profile = case['profiles'][candidate]['measurement']
            seen = profile.get('io_seen')
            if (profile['exit'] != 0 or profile.get('partial') is not False
                    or seen is None or seen < case['created']):
                raise ValueError('Benchmark diagnostic observation is incomplete')
        if any(row['exit'] != 0 or row.get('partial') is True
               for row in case.get('pty', {}).get('measurements', [])):
            raise ValueError('Current terminal benchmark contains a failed or explicitly partial invocation')
    if not measured:
        raise ValueError('No current Python invocations were measured')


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
    match = re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+(-rc\.[0-9]+)?', version)
    if not match:
        raise ValueError('Version must be X.Y.Z or X.Y.Z-rc.N')
    if release['tag'] != 'workshop-v' + version or release['prerelease'] is not bool(match.group(1)):
        raise ValueError('Version, tag and prerelease status disagree')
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
    if release.get('qualification'):
        # The archive retains RC1 research with its original source hashes.
        # Individual stable assets present only fresh output and current guides.
        selected = {
            'workshop-motd.py': 'workshop-motd.py',
            'README.md': 'INSTALL.md',
            release['qualification_report']: release['qualification_report'],
            release['qualification']: 'stable-qualification.json',
            'examples/stable/workshop-80x50.png': 'workshop-80x50.png',
            'examples/stable/workshop-80x50-light.png': 'workshop-80x50-light.png',
            'examples/stable/workshop-80x50.ansi': 'workshop-80x50.ansi',
            'examples/stable/workshop-100x50.png': 'workshop-100x50.png',
            'examples/stable/workshop-100x50.ansi': 'workshop-100x50.ansi',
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
