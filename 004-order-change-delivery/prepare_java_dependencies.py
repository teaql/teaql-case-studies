#!/usr/bin/env python3
"""Resolve exact generated-workspace build dependencies before the offline native gate."""
import argparse
import json
from pathlib import Path
import sys
from java_source_support import clean_env, require, run, sha, write_json

CASE = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--preparation', type=Path, required=True)
    parser.add_argument('--discovery', type=Path, required=True)
    parser.add_argument('--report', type=Path, required=True)
    o = parser.parse_args()
    o.report = o.report.resolve()
    evidence = o.report.with_suffix('.evidence')
    if o.report.exists() or evidence.exists():
        parser.error('Preserve earlier attempts; choose a fresh report')
    evidence.mkdir(parents=True, mode=0o700)
    report = {'status': 'FAIL', 'scope': 'Dependency preparation only; no native business qualification', 'commands': []}
    try:
        prep = json.loads(o.preparation.read_text())
        require(prep['status'] == 'PASS' and prep['lock_sha256'] == sha(CASE / 'java-source-lock.json'), 'Exact passing source preparation required')
        tools = {r['step']: r['args'][0] for r in prep['commands'] if r['step'].endswith('-version')}
        java_home = Path(tools['consumer-java-version']).parent.parent
        inner = evidence / 'dependency-build.json'
        run(report, evidence, 'online-build-preparation', [sys.executable, CASE / 'probe_java_delivery.py',
            '--prepare-dependencies-only', '--discovery', o.discovery.resolve(), '--report', inner,
            '--maven', tools['maven-version'], '--cache', json.loads(Path(prep['runtime_build']).read_text())['source_maven_cache'],
            '--java-home', java_home, '--runtime-profile', 'source', '--source-build', prep['runtime_build'],
            '--runtime-config', prep['runtime_config'], '--kit', prep['kit']], CASE, clean_env(java_home))
        result = json.loads(inner.read_text())
        require(result['status'] == 'PASS_DEPENDENCY_PREPARATION' and result['native_parent_commands'] == 0
                and result['generated_library_unchanged'] and result['scratch_removed'], 'Setup must preserve SDK and remove its scratch')
        require(all('-o' not in row['args'] for row in result['commands']), 'This is the explicit online setup stage')
        report.update(status='PASS_DEPENDENCY_PREPARATION', published_package_pass=False, native_parent_commands=0,
            discovery_receipt_sha256=sha(o.discovery / 'result.json'), preparation_receipt_sha256=sha(o.preparation),
            build_receipt_sha256=sha(inner), generated_library_unchanged=True, scratch_removed=True,
            scratch_logical_bytes_removed=result['scratch_logical_bytes_removed'])
    except Exception as error:
        report['error'] = str(error)
    finally:
        write_json(o.report, report)
        print(json.dumps({k: report.get(k) for k in ['status', 'scope', 'error']}), flush=True)
    return 0 if report['status'] == 'PASS_DEPENDENCY_PREPARATION' else 1


if __name__ == '__main__':
    sys.exit(main())
