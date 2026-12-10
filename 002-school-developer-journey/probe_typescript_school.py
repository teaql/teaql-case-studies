#!/usr/bin/env python3
"""Run an unchanged public generated workspace and the application-owned Node task."""
import argparse
import base64
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tarfile
import tempfile
import time
import urllib.request
from java_source_support import require, run, sha, write_json
CASE = Path(__file__).resolve().parent
SOURCES = ['model.xml', 'school_native.ts', 'typescript-release-lock.json',
           'discover_typescript_school.py', 'probe_typescript_school.py',
           'school-java-fixture.json', 'java_source_support.py',
           'check_typescript_school_database.py', 'check_java_school_database.py',
           'check_rust_school_database.py']


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ['discovery', 'skill-dir', 'cache-dir', 'report']:
        p.add_argument('--' + key, type=Path, required=True)
    o = p.parse_args()
    for key, value in vars(o).items(): setattr(o, key, value.resolve())
    evidence = o.report.with_suffix('.evidence')
    if o.report.exists() or evidence.exists(): p.error('Preserve prior native evidence')
    evidence.mkdir(parents=True, mode=0o700)
    lockfile = CASE / 'school-typescript.package-lock.json'
    sources = SOURCES + ([lockfile.name] if lockfile.exists() else [])
    report = {'status': 'FAIL', 'commands': [], 'runtime_origin': 'release',
              'source_sha256': {n: sha(CASE/n) for n in sources},
              'dependency_lock_mode': 'committed-input' if lockfile.exists() else 'initial-resolution-development'}
    try:
        require(shutil.disk_usage(evidence).free > 4*1024**3, 'Need4GiB before Node preparation')
        lock = json.loads((CASE/'typescript-release-lock.json').read_text())
        discovery = json.loads((o.discovery/'result.json').read_text())
        require(discovery['status'] == 'PASS' and discovery['fresh_model_operations'] == 24
                and discovery['evaluation'] == {'errors': 0, 'warnings': 0, 'suggestions': 0},
                'Actual complete-model generation/progressive Assist required')
        require(discovery['source_lock_sha256'] == sha(CASE/'typescript-release-lock.json')
                and discovery['model_source_sha256'] == sha(CASE/'model.xml'), 'Original source/model drift')
        o.cache_dir.mkdir(parents=True, exist_ok=True)
        marker = o.cache_dir/'.case002-typescript-owner.json'
        owner = {'owner': 'case002-school-typescript-native', 'node': lock['node'], 'runtime': lock['runtime_release']}
        # The verified public tarball can be prepared independently in this same owned store.
        if marker.exists(): require(json.loads(marker.read_text()) == owner, 'Incompatible owned store')
        else:
            require(set(x.name for x in o.cache_dir.iterdir()) <= {'teaql-0.7.0.tgz'}, 'Refuse unmarked store')
            write_json(marker, owner)
        for filename in ['user.npmrc', 'global.npmrc']:
            config = o.cache_dir/filename
            if config.exists(): require(config.read_text() == '', 'Refuse unexpected npm config')
            else: config.write_text('')
        env = {**os.environ, 'TEAQL_TELEMETRY_ENABLED': 'false', 'PYTHONDONTWRITEBYTECODE': '1',
               'npm_config_cache': str(o.cache_dir/'npm'), 'npm_config_registry': 'https://registry.npmjs.org/',
               'npm_config_userconfig': str(o.cache_dir/'user.npmrc'),
               'npm_config_globalconfig': str(o.cache_dir/'global.npmrc'),
               'npm_config_audit': 'false', 'npm_config_fund': 'false', 'npm_config_update_notifier': 'false'}
        for name in list(env):
            if name.upper() in {'NODE_PATH', 'NODE_OPTIONS', 'TS_NODE_PROJECT', 'TS_NODE_COMPILER_OPTIONS'}:
                env.pop(name)
        actual = json.loads(run(report, evidence, 'actual-host',
            [sys.executable, o.skill_dir/'scripts/model_provenance.py', 'capture'], CASE, env))
        require(all(all(s['discovery'][k] == actual[k] for k in ['actor', 'session_id', 'turn_id'])
                    for s in discovery['stamps']), 'Current host must match all actual discovery operations')
        report.update(current_host_matches_all_model_operations=True, fresh_model_operations=24,
                      evaluation=discovery['evaluation'], model_uuid=discovery['model_uuid'])
        archive = o.discovery/'generated-workspaces.tar.gz'
        require(sha(archive) == discovery['generated_archive_sha256'], 'Generated fixture archive drift')
        with tempfile.TemporaryDirectory(prefix='teaql-case002-typescript-native-') as directory:
            own = Path(directory); report['registered_disposable_root'] = directory
            with tarfile.open(archive) as bundle:
                for item in bundle.getmembers():
                    require(not item.issym() and not item.islnk() and (own/item.name).resolve().is_relative_to(own), 'Archive path escape')
                bundle.extractall(own)
            workspace = own/'typescript-app-console'; library = own/'typescript-lib-core'
            original = {str(f.relative_to(own)): sha(f) for base in [library, workspace]
                        for f in base.rglob('*') if f.is_file()}
            require(original == discovery['workspace_files_sha256'], 'Exact original workspaces required')
            # Hash every generated library artifact, including the embedded console SDK.
            sdk = {n: h for n, h in original.items() if n != 'typescript-app-console/src/main.ts'
                   and n not in {'typescript-app-console/package.json', 'typescript-app-console/tsconfig.json',
                                 'typescript-app-console/AGENTS.md', 'typescript-app-console/README.md',
                                 'typescript-app-console/STANDARD_TELEMETRY.md'}}
            report['generated_library_files'] = len(sdk)
            report['generated_library_sha256'] = sdk

            def command(label, args, timeout=1200):
                try: return run(report, evidence, label, args, workspace, env, timeout=timeout)
                finally:
                    same = all((own/n).is_file() and sha(own/n) == h for n, h in sdk.items())
                    report['generated_library_unchanged'] = same
                    require(same, 'Generated library changed at ' + label)
            try:
                require(command('node', ['node', '--version']).strip() == 'v'+lock['node'], 'Exact Node')
                require(command('npm', ['npm', '--version']).strip() == lock['npm'], 'Exact npm')
                if lockfile.exists():
                    shutil.copyfile(lockfile, workspace/'package-lock.json')
                    command('dependencies', ['npm', 'ci', '--registry=https://registry.npmjs.org/'])
                else: command('dependencies', ['npm', 'install', '--registry=https://registry.npmjs.org/'])
                shutil.copyfile(workspace/'package-lock.json', evidence/'package-lock.json')
                report['dependency_lock_sha256'] = sha(evidence/'package-lock.json')
                resolved = json.loads((workspace/'package-lock.json').read_text())['packages']['node_modules/teaql-ts']
                require(resolved['name'] == '@teaql/teaql' and resolved['version'] == lock['runtime_release']
                        and resolved['integrity'] == lock['integrity'] and resolved['resolved'] == lock['tarball'],
                        'Exact public registry TeaQL package/SRI required')
                public = o.cache_dir/'teaql-0.7.0.tgz'
                if not public.exists():
                    with urllib.request.urlopen(lock['tarball'], timeout=60) as response: public.write_bytes(response.read())
                raw = public.read_bytes()
                require('sha512-'+base64.b64encode(hashlib.sha512(raw).digest()).decode() == lock['integrity']
                        and hashlib.sha1(raw).hexdigest() == lock['shasum'], 'Public npm tarball integrity')
                installed = workspace/'node_modules/teaql-ts'; expected = {}
                with tarfile.open(public) as package:
                    for item in package.getmembers():
                        if item.isfile():
                            name = item.name.removeprefix('package/')
                            require(name != item.name and '..' not in Path(name).parts, 'Public package path escape')
                            expected[name] = hashlib.sha256(package.extractfile(item).read()).hexdigest()
                observed = {str(f.relative_to(installed)): sha(f) for f in installed.rglob('*') if f.is_file()}
                require(observed == expected, 'Every installed public runtime file must match tarball')
                report.update(published_runtime_version=resolved['version'], published_runtime_files=len(expected),
                              published_runtime_manifest_sha256=hashlib.sha256(json.dumps(expected,sort_keys=True,separators=(',',':')).encode()).hexdigest())
                command('original-workspace-build', ['npm', 'run', 'build'])
                shutil.copyfile(CASE/'school_native.ts', workspace/'src/main.ts')
                command('native-build', ['npm', 'run', 'build'])
                report['native_outcomes'] = []; report['time_windows'] = {}; report['independent_sql_states'] = []
                database = evidence/'school.sqlite'; identities = evidence/'identities.json'
                for label, phase in [('seed', 'seed'), ('read-before', 'read'), ('update', 'update'), ('read-after', 'read')]:
                    before = sha(database) if database.exists() else None; start = time.time_ns()//1000000
                    output = command('native-'+label, [workspace/'node_modules/.bin/ts-node', 'src/main.ts',
                        phase, database, CASE/'school-java-fixture.json', identities])
                    report['time_windows'][label] = {'before_ms': start, 'after_ms': time.time_ns()//1000000}
                    values = [json.loads(line.removeprefix('SCHOOL_TYPESCRIPT_RESULT ')) for line in output.splitlines()
                              if line.startswith('SCHOOL_TYPESCRIPT_RESULT ')]
                    require(len(values) == 1 and values[0]['status'] == 'PASS_NATIVE_ONLY'
                            and values[0]['sqlite_fds_before_close'] > 0 and values[0]['sqlite_fds_after_close'] == 0,
                            'Actual typed business result and close required')
                    if phase == 'read': require(sha(database) == before, 'Read changed SQLite bytes')
                    report['native_outcomes'].append(values[0]); database.chmod(0o600)
                    window_file = evidence/('time-window-'+label+'.json'); write_json(window_file, report['time_windows'])
                    checks = []
                    for suffix, flags in [('normal', []), ('optimized', ['-O'])]:
                        sql = command('sql-'+label+'-'+suffix, [sys.executable, *flags,
                            CASE/'check_typescript_school_database.py', database, '--phase',
                            'initial' if label in ['seed','read-before'] else 'updated', '--time-window', window_file])
                        checks.append(json.loads(next(line.removeprefix('SCHOOL_TYPESCRIPT_SQL ')
                            for line in sql.splitlines() if line.startswith('SCHOOL_TYPESCRIPT_SQL '))))
                    require(checks[0] == checks[1] and checks[0]['status'] == 'PASS', 'Independent SQL normal/optimized mismatch')
                    report['independent_sql_states'].append(checks[0])
                    for native, stored in zip(values[0]['schools'], checks[0]['tables']['school_data']['rows']):
                        require(native['id'] == str(stored['id']) and native['platform_id'] == str(stored['platform'])
                                and native['school_type_id'] == str(stored['school_type']), 'Typed string IDs/SQL integer mismatch')
                        require(type(native['active']) is bool and native['active'] == bool(stored['active']), 'Typed boolean mismatch')
                        require(all(native[k] == stored[k] for k in ['version','name','address','established_date','student_capacity']), 'Typed complete scalar mismatch')
                        for field in ['create_time','update_time']:
                            typed = datetime.strptime(native[field], '%Y-%m-%dT%H:%M:%S.%fZ').replace(tzinfo=timezone.utc)
                            require(typed == datetime(1970,1,1,tzinfo=timezone.utc)+timedelta(milliseconds=stored[field]), 'Typed UTC/SQL milliseconds mismatch')
                write_json(evidence/'time-windows.json', report['time_windows'])
                require([v['business_events'] for v in report['native_outcomes']] == [4, 0, 1, 0], 'Exact business audit operations required')
                states = report['independent_sql_states']; require(states[0] == states[1] and states[2] == states[3], 'Read changed complete SQL state')
                old, new = states[0]['tables'], states[2]['tables']
                require(all(old[k] == new[k] for k in ['platform_data','school_type_data','teaql_id_space']), 'Update changed another table')
                expected_row = dict(old['school_data']['rows'][0]); expected_row.update(address=new['school_data']['rows'][0]['address'], version=2, update_time=new['school_data']['rows'][0]['update_time'])
                require(new['school_data']['rows'] == [expected_row, old['school_data']['rows'][1]], 'Unrelated School field changed')
                require({str(f.relative_to(installed)): sha(f) for f in installed.rglob('*') if f.is_file()} == expected, 'Installed runtime bytes changed')
                require(report['source_sha256'] == {n: sha(CASE/n) for n in sources}, 'Source changed during native run')
                report.update(status='PASS_NATIVE_AND_SQL', native_business_processes=4, independent_sql_processes=8,
                    database_sha256=sha(database), scope='Published Node/SQLite native development only; independent SQL,corruption controls and cold tutorial reader pending.')
            finally:
                report['scratch_logical_bytes_before_cleanup'] = sum(f.stat().st_size for f in own.rglob('*') if f.is_file())
    except Exception as error: report['error'] = str(error)
    finally:
        report['scratch_removed'] = not Path(report.get('registered_disposable_root', '/missing-owned-typescript')).exists()
        write_json(o.report, report)
        print(json.dumps({k: report.get(k) for k in ['status', 'error', 'scratch_removed']}), flush=True)
    return 0 if report['status'] == 'PASS_NATIVE_AND_SQL' else 1


if __name__ == '__main__': sys.exit(main())
