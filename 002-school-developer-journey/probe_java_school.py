#!/usr/bin/env python3
"""Build unchanged public School output, then run the real published-package native task."""
import argparse
import json
from pathlib import Path
import shutil
import sys
import tarfile
import tempfile
import xml.etree.ElementTree as ET
from java_source_support import clean_env, require, run, sha, write_json

CASE = Path(__file__).resolve().parent
SOURCES = ['model.xml', 'SchoolNativeApp.java', 'WorkspaceTeaQLDatabase.java', 'school-java-fixture.json',
           'java-release-lock.json', 'java-maven-tool.json', 'bootstrap_java_maven.py', 'java_source_support.py',
           'discover_java_school.py', 'probe_java_school.py']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ['discovery', 'maven', 'cache', 'java-home', 'skill-dir', 'report']:
        parser.add_argument('--' + name, type=Path, required=True)
    o = parser.parse_args()
    for key in ['discovery', 'maven', 'cache', 'java_home', 'skill_dir', 'report']:
        setattr(o, key, getattr(o, key).resolve())
    evidence = o.report.with_suffix('.evidence')
    if o.report.exists() or evidence.exists():
        parser.error('Preserve prior native evidence; choose a fresh report')
    evidence.mkdir(parents=True, mode=0o700)
    report = {'status': 'FAIL', 'profile': 'java-school-public', 'runtime_origin': 'release', 'commands': [],
              'source_sha256': {n: sha(CASE / n) for n in SOURCES}, 'model_source_sha256': sha(CASE / 'model.xml')}
    try:
        require(shutil.disk_usage(evidence).free > 2 * 1024 ** 3, 'Need2GiB before native compilation')
        lock = json.loads((CASE / 'java-release-lock.json').read_text())
        discovery = json.loads((o.discovery / 'result.json').read_text())
        require(discovery['status'] == 'PASS' and discovery['evaluation'] == {'errors': 0, 'warnings': 0, 'suggestions': 0}
                and discovery['generator_origin'] == 'public-service' and len(discovery['stamps']) == 22,
                'Complete public generation and fresh progressive Assist required')
        require(discovery['source_lock_sha256'] == sha(CASE / 'java-release-lock.json')
                and discovery['model_source_sha256'] == sha(CASE / 'model.xml'), 'Source/model lock drift')
        archive = o.discovery / 'generated-workspace.tar.gz'
        require(sha(archive) == discovery['generated_archive_sha256'], 'Generated archive drift')
        sdk = discovery['generated_sdk_sha256']
        require(len(sdk) == 27, 'Complete three-entity public School SDK required')
        env = clean_env(o.java_home)
        env['TEAQL_SKILL_DIR'] = str(o.skill_dir)
        actual = json.loads(run(report, evidence, 'actual-host', [sys.executable,
            o.skill_dir / 'scripts/model_provenance.py', 'capture'], CASE, env))
        require(all(all(stamp['discovery'][key] == actual[key] for key in ['actor', 'session_id', 'turn_id'])
                    for stamp in discovery['stamps']), 'Actual caller/session/turn must match all model operations')
        report.update(current_host_matches_all_model_operations=True, fresh_model_operations=22,
            discovery_receipt_sha256=sha(o.discovery / 'result.json'), model_uuid=discovery['model_uuid'],
            submitted_model_sha256=discovery['submitted_model_sha256'], evaluation=discovery['evaluation'],
            generated_sdk_before=sdk, published_runtime_version=lock['runtime_release'])
        with tempfile.TemporaryDirectory(prefix='teaql-case002-java-native-') as name:
            own = Path(name)
            report['registered_disposable_root'] = name
            with tarfile.open(archive) as bundle:
                for item in bundle.getmembers():
                    require(not item.issym() and not item.islnk()
                            and (own / item.name).resolve().is_relative_to(own), 'Generated archive path escape')
                bundle.extractall(own)
            workspace = own / 'workspace'
            require({str(p.relative_to(workspace)): sha(p) for p in workspace.rglob('*') if p.is_file()}
                    == discovery['workspace_files_sha256'], 'Original generated workspace bytes required')
            native_tmp = own / 'native-temp'
            native_tmp.mkdir()
            settings, global_settings = own / 'settings.xml', own / 'global-settings.xml'
            settings.write_text('<settings xmlns="http://maven.apache.org/SETTINGS/1.2.0"><mirrors>'
                '<mirror><id>teaql-public-nexus</id><mirrorOf>teaql,TEAQL</mirrorOf>'
                '<url>https://nexus.teaql.io/repository/maven-releases/</url></mirror>'
                '<mirror><id>central-public</id><mirrorOf>aliyun-public,central</mirrorOf>'
                '<url>https://repo.maven.apache.org/maven2/</url></mirror></mirrors></settings>')
            global_settings.write_text('<settings xmlns="http://maven.apache.org/SETTINGS/1.2.0"/>')
            def command(label, args):
                try:
                    return run(report, evidence, label, args, workspace, env)
                finally:
                    after = {'lib/' + str(p.relative_to(workspace / 'lib')): sha(p)
                        for p in (workspace / 'lib').rglob('*') if p.is_file()
                        and not p.is_relative_to(workspace / 'lib/target')}
                    report.update(generated_sdk_after=after, generated_library_unchanged=after == sdk,
                        scratch_logical_bytes_before_cleanup=sum(p.stat().st_size for p in own.rglob('*') if p.is_file()))
                    require(after == sdk, 'Generated library source changed during ' + label)
            version = command('java-version', [o.java_home / 'bin/java', '--version'])
            require(lock['consumer_java'] in version.splitlines()[0], 'Exact validated consumer JDK required')
            require('Apache Maven ' + lock['maven'] in command('maven-version', [o.maven, '--version']), 'Exact Maven version')
            common = [o.maven, '-B', '-ntp', '-s', settings, '-gs', global_settings,
                      '-Dmaven.repo.local=' + str(o.cache), '-Djava.io.tmpdir=' + str(native_tmp)]
            command('original-core-install', [*common, '-f', workspace / 'lib/pom.xml', 'install'])
            command('original-application-package', [*common, '-f', workspace / 'pom.xml', 'package'])
            application = workspace / 'src/main/java/com/example/schoolmanagementservice'
            for n in ['SchoolNativeApp.java', 'WorkspaceTeaQLDatabase.java']:
                shutil.copyfile(CASE / n, application / n)
            # Only the editable application adds a published endpoint dependency.
            # The generated SDK dependency declaration remains unchanged.
            pom = workspace / 'pom.xml'
            tree = ET.parse(pom)
            ns = '{http://maven.apache.org/POM/4.0.0}'
            ET.register_namespace('', 'http://maven.apache.org/POM/4.0.0')
            ET.register_namespace('xsi', 'http://www.w3.org/2001/XMLSchema-instance')
            dependency = ET.SubElement(tree.getroot().find(ns + 'dependencies'), ns + 'dependency')
            for key, value in [('groupId', 'io.teaql'), ('artifactId', 'teaql-tfp-endpoint'), ('version', lock['runtime_release'])]:
                ET.SubElement(dependency, ns + key).text = value
            tree.write(pom, encoding='utf-8', xml_declaration=True)
            command('application-dependency-preparation', [*common, '-f', pom, 'package'])
            before = {n: sha(o.cache / n) for n in lock['artifacts']}
            require(before == lock['artifacts'], 'All nine selected runtime JARs must match public release bytes')
            command('offline-core-install', [*common, '-o', '-f', workspace / 'lib/pom.xml', 'install'])
            command('offline-application-package', [*common, '-o', '-f', pom, 'package'])
            database, ids = evidence / 'school.sqlite', evidence / 'identities.json'
            base = [o.java_home / 'bin/java', '-Duser.timezone=UTC', '-Djava.io.tmpdir=' + str(native_tmp),
                    '-cp', workspace / 'target/school-management-service-0.0.1-SNAPSHOT.jar',
                    'com.example.schoolmanagementservice.SchoolNativeApp']
            report['native_outcomes'] = []
            for label, phase in [('seed', 'seed'), ('read-before', 'read'), ('update', 'update'), ('read-after', 'read')]:
                output = command('native-' + label, [*base, phase, database, CASE / 'school-java-fixture.json', ids])
                values = [json.loads(line.removeprefix('SCHOOL_JAVA_RESULT ')) for line in output.splitlines()
                          if line.startswith('SCHOOL_JAVA_RESULT ')]
                require(len(values) == 1 and values[0]['status'] == 'PASS', 'One actual native outcome required')
                require(values[0]['cleanup'] == ['runtime-closed', 'pool-closed'], 'Actual owner cleanup required')
                report['native_outcomes'].append(values[0])
                database.chmod(0o600)
            require({n: sha(o.cache / n) for n in before} == before, 'Public runtime JAR bytes changed')
            require(report['source_sha256'] == {n: sha(CASE / n) for n in SOURCES}, 'Case source changed during native run')
            report.update(status='PASS_NATIVE_SQL_PENDING', published_runtime_artifacts=before,
                native_business_processes=4, database_sha256=sha(database),
                scope='Published Java6.4.0/SQLite School native development run only. Independent SQL/control/tutorial/reader and TFP/tenant/auth qualification pending.')
    except Exception as error:
        report['error'] = str(error)
    finally:
        report['scratch_removed'] = not Path(report.get('registered_disposable_root', '/missing-owned-school-native')).exists()
        write_json(o.report, report)
        print(json.dumps({key: report.get(key) for key in ['status', 'error', 'scratch_removed']}), flush=True)
    return 0 if report['status'] == 'PASS_NATIVE_SQL_PENDING' else 1


if __name__ == '__main__':
    sys.exit(main())
