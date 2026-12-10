#!/usr/bin/env python3
"""Verify the public Java School task, exact packages and independent SQL controls locally."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import platform
import sys
from java_source_support import clean_env, require, run, sha, write_json
from probe_java_school import SOURCES as NATIVE_SOURCES

CASE = Path(__file__).resolve().parent
SOURCES = sorted(set(NATIVE_SOURCES) | {'check_java_school_controls.py', 'verify_java_school.py'})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ['discovery', 'maven', 'cache', 'java-home', 'skill-dir', 'report']:
        parser.add_argument('--' + name, type=Path, required=True)
    o = parser.parse_args()
    o.report = o.report.resolve()
    evidence = o.report.with_suffix('.evidence')
    if o.report.exists() or evidence.exists():
        parser.error('Preserve previous verification; choose a fresh report')
    evidence.mkdir(parents=True, mode=0o700)
    report = {'status': 'FAIL', 'date': datetime.now(timezone.utc).date().isoformat(), 'profile': 'java-school',
        'runtime_origin': 'release', 'commands': [], 'source_sha256': {name: sha(CASE / name) for name in SOURCES},
        'profile_model': 'model.xml', 'model_source_sha256': sha(CASE / 'model.xml'),
        'host': {'system': platform.system(), 'machine': platform.machine()}}
    try:
        native_path = evidence / 'native.json'
        args = [sys.executable, CASE / 'probe_java_school.py']
        for name in ['discovery', 'maven', 'cache', 'java_home', 'skill_dir']:
            args.extend(['--' + name.replace('_', '-'), str(getattr(o, name).resolve())])
        run(report, evidence, 'native-school', [*args, '--report', native_path], CASE, clean_env(o.java_home))
        native = json.loads(native_path.read_text())
        require(native['status'] == 'PASS_NATIVE_AND_SQL' and native['generated_library_unchanged']
                and native['current_host_matches_all_model_operations'] and native['native_business_processes'] == 4
                and native['independent_sql_processes'] == 8 and native['scratch_removed'], 'Full native and ordinary/optimized SQL gates')
        builds = [row for row in native['commands'] if row['step'].startswith('offline-')]
        require(len(builds) == 2 and all('-o' in row['args'] for row in builds), 'Both final builds must remain offline')
        controls_path = evidence / 'controls.json'
        run(report, evidence, 'sql-negative-controls', [sys.executable, CASE / 'check_java_school_controls.py',
            '--native', native_path, '--report', controls_path], CASE, clean_env())
        controls = json.loads(controls_path.read_text())
        require(controls['status'] == 'PASS' and controls['damaged_databases'] == 9
                and controls['rejected_processes'] == 18 and controls['independent_positive_processes'] == 2,
                'All original corruption assertions required in normal and optimized Python')
        require(report['source_sha256'] == {name: sha(CASE / name) for name in SOURCES}, 'Case source changed during verification')
        report.update(status='PASS', scope='Published Java6.4.0/SQLite native School task on the exact Linux JVM profile. '
            'Explicit application Platform filters are tested; no authentication/role policy, TFP, browser, other provider/runtime or durable delivery qualification.',
            published_runtime_version=native['published_runtime_version'], published_runtime_artifacts=native['published_runtime_artifacts'],
            provider_packages=native['provider_packages'],
            model_uuid=native['model_uuid'], submitted_model_sha256=native['submitted_model_sha256'],
            evaluation=native['evaluation'], fresh_model_operations=native['fresh_model_operations'],
            current_host_matches_all_model_operations=True, generated_sdk_files=len(native['generated_sdk_before']),
            generated_library_unchanged=True, native_business_processes=4, independent_positive_sql_processes=10,
            damaged_databases_retained=9, independent_rejections=18, final_native_builds_offline=True,
            native_receipt_sha256=sha(native_path), controls_receipt_sha256=sha(controls_path),
            discovery_receipt_sha256=native['discovery_receipt_sha256'], native_scratch_removed=True,
            native_logical_bytes_removed=native['scratch_logical_bytes_before_cleanup'],
            business_events={'create': 4, 'update': 1, 'ordinary_read': 0}, bootstrap_events=3,
            domain_tables=3, domain_rows=7, infrastructure_tables=1, infrastructure_rows=3,
            original_versions=[1, 1], final_versions=[2, 1], source_model_unchanged=True)
    except Exception as error:
        report['error'] = str(error)
    finally:
        write_json(o.report, report)
        print(json.dumps({key: report.get(key) for key in ['status', 'profile', 'error']}), flush=True)
    return 0 if report['status'] == 'PASS' else 1


if __name__ == '__main__':
    sys.exit(main())
