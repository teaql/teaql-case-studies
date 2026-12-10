#!/usr/bin/env python3
"""Install the exact public Maven distribution in an owned stable tool directory."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tarfile
import tempfile
import urllib.request
from java_source_support import logical_bytes, require, sha, write_json

CASE = Path(__file__).resolve().parent


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--cache', type=Path, required=True)
    p.add_argument('--report', type=Path, required=True)
    o = p.parse_args()
    o.cache = o.cache.resolve()
    o.report = o.report.resolve()
    if o.report.exists():
        p.error('Preserve earlier tool receipts; choose a fresh report')
    o.cache.mkdir(parents=True, exist_ok=True)
    o.report.parent.mkdir(parents=True, exist_ok=True)
    lock = json.loads((CASE / 'java-maven-tool.json').read_text())
    target = o.cache / lock['directory']
    marker = o.cache / 'case004-maven-distribution.json'
    report = {'status': 'FAIL', 'authority': lock, 'tool_path': str(target / 'bin/mvn')}
    try:
        require(shutil.disk_usage(o.cache).free > 64 * 1024 ** 2, 'Need64MiB before Maven bootstrap')
        if not target.exists():
            with tempfile.TemporaryDirectory(prefix='teaql-case004-maven-download-', dir=o.cache) as path:
                owned = Path(path)
                report['registered_disposable_root'] = path
                archive = owned / 'maven.tar.gz'
                with urllib.request.urlopen(lock['archive'], timeout=60) as source, archive.open('wb') as out:
                    shutil.copyfileobj(source, out)
                require(hashlib.sha512(archive.read_bytes()).hexdigest() == lock['sha512'], 'Maven archive differs from pinned Apache checksum')
                with tarfile.open(archive) as bundle:
                    for member in bundle.getmembers():
                        require(not member.issym() and not member.islnk()
                                and (o.cache / member.name).resolve().is_relative_to(target), 'Maven archive path escape')
                    bundle.extractall(o.cache)
                report['scratch_logical_bytes_before_cleanup'] = logical_bytes(owned)
            write_json(marker, {'archive_sha512': lock['sha512'], 'files_sha256': {
                str(file.relative_to(target)): sha(file) for file in target.rglob('*') if file.is_file()}})
        receipt = json.loads(marker.read_text())
        require(receipt['archive_sha512'] == lock['sha512'], 'Maven distribution authority drift')
        actual = {str(file.relative_to(target)): sha(file) for file in target.rglob('*') if file.is_file()}
        require(actual == receipt['files_sha256'], 'Stable Maven distribution file drift')
        report.update(status='PASS', installed_files=len(actual), distribution_manifest_sha256=sha(marker))
    except Exception as error:
        report['error'] = str(error)
    finally:
        report['scratch_removed'] = not Path(report.get('registered_disposable_root', '/missing-owned-maven')).exists()
        write_json(o.report, report)
        print(json.dumps({k: report.get(k) for k in ['status', 'tool_path', 'scratch_removed', 'error']}))
    return 0 if report['status'] == 'PASS' else 1


if __name__ == '__main__':
    sys.exit(main())
