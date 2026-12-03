#!/usr/bin/env python3
"""Bind existing stable qualification records, then run the package gate.

This development tool never invents observations or changes historical evidence.
Run the interpreter matrix, build_previews.py and stress_benchmark.py first.
"""
import hashlib
import importlib.util
import json
from pathlib import Path


def main():
    root = Path(__file__).resolve().parents[1]
    release = json.loads((root / 'release.json').read_text())
    reference = json.loads((root / 'evidence/tests-matrix.json').read_text())
    paths = []
    for directory in ('evidence/stable', 'examples/stable', 'tests', 'tools'):
        paths.extend(path for path in (root / directory).rglob('*')
                     if path.is_file() and '__pycache__' not in path.parts and path.suffix != '.pyc')
    paths.extend((root / 'workshop-motd.py', root / 'release.json'))
    qualification = {
        'schema': 1, 'version': release['version'],
        'runtime_sha256': hashlib.sha256((root / 'workshop-motd.py').read_bytes()).hexdigest(),
        'reference_tag': release['presentation_reference'],
        'reference_runtime_sha256': reference['runtime_sha256'],
        'tests_matrix': 'evidence/stable/tests-matrix.json',
        'capture_reports': [str(path.relative_to(root)) for path in sorted((root / 'examples/stable').rglob('capture-report.json'))],
        'benchmark': 'evidence/stable/stress.json',
        'files': {str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest()
                  for path in sorted(set(paths))},
    }
    name = release['qualification']
    data = (json.dumps(qualification, indent=2) + '\n').encode()
    files = {str(path.relative_to(root)): path.read_bytes() for path in root.rglob('*')
             if path.is_file() and '__pycache__' not in path.parts and path.suffix != '.pyc'}
    files[name] = data
    spec = importlib.util.spec_from_file_location('motd_package', root / 'tools/package.py')
    package = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(package)
    package.qualify(files, release)
    (root / name).write_bytes(data)
    print('Verified and bound %d files for %s.' % (len(qualification['files']), release['tag']))


if __name__ == '__main__':
    main()
