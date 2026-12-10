#!/usr/bin/env python3
"""Replay the full source-preview task and independent SQL controls locally."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from java_source_support import clean_env, require, run, sha, write_json

CASE = Path(__file__).resolve().parent
SOURCES = ['CommittedOrderApp.java', 'WorkspaceTeaQLDatabase.java', 'CommittedDeliveryApp.java',
           'order-fixture.json', 'java-source-lock.json', 'java-committed-target-fixture.json',
           'bootstrap_java_maven.py', 'java-maven-tool.json',
           'java_source_support.py', 'prepare_java_source.py', 'discover_java_source.py',
           'probe_java_delivery.py', 'verify_java_delivery_database.py', 'verify_java_capture_database.py',
           'probe_java_delivery_controls.py', 'prepare_java_dependencies.py', 'verify_java_source.py']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--preparation', type=Path, required=True)
    parser.add_argument('--discovery', type=Path, required=True)
    parser.add_argument('--dependencies', type=Path, required=True)
    parser.add_argument('--report', type=Path, required=True)
    o = parser.parse_args()
    o.report = o.report.resolve()
    e = o.report.with_suffix('.evidence')
    if o.report.exists() or e.exists():
        parser.error('Preserve earlier runs; use a fresh report path')
    e.mkdir(parents=True, mode=0o700)
    report = {'status': 'FAIL', 'profile': 'java-source-preview', 'date': datetime.now(timezone.utc).date().isoformat(),
              'runtime_origin': 'workspace', 'published_package_pass': False, 'commands': [],
              'source_sha256': {name: sha(CASE / name) for name in SOURCES},
              'model_source_sha256': sha(CASE / 'model.xml'), 'profile_model': 'model.xml'}
    try:
        preparation = json.loads(o.preparation.read_text())
        require(preparation['status'] == 'PASS' and preparation['profile'] == 'SOURCE-CANDIDATE-NOT-PUBLISHED',
                'Passing explicit source preparation required')
        require(preparation['lock_sha256'] == sha(CASE / 'java-source-lock.json'), 'Preparation lock drift')
        dependencies = json.loads(o.dependencies.read_text())
        require(dependencies['status'] == 'PASS_DEPENDENCY_PREPARATION'
                and dependencies['discovery_receipt_sha256'] == sha(o.discovery / 'result.json')
                and dependencies['preparation_receipt_sha256'] == sha(o.preparation), 'Exact matching dependency setup required')
        runtime_path = Path(preparation['runtime_build'])
        generator_path = Path(preparation['generator_build'])
        runtime = json.loads(runtime_path.read_text())
        generator = json.loads(generator_path.read_text())
        require(runtime['totals'] == {'tests': 2000, 'failures': 0, 'errors': 0, 'skipped': 0}
                and generator['totals'] == {'tests': 15, 'failures': 0, 'errors': 0, 'skipped': 0},
                'Exact locked framework/generator regression gates required')
        tools = {row['step']: row['args'][0] for row in preparation['commands'] if row['step'].endswith('-version')}
        java_home = Path(tools['consumer-java-version']).parent.parent
        env = clean_env(java_home)
        native_report = e / 'native.json'
        run(report, e, 'native-delivery', [sys.executable, CASE / 'probe_java_delivery.py',
            '--discovery', o.discovery.resolve(), '--report', native_report,
            '--maven', tools['maven-version'], '--cache', runtime['source_maven_cache'],
            '--java-home', java_home, '--runtime-profile', 'source', '--source-build', runtime_path,
            '--runtime-config', preparation['runtime_config'], '--kit', preparation['kit']], CASE, env)
        native = json.loads(native_report.read_text())
        require(all('-o' in row['args'] for row in native['commands'] if row['step'] in ['core-build', 'application-build']),
                'Both full native verification builds must remain offline')
        require(native['status'] == 'PASS' and native['current_host_matches_all_model_operations']
                and native['generated_library_unchanged'], 'Actual native source/caller/SDK gates required')
        discovery = json.loads((o.discovery / 'result.json').read_text())
        require(discovery['evaluation'] == {'Errors': 0, 'Warnings': 0, 'Suggestions': 0}
                and len(discovery['stamps']) == 32, 'Complete fresh model operation record required')
        controls_report = e / 'controls.json'
        run(report, e, 'independent-sql-controls', [sys.executable, CASE / 'probe_java_delivery_controls.py',
            '--delivery', native_report, '--report', controls_report], CASE, env)
        controls = json.loads(controls_report.read_text())
        require(controls['status'] == 'PASS' and controls['control_scenarios'] == 19
                and controls['damaged_databases'] == 25 and controls['rejected_processes'] == 38,
                'Full ordinary/optimized independent SQL controls required')
        require(report['source_sha256'] == {name: sha(CASE / name) for name in SOURCES},
                'Case-owned source changed during verification')
        report.update(status='PASS', scope='Verified committed Java/SQLite source preview only; published6.4.0 failure retained',
            runtime_source_commit=runtime['source_commit'], generator_source_commit=generator['source_commit'],
            model_uuid=native['model_uuid'], submitted_model_sha256=native['submitted_model_sha256'],
            accepted_semantic_profile=native['accepted_semantic_profile'], accepted_model_hash=native['accepted_model_hash'],
            preparation_receipt_sha256=sha(o.preparation), runtime_build_sha256=sha(runtime_path),
            dependency_preparation_receipt_sha256=sha(o.dependencies), native_builds_offline=True,
            generator_build_sha256=sha(generator_path), framework_tests=runtime['totals'], generator_tests=generator['totals'],
            discovery_receipt_sha256=sha(o.discovery / 'result.json'), evaluation=discovery['evaluation'],
            fresh_model_operations=len(discovery['stamps']), current_host_matches_all_model_operations=True,
            actual_host_capture_sha256=native['actual_host_capture_sha256'],
            native_receipt_sha256=sha(native_report), controls_receipt_sha256=sha(controls_report),
            native_parent_commands=native['native_parent_commands'], native_receiver_processes=len(native['native_receiver_children']),
            generated_sdk_files=len(native['generated_library_before']), generated_library_unchanged=True,
            independent_positive_processes=controls['positive_processes'], corruption_scenarios=19,
            damaged_databases_retained=25, independent_rejections=38, source_sets=4, source_facts=10,
            domain_tables=4, domain_rows_per_database=13, snapshot_boundaries=[0, 3], tail_sequence=4,
            target_checkpoints=[4, 4], target_inbox_rows=[4, 1], actual_process_halt_codes=[73, 73],
            actual_rollback_exit=17, actual_before_delivery_failure_exit=18,
            actual_receiver_auth_rejection_exit=21, actual_readonly_target_rejection_exit=19,
            native_scratch_removed=native['scratch_removed'], native_logical_bytes_removed=native['scratch_logical_bytes_removed'],
            remaining_limits=['No published-package compatibility pass, other runtime/provider, HTTP/TFP or cloud transport qualification.',
                'Local private spool IPC uses a trusted deployment configuration and deployment-owned key.',
                'Case qualification additionally requires tutorial, source, this receipt and catalog inclusion in origin/main.'])
    except Exception as error:
        report['error'] = str(error)
    finally:
        write_json(o.report, report)
        print(json.dumps({'status': report['status'], 'profile': report['profile'],
                          'published_package_pass': False, 'error': report.get('error')}), flush=True)
    return 0 if report['status'] == 'PASS' else 1


if __name__ == '__main__':
    sys.exit(main())
