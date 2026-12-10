#!/usr/bin/env python3
"""Exercise public Python client / public Java endpoint / actual School SQLite."""
import argparse
import json
import os
from pathlib import Path
import secrets
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import time
import xml.etree.ElementTree as ET
from java_source_support import clean_env, require, run, sha, write_json, private_write

CASE = Path(__file__).resolve().parent
SOURCES = ['probe_java_school_tfp.py', 'SchoolTfpReadEndpointApp.java', 'school_tfp_client.py',
           'SchoolNativeApp.java', 'WorkspaceTeaQLDatabase.java', 'school-java-fixture.json',
           'java-release-lock.json', 'dependencies.txt', 'check_java_school_database.py', 'java_source_support.py',
           'tfp-python-release-lock.json', 'check_tfp_python_release.py']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ['discovery', 'skill-dir', 'maven', 'cache', 'java-home', 'report']:
        parser.add_argument('--' + key, type=Path, required=True)
    o = parser.parse_args()
    for k, v in vars(o).items():setattr(o, k, v.resolve())
    evidence = o.report.with_suffix('.evidence')
    if o.report.exists() or evidence.exists():parser.error('Use a fresh report; preserve earlier failures')
    evidence.mkdir(parents=True, mode=0o700)
    report = {'status': 'FAIL', 'runtime_origin': 'release', 'commands': [],
              'source_sha256': {n: sha(CASE / n) for n in SOURCES}, 'model_source_sha256': sha(CASE / 'model.xml')}
    try:
        require(shutil.disk_usage(evidence).free > 2 * 1024 ** 3, 'Need2GiB before native/venv compilation')
        discovery = json.loads((o.discovery / 'result.json').read_text())
        lock = json.loads((CASE / 'java-release-lock.json').read_text())
        require(discovery['status'] == 'PASS' and discovery['evaluation'] == {'errors': 0, 'warnings': 0, 'suggestions': 0}
                and discovery['generator_origin'] == 'public-service' and len(discovery['stamps']) == 22,
                'Complete freshly evaluated/publicly generated School and progressive Assist required')
        require(discovery['source_lock_sha256'] == sha(CASE / 'java-release-lock.json')
                and discovery['model_source_sha256'] == sha(CASE / 'model.xml'), 'Model/source lock drift')
        env = clean_env(o.java_home)
        env.update(TEAQL_SKILL_DIR=str(o.skill_dir), PYTHONNOUSERSITE='1', PIP_CONFIG_FILE=os.devnull,
                   PIP_INDEX_URL='https://pypi.org/simple', PIP_EXTRA_INDEX_URL='')
        for k in ['PYTHONPATH', 'PYTHONHOME']:env.pop(k, None)
        actual = json.loads(run(report, evidence, 'actual-host', [sys.executable,
            o.skill_dir / 'scripts/model_provenance.py', 'capture'], CASE, env))
        require(all(all(s['discovery'][k] == actual[k] for k in ['actor', 'session_id', 'turn_id'])
                    for s in discovery['stamps']), 'Actual host must match every model operation')
        report.update(fresh_model_operations=22, current_host_matches_all_model_operations=True,
                      discovery_receipt_sha256=sha(o.discovery / 'result.json'))
        archive = o.discovery / 'generated-workspace.tar.gz'
        require(sha(archive) == discovery['generated_archive_sha256'], 'Generated archive drift')
        with tempfile.TemporaryDirectory(prefix='teaql-case002-java-tfp-') as directory:
            own = Path(directory)
            report['registered_disposable_root'] = directory
            with tarfile.open(archive) as bundle:
                for item in bundle.getmembers():
                    require(not item.issym() and not item.islnk()
                        and (own / item.name).resolve().is_relative_to(own), 'Archive path escape')
                bundle.extractall(own)
            workspace = own / 'workspace'
            require({str(p.relative_to(workspace)):sha(p) for p in workspace.rglob('*') if p.is_file()}
                    == discovery['workspace_files_sha256'], 'Exact original workspace required')
            sdk = discovery['generated_sdk_sha256']
            require(len(sdk) == 27, 'Full original School SDK required')
            def command(label, argv, cwd=workspace):
                try:return run(report, evidence, label, argv, cwd, env)
                finally:
                    after = {'lib/' + str(p.relative_to(workspace / 'lib')):sha(p)
                        for p in (workspace / 'lib').rglob('*') if p.is_file()
                        and not p.is_relative_to(workspace / 'lib/target')}
                    report.update(generated_library_unchanged=after == sdk, generated_sdk_files=len(sdk),
                        scratch_logical_bytes_before_cleanup=sum(p.stat().st_size for p in own.rglob('*') if p.is_file()))
                    require(after == sdk, 'Generated library changed at ' + label)
            settings, global_settings = own / 'settings.xml', own / 'global-settings.xml'
            settings.write_text('<settings xmlns="http://maven.apache.org/SETTINGS/1.2.0"><mirrors>'
                '<mirror><id>teaql-public-nexus</id><mirrorOf>teaql,TEAQL</mirrorOf>'
                '<url>https://nexus.teaql.io/repository/maven-releases/</url></mirror>'
                '<mirror><id>central-public</id><mirrorOf>aliyun-public,central</mirrorOf>'
                '<url>https://repo.maven.apache.org/maven2/</url></mirror></mirrors></settings>')
            global_settings.write_text('<settings xmlns="http://maven.apache.org/SETTINGS/1.2.0"/>')
            native_tmp = own / 'native-temp';native_tmp.mkdir()
            common = [o.maven, '-B', '-ntp', '-s', settings, '-gs', global_settings,
                      '-Dmaven.repo.local=' + str(o.cache), '-Djava.io.tmpdir=' + str(native_tmp)]
            require(lock['consumer_java'] in command('java-version', [o.java_home / 'bin/java', '--version']).splitlines()[0], 'Exact JDK')
            require('Apache Maven ' + lock['maven'] in command('maven-version', [o.maven, '--version']), 'Exact Maven')
            command('original-core-install', [*common, '-f', workspace / 'lib/pom.xml', 'install'])
            command('original-application-package', [*common, '-f', workspace / 'pom.xml', 'package'])
            application = workspace / 'src/main/java/com/example/schoolmanagementservice'
            for name in ['SchoolNativeApp.java', 'WorkspaceTeaQLDatabase.java', 'SchoolTfpReadEndpointApp.java']:
                shutil.copyfile(CASE / name, application / name)
            pom = workspace / 'pom.xml';tree=ET.parse(pom);ns='{http://maven.apache.org/POM/4.0.0}'
            require(tree.getroot().find(ns+'properties/'+ns+'teaql.version').text == '6.4.0', 'Public runtime required')
            ET.register_namespace('', ns[1:-1]);ET.register_namespace('xsi','http://www.w3.org/2001/XMLSchema-instance')
            dependency=ET.SubElement(tree.getroot().find(ns+'dependencies'),ns+'dependency')
            for k,v in [('groupId','io.teaql'),('artifactId','teaql-tfp-endpoint'),('version','6.4.0')]:ET.SubElement(dependency,ns+k).text=v
            tree.write(pom,encoding='utf-8',xml_declaration=True)
            command('dependencies-only-preparation', [*common, '-f', pom, 'package'])
            require({n:sha(o.cache / n) for n in lock['artifacts']} == lock['artifacts'], 'Exact nine public runtime JARs')
            tfp_lock=json.loads((CASE/'tfp-python-release-lock.json').read_text())
            for name, package in tfp_lock['java_provider_packages'].items():
                require(sha(o.cache/name)==package['sha256'], 'Exact public SQLite/pool bytes required')
            report['provider_packages']=tfp_lock['java_provider_packages']
            command('offline-core-install', [*common, '-o', '-f', workspace / 'lib/pom.xml', 'install'])
            command('offline-application-package', [*common, '-o', '-f', pom, 'package'])
            command('python-venv', [sys.executable, '-m', 'venv', own / 'venv'])
            python = own / 'venv/bin/python'
            command('python-public-install', [python, '-m', 'pip', 'install', '--disable-pip-version-check',
                '--index-url', 'https://pypi.org/simple', '-r', CASE / 'dependencies.txt'])
            report['python_dependencies'] = command('python-dependencies', [python,'-m','pip','freeze']).splitlines()
            report['python_release_files']=json.loads(command('python-public-wheel-files',
                [python,CASE/'check_tfp_python_release.py',CASE/'tfp-python-release-lock.json',own/'public-runtime.whl']))
            database, ids = evidence / 'school.sqlite', evidence / 'identities.json'
            java = [o.java_home / 'bin/java', '-Duser.timezone=UTC', '-Djava.io.tmpdir=' + str(native_tmp),
                    '-cp', workspace / 'target/school-management-service-0.0.1-SNAPSHOT.jar']
            command('native-seed', [*java, 'com.example.schoolmanagementservice.SchoolNativeApp',
                'seed', database, CASE / 'school-java-fixture.json', ids])
            database.chmod(0o600);before=sha(database)
            for suffix, flags in [('normal', []), ('optimized', ['-O'])]:
                command('sql-before-'+suffix, [sys.executable, *flags, CASE / 'check_java_school_database.py', database, '--phase','initial'])
            identity = json.loads(ids.read_text())
            principals = {}
            for actor, role, platform in [('reader-a','reader',identity['platform_a']),
                ('reader-b','reader',identity['platform_b']),('blocked-role','blocked',identity['platform_a'])]:
                principals[secrets.token_urlsafe(32)] = {'actor':actor,'role':role,'platformId':platform}
            credentials=evidence/'private-credentials.json';write_json(credentials,{'principals':principals})
            ready, server_result = evidence/'ready.json', evidence/'server-result.json'
            stdout,stderr=evidence/'server.stdout',evidence/'server.stderr'
            with stdout.open('xb') as out, stderr.open('xb') as err:
                server=subprocess.Popen([str(v) for v in [*java,'com.example.schoolmanagementservice.SchoolTfpReadEndpointApp',
                    database,credentials,ready,server_result]],cwd=workspace,env=env,stdin=subprocess.PIPE,stdout=out,stderr=err,start_new_session=True)
                try:
                    deadline=time.monotonic()+30
                    while not ready.exists() and server.poll() is None and time.monotonic()<deadline:time.sleep(.05)
                    require(ready.is_file() and server.poll() is None, 'Actual owned HTTP server did not become ready')
                    base=json.loads(ready.read_text())['baseUrl']
                    command('actual-python-client-http', [python,CASE/'school_tfp_client.py',base,credentials,ids,database,evidence/'client.json'])
                finally:
                    if server.poll() is None:
                        try:server.communicate(b'\n',timeout=10)
                        except subprocess.TimeoutExpired:
                            os.killpg(server.pid,signal.SIGKILL);server.communicate()
                    else:server.communicate()
                    report['server_original_exit_code']=server.returncode
                    require(server.returncode == 0, 'Actual Java server did not close cleanly; original diagnostics retained')
            outcome=json.loads(server_result.read_text());client=json.loads((evidence/'client.json').read_text())
            require(outcome['status']=='PASS_PROCESS_LIFECYCLE_ONLY' and outcome['server_stopped']
                and outcome['workers_terminated'] and outcome['cleanup']==['runtime-closed','pool-closed']
                and not outcome['mutation_audits'] and len(outcome['requests'])==7, 'Actual server lifecycle/read-only/actor observations')
            require([x['actor'] for x in outcome['requests']]==['reader-a','reader-a','reader-b','reader-b','reader-a','reader-b','reader-a'], 'Trusted actors must come from private server principal mapping')
            require(client['status']=='PASS_CLIENT_HTTP_READ_ONLY' and len(client['checks'])==24, 'Complete client scenarios required')
            for suffix, flags in [('normal', []), ('optimized', ['-O'])]:
                command('sql-after-'+suffix, [sys.executable, *flags, CASE/'check_java_school_database.py', database, '--phase','initial'])
            require(sha(database)==before==client['database_sha256_before_and_after'], 'Reads and all denials must preserve original DB bytes')
            for log in evidence.glob('*'):
                if log.is_file() and log.name.endswith(('.stdout', '.stderr')):
                    captured=log.read_text()
                    require(not any(token in captured for token in principals), 'A private credential escaped through captured output')
            report['private_credentials_absent_from_captured_output']=True
            require({n:sha(o.cache/n) for n in lock['artifacts']}==lock['artifacts'], 'Public artifacts changed')
            require(report['source_sha256']=={n:sha(CASE/n) for n in SOURCES}, 'Sources changed during probe')
            report.update(status='PASS_CLIENT_ENDPOINT_SQLITE_READ_ONLY', published_java_version='6.4.0',
                published_python_version='0.7.0', published_runtime_artifacts=lock['artifacts'],
                actual_http_scenarios=24, positive_client_queries=7, denied_http_requests=17,
                database_sha256=before, client_checks=client['checks'],server_observations=outcome,
                final_native_builds_offline=True, independent_sql_processes=4,
                scope='Read-only application-owned loopback HTTP/principal/role/field/page/purpose assembly; public Python client and public Java endpoint, real School SQLite. No TFP mutation, production IdP/TLS/browser/other runtime or provider qualification.')
    except Exception as error:report['error']=str(error)
    finally:
        report['scratch_removed']=not Path(report.get('registered_disposable_root','/missing-school-tfp-owned')).exists()
        write_json(o.report,report)
        print(json.dumps({k:report.get(k) for k in ['status','error','scratch_removed']}),flush=True)
    return 0 if report['status']=='PASS_CLIENT_ENDPOINT_SQLITE_READ_ONLY' else 1


if __name__=='__main__':sys.exit(main())
