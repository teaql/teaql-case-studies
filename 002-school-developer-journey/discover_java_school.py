#!/usr/bin/env python3
"""Evaluate the complete School model, generate publicly and request progressive Assist."""
import argparse
import json
import os
from pathlib import Path
import shutil
import sys
import tarfile
import tempfile
import xml.etree.ElementTree as ET
from java_source_support import require, run, sha, write_json
from verify import counts

CASE = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--skill-dir', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    o = parser.parse_args()
    o.output = o.output.resolve()
    if o.output.exists():
        parser.error('Preserve earlier discovery; use a fresh output')
    o.output.mkdir(parents=True, mode=0o700)
    lock = json.loads((CASE / 'java-release-lock.json').read_text())
    report = {'status': 'FAIL', 'commands': [], 'stamps': [], 'model_source_sha256': sha(CASE / 'model.xml'),
              'source_lock_sha256': sha(CASE / 'java-release-lock.json'), 'generator_origin': 'public-service'}
    env = {**os.environ, 'TEAQL_SKILL_DIR': str(o.skill_dir.resolve()), 'TEAQL_TELEMETRY_ENABLED': 'false',
           'PYTHONDONTWRITEBYTECODE': '1'}
    try:
        require(shutil.disk_usage(o.output).free > 2 * 1024 ** 3, 'Need2GiB before generation')
        root = ET.parse(CASE / 'model.xml').getroot()
        require(root.get('model_uuid') == '614def4b-0bc2-4a39-b74d-b35ce7a9b2b2'
                and len(list(root)) == 3, 'Preserve complete original School model/identity')
        report['model_uuid'] = root.get('model_uuid')
        with tempfile.TemporaryDirectory(prefix='teaql-case002-java-discovery-') as name:
            scratch = Path(name)
            report['registered_disposable_root'] = name
            model = scratch / 'model.xml'
            app = scratch / 'java-app-console'
            shutil.copyfile(CASE / 'model.xml', model)
            def command(label, args):
                return run(report, o.output, label, args, scratch, env, timeout=300)
            def stamp(label):
                identity = json.loads(command('capture-' + label,
                    [sys.executable, o.skill_dir / 'scripts/model_provenance.py', 'capture']))
                command('stamp-' + label, [sys.executable, o.skill_dir / 'scripts/model_provenance.py',
                                          'stamp', '--input', model])
                stamped = ET.parse(model).getroot()
                require(stamped.get('model_uuid') == report['model_uuid'], 'Model identity changed')
                require(identity['actor'] == {key: stamped.get(key) for key in
                    ['agent', 'agent_version', 'llm_provider', 'llm_model']}, 'Actual current actor required')
                report['stamps'].append({'operation': label, 'discovery': identity, 'model_sha256': sha(model)})
            def modeled(label, action, extra=()):
                stamp(label)
                return command(label, ['cargo-teaql', '--endpoint-prefix', 'https://api.teaql.io/latest/',
                    '--input', model, action, *extra])
            require(command('client', ['cargo-teaql', '--version']).strip() == 'teaql ' + lock['client'], 'Exact public client required')
            report['deployed_components'] = command('versions', ['cargo-teaql', 'version'])
            services = command('services', ['cargo-teaql', 'services'])
            require('java-app-console' in services, 'Use advertised console target')
            report['evaluation'] = counts(modeled('evaluate', 'evaluate'))
            require(not any(report['evaluation'].values()), 'Read diagnostics and repair model before generation')
            print('Model Ready — School Java: 0 errors, 0 warnings, 0 suggestions', flush=True)
            modeled('generate', 'java-app-console', ['--output', app])
            instructions = {str(path.relative_to(app)): path.read_text() for path in app.rglob('AGENTS.md')}
            require(instructions, 'Generated application instructions required before implementation')
            write_json(o.output / 'generated-instructions.json', instructions)
            # Fingerprint/archive only. Never read/search generated SDK implementations for API discovery.
            original = {str(path.relative_to(app)): sha(path) for path in app.rglob('*') if path.is_file()}
            report['workspace_files_sha256'] = original
            report['generated_sdk_sha256'] = {name: value for name, value in original.items() if name.startswith('lib/')}
            with tarfile.open(o.output / 'generated-workspace.tar.gz', 'w:gz') as archive:
                archive.add(app, arcname='workspace')
            actions = [('write-platform', 'java-assist-write/platform'), ('query-platform', 'java-assist-query/platform'),
                       ('write-school', 'java-assist-write/school'), ('query-school', 'java-assist-query/school'),
                       ('expression-school', 'java-assist-expression/school')]
            fields = ['platform.id', 'platform.name', 'school.id', 'school.version', 'school.name', 'school.address',
                      'school.platform', 'school.school_type', 'school.student_capacity', 'school.established_date',
                      'school.active', 'school.create_time', 'school.update_time']
            actions += [('field-' + field.replace('.', '-'), 'java-assist-query/' + field) for field in fields]
            actions += [('runtime-custom', 'java-assist-runtime-custom'), ('ensure-schema', 'java-assist-ensure-schema')]
            for label, action in actions:
                modeled(label, action)
            shutil.copyfile(model, o.output / 'submitted-model.xml')
            report.update(status='PASS', submitted_model_sha256=sha(model),
                generated_archive_sha256=sha(o.output / 'generated-workspace.tar.gz'),
                scratch_logical_bytes_before_cleanup=sum(path.stat().st_size for path in scratch.rglob('*') if path.is_file()),
                scope='Public School generation and fresh progressive Java Assist only; native/runtime/TFP qualification pending')
    except Exception as error:
        report['error'] = str(error)
    finally:
        report['scratch_removed'] = not Path(report.get('registered_disposable_root', '/missing-owned-school-java')).exists()
        write_json(o.output / 'result.json', report)
        print(json.dumps({key: report.get(key) for key in ['status', 'error', 'scratch_removed']}), flush=True)
    return 0 if report['status'] == 'PASS' else 1


if __name__ == '__main__':
    sys.exit(main())
