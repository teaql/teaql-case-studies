#!/usr/bin/env python3
"""Build the locked source-preview toolchain locally; never publish packages."""
import argparse
import json
import os
from pathlib import Path
import shlex
import shutil
import sys
import tarfile
import tempfile
from java_source_support import (archive_source, clean_env, git, logical_bytes, private_write,
                                 require, retain_tests, run, sha, totals, verify_checkout, write_json)

CASE = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ['workspaces', 'output', 'cache', 'maven', 'build-java-home', 'java-home']:
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--seed-runtime-cache', type=Path)
    parser.add_argument('--seed-generator-cache', type=Path)
    o = parser.parse_args()
    for key in ['workspaces', 'output', 'cache', 'maven', 'build_java_home', 'java_home']:
        setattr(o, key, getattr(o, key).resolve())
    if o.output.exists():
        parser.error('Preserve existing preparation receipts; choose a fresh output')
    o.output.mkdir(parents=True, mode=0o700)
    lock = json.loads((CASE / 'java-source-lock.json').read_text())
    report = {'status': 'FAIL', 'profile': lock['profile'], 'commands': [],
              'lock_sha256': sha(CASE / 'java-source-lock.json'), 'source_checkouts': {}}
    try:
        require(shutil.disk_usage(o.output).free > 8 * 1024 ** 3, 'Need8GiB before source builds')
        require(sha(CASE / lock['framework_fixture']['file']) == lock['framework_fixture']['sha256'],
                'Case-owned public synthetic framework fixture changed')
        o.workspaces.mkdir(parents=True, exist_ok=True)
        o.cache.mkdir(parents=True, exist_ok=True)
        env = clean_env(o.build_java_home)
        versions = run(report, o.output, 'maven-version', [o.maven, '--version'], o.output, env)
        require('Apache Maven ' + lock['tools']['maven'] in versions, 'Use the locked Maven version')
        builder = run(report, o.output, 'build-java-version', [o.build_java_home / 'bin/java', '--version'], o.output, env)
        require('17.' in builder.splitlines()[0], 'Source build requires Java17')
        consumer = run(report, o.output, 'consumer-java-version', [o.java_home / 'bin/java', '--version'], o.output, env)
        require(lock['tools']['consumer_java'] in consumer.splitlines()[0], 'Use the validated consumer JDK')
        for name, pin in lock['repositories'].items():
            repo = o.workspaces / name
            if not repo.exists():
                repo.mkdir()
                run(report, o.output, name + '-git-init', ['git', 'init', '-q'], repo, env)
                run(report, o.output, name + '-git-remote', ['git', 'remote', 'add', 'origin', pin['repository']], repo, env)
                run(report, o.output, name + '-git-fetch', ['git', 'fetch', '--depth=1', 'origin', pin['revision']], repo, env)
                run(report, o.output, name + '-git-checkout', ['git', 'checkout', '--detach', 'FETCH_HEAD'], repo, env)
            verify_checkout(repo, pin['revision'])
            require(git(repo, 'remote', 'get-url', 'origin') == pin['repository'], 'Source origin differs')
            report['source_checkouts'][name] = {'path': str(repo), **pin, 'dirty': False}
        # Current Kit requires seven entries. Only Java is executed here.
        config = {'schemaVersion': 1, 'runtimeSource': 'workspace', 'runtimes': {
            name: {'path': str(o.workspaces / name), 'version': lock['repositories'][name]['version']}
            for name in ['java', 'rust', 'golang', 'typescript', 'swift', 'dotnet', 'python']}}
        write_json(o.output / 'teaql-workspace.yaml', config)
        report.update(runtime_config=str(o.output / 'teaql-workspace.yaml'), kit=str(o.workspaces / 'agent-kit'),
                      metadata_scope='Other six clones are Kit resolver metadata only, not executed profiles')
        for name, seed in [('java-m2', o.seed_runtime_cache), ('generator-m2', o.seed_generator_cache)]:
            destination = o.cache / name
            if not destination.exists():
                if seed is not None:
                    require(seed.resolve() != destination, 'Seed must be a different owned dependency store')
                    shutil.copytree(seed, destination)
                else:
                    destination.mkdir()
        settings = o.cache / 'case004-settings.xml'
        content = ('<settings xmlns="http://maven.apache.org/SETTINGS/1.2.0"><mirrors>'
            '<mirror><id>teaql-public-nexus</id><mirrorOf>teaql,TEAQL</mirrorOf>'
            '<url>https://nexus.teaql.io/repository/maven-releases/</url></mirror>'
            '<mirror><id>central-public</id><mirrorOf>aliyun-public,central</mirrorOf>'
            '<url>https://repo.maven.apache.org/maven2/</url></mirror></mirrors></settings>')
        global_settings = o.cache / 'case004-global-settings.xml'
        for path, text in [(settings, content), (global_settings, '<settings xmlns="http://maven.apache.org/SETTINGS/1.2.0"/>')]:
            if path.exists():
                require(path.read_text() == text, 'Stable preparation settings differ; do not overwrite them')
            else:
                private_write(path, text.encode())
        for kind in ['runtime', 'generator']:
            out = o.output / kind
            out.mkdir(mode=0o700)
            key = 'java' if kind == 'runtime' else kind
            repo = o.workspaces / key
            revision = lock['repositories'][key]['revision']
            cache = o.cache / ('java-m2' if kind == 'runtime' else 'generator-m2')
            built = {'status': 'FAIL', 'profile': lock['profile'], 'source_commit': revision,
                     'source_checkout': str(repo), 'source_maven_cache': str(cache), 'commands': [],
                     'framework_fixture': lock['framework_fixture'] if kind == 'runtime' else None}
            try:
                with tempfile.TemporaryDirectory(prefix='teaql-case004-portable-' + kind + '-') as name:
                    owned = Path(name)
                    built['registered_disposable_root'] = name
                    source = owned / 'source'
                    archive_source(repo, revision, source)
                    native = owned / 'native-temp'
                    native.mkdir(mode=0o700)
                    build_env = clean_env(o.build_java_home)
                    common = [o.maven, '-B', '-ntp', '-s', settings, '-gs', global_settings,
                              '-Dmaven.repo.local=' + str(cache), '-Djava.io.tmpdir=' + str(native)]
                    if kind == 'runtime':
                        build_env['TEAQL_COMMITTED_EVENT_FIXTURE'] = str(CASE / lock['framework_fixture']['file'])
                        command = [*common, '-pl', 'teaql-runtime,teaql-sqlite', '-am', 'install']
                    else:
                        for label, args in [('init', ['git', 'init', '-q']), ('fetch', ['git', 'fetch', '-q', '--no-tags', '--depth=1', str(repo), revision]),
                                            ('reset', ['git', 'reset', '-q', '--mixed', 'FETCH_HEAD'])]:
                            run(built, out, 'archive-git-' + label, args, source, build_env)
                        binary = owned / 'bin'
                        binary.mkdir()
                        nested = [o.maven, '-B', '-ntp', '-s', settings, '-gs', global_settings, '-Dmaven.repo.local=' + str(cache)]
                        wrapper = binary / 'mvn'
                        wrapper.write_text('#!/bin/sh\nexport JAVA_HOME=' + shlex.quote(str(o.java_home))
                            + '\nexec ' + shlex.join(list(map(str, nested))) + ' "$@"\n')
                        wrapper.chmod(0o700)
                        build_env['PATH'] = str(binary) + ':' + build_env['PATH']
                        command = [*common, '-pl', 'generator', '-am', '-Dtest=' + ','.join(lock['generator_tests']),
                                   '-Dsurefire.failIfNoSpecifiedTests=false', 'install']
                    try:
                        run(built, out, 'maven-test-install', command, source, build_env)
                    finally:
                        suites = retain_tests(source, out)
                        built.update(suites=suites, totals=totals(suites),
                                     scratch_logical_bytes_before_cleanup=logical_bytes(owned))
                        if kind == 'generator':
                            directories = [p for p in (source / 'generator/target').iterdir() if p.is_dir()
                                and p.name not in ['classes', 'test-classes', 'surefire-reports', 'maven-status',
                                'generated-sources', 'generated-test-sources', 'maven-archiver']]
                            if (source / 'generator/build').is_dir():
                                directories.append(source / 'generator/build')
                            with tarfile.open(out / 'generated-source-fixtures.tar.gz', 'w:gz') as archive:
                                for directory in directories:
                                    archive.add(directory, arcname='fixtures/' + directory.name,
                                        filter=lambda item: None if any(part in ['target', 'classes', 'test-classes']
                                            for part in Path(item.name).parts[2:]) else item)
                    expected = 2000 if kind == 'runtime' else 15
                    require(built['totals'] == {'tests': expected, 'failures': 0, 'errors': 0, 'skipped': 0},
                            'Locked source test totals differ; do not skip or lower gates')
                    version = '6.4.0' if kind == 'runtime' else '1.1.0'
                    built.update(status='PASS', source_artifacts={str(p.relative_to(cache)): sha(p)
                        for p in (cache / 'io/teaql').glob('*/' + version + '/*.jar')})
            except Exception as error:
                built['error'] = str(error)
                raise
            finally:
                built['scratch_removed'] = not Path(built.get('registered_disposable_root', '/missing-owned')).exists()
                write_json(out / 'result.json', built)
            report[kind + '_build'] = str(out / 'result.json')
        report['status'] = 'PASS'
    except Exception as error:
        report['error'] = str(error)
    finally:
        write_json(o.output / 'result.json', report)
        print(json.dumps({'status': report['status'], 'scope': 'Source preview only', 'error': report.get('error')}), flush=True)
    return 0 if report['status'] == 'PASS' else 1


if __name__ == '__main__':
    sys.exit(main())
