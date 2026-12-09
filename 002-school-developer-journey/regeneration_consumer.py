"""One disposable published-package consumer, with current caller provenance."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from verify import CASE, counts, require, sha

ACTOR_FIELDS = ('agent', 'agent_version', 'llm_provider', 'llm_model', 'skill_version')
ASSIST = ('ensure-schema', 'write/school', 'query/school', 'expression/school',
    'query/platform', 'query/platform.id', 'query/school.id', 'query/school.name',
    'query/school.address', 'query/school.student_capacity')


@contextmanager
def consumer(options, profile, model_name, report, evidence, sources):
    require(shutil.disk_usage(evidence).free >= 2*1024**3, 'Need 2 GiB free before generation/install')
    source = CASE/model_name
    root = ET.parse(source).getroot()
    require(root.get('model_uuid') and len(list(root)) == 3, 'Complete committed School model required first')
    skill = options.skill_dir or os.environ.get('TEAQL_SKILL_DIR')
    require(skill and (Path(skill)/'scripts/model_provenance.py').is_file(), 'Set TEAQL_SKILL_DIR to the current Agent Kit')
    report.update(profile=profile, profile_model=model_name, model_source_sha256=sha(source),
        source_sha256={name: sha(CASE/name) for name in sources}, commands=[], stamp_records=[],
        source_actor={key: root.get(key) for key in ACTOR_FIELDS}, model_uuid=root.get('model_uuid'),
        parent_model_uuid=root.get('parent_model_uuid'), python=sys.version.split()[0])
    env = {**os.environ, 'TEAQL_TELEMETRY_ENABLED': 'false', 'PYTHONNOUSERSITE': '1',
        'PYTHONDONTWRITEBYTECODE': '1', 'PIP_INDEX_URL': 'https://pypi.org/simple',
        'PIP_EXTRA_INDEX_URL': '', 'PIP_CONFIG_FILE': os.devnull}
    for key in ('PYTHONPATH', 'PYTHONHOME', 'PIP_FIND_LINKS'): env.pop(key, None)
    cli = os.environ.get('TEAQL_CLI', 'cargo-teaql')
    with tempfile.TemporaryDirectory(prefix='teaql-school-regeneration-') as owned:
        scratch = Path(owned); report['_scratch'] = owned; model = scratch/'model.xml'
        shutil.copyfile(source, model); (scratch/'tmp').mkdir()
        env.update(TMPDIR=str(scratch/'tmp'), PYTHONPYCACHEPREFIX=str(scratch/'bytecode'))
        def run(label, argv, allowed=(0,)):
            argv = list(map(str, argv)); timed_out = False
            process = subprocess.Popen(argv, cwd=scratch, env=env, text=True,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
            try: stdout, stderr = process.communicate(timeout=600)
            except subprocess.TimeoutExpired:
                timed_out = True; os.killpg(process.pid, signal.SIGKILL); stdout, stderr = process.communicate()
            finally:
                if process.poll() is None: os.killpg(process.pid, signal.SIGKILL); process.communicate()
            log = evidence/(profile+'-'+label+'.log'); log.write_text(stdout+stderr)
            report['commands'].append({'step': label, 'argv': argv, 'exit_code': process.returncode,
                'timed_out': timed_out, 'allowed_exit_codes': list(allowed), 'log_sha256': sha(log)})
            require(not timed_out and process.returncode in allowed, label+' failed:\n'+stdout+stderr)
            print('PASS '+profile+'-'+label, flush=True); return stdout
        evaluated_actor = None
        def stamp(label):
            capture = json.loads(run('capture-'+label,
                [sys.executable, Path(skill)/'scripts/model_provenance.py', 'capture']))
            run('stamp-'+label, [sys.executable, Path(skill)/'scripts/model_provenance.py', 'stamp', '--input', model])
            current = ET.parse(model).getroot()
            require(current.get('model_uuid') == root.get('model_uuid')
                and current.get('parent_model_uuid') == root.get('parent_model_uuid'), 'Stamping must preserve model lineage')
            actor = {key: current.get(key) for key in ACTOR_FIELDS}
            require(all(isinstance(v, str) and v for v in actor.values()), 'Use actual discovered values or explicit unknown')
            require(capture['actor'] == {key: actor[key] for key in ACTOR_FIELDS if key != 'skill_version'},
                'The stamped actor must match fresh actual-host discovery')
            if env.get('CODEX_THREAD_ID'):
                require(capture['session_id'] == env['CODEX_THREAD_ID'], 'Use this exact active session, never another recent log')
            report['stamp_records'].append({'operation': label, 'actor': actor,
                'model_uuid': current.get('model_uuid'), 'model_sha256': sha(model), 'discovery': capture})
            return actor
        def teaql(label, action, extra=()):
            nonlocal evaluated_actor
            actor = stamp(label)
            if action != 'evaluate' and evaluated_actor != actor:
                refresh = 'identity-refresh-'+str(len(report['stamp_records']))
                teaql(refresh, 'evaluate'); actor = stamp(label+'-after-refresh')
                require(actor == evaluated_actor, 'Caller identity changed again; re-evaluate before generation/Assist')
            output = run(label, [cli, '--endpoint-prefix', 'https://api.teaql.io/latest/', '--input', model, action, *extra])
            if action == 'evaluate':
                evaluation = counts(output); require(not any(evaluation.values()), 'Repair the saved model before generation')
                evaluated_actor = actor; report['evaluation'] = evaluation
            return output
        original = {}; app = scratch/'python-app-console'; failed = False
        try:
            require(run('client', [cli, '--version']).strip() == 'teaql 2.0.14', 'Require exact supported CLI')
            report['deployed_components'] = run('deployed-components', [cli, 'version'])
            require('python-app-console' in run('services', [cli, 'services']), 'Use the advertised application target')
            teaql('evaluate', 'evaluate'); print('Model Ready '+profile+' — 0 errors, 0 warnings, 0 suggestions', flush=True)
            shutil.copyfile(model, evidence/(profile+'-evaluated-model.xml'))
            teaql('generate', 'python-app-console', ['--output', app])
            report['generated_instructions'] = {name: (app/name).read_text() for name in ['AGENTS.md', 'README.md', 'pyproject.toml']}
            original = {str(p.relative_to(app)): sha(p) for p in app.rglob('*') if p.is_file()}
            report['generated_files_before'] = original
            actions = ASSIST+(('query/school.website',) if root.find('school').get('website') is not None else ())
            for action in actions:
                teaql('assist-'+action.replace('/', '-').replace('.', '-'), 'python-assist-'+action)
            shutil.copyfile(model, evidence/(profile+'-submitted-model.xml'))
            report['submitted_model_sha256'] = sha(model)
            report['submitted_actor'] = {key: ET.parse(model).getroot().get(key) for key in ACTOR_FIELDS}
            environment = scratch/'venv'; run('venv', [sys.executable, '-m', 'venv', environment]); python = environment/'bin/python'
            run('install', [python, '-m', 'pip', 'install', '--disable-pip-version-check', '--index-url',
                'https://pypi.org/simple', '-c', CASE/'dependencies.txt', app])
            report['resolved_dependencies'] = run('resolved-dependencies', [python, '-m', 'pip', 'freeze']).splitlines()
            origin = json.loads(run('runtime-origin', [python, '-c', "import importlib.metadata as m,json;d=m.distribution('teaql');print(json.dumps({'version':d.version,'direct_url':d.read_text('direct_url.json')}))"]))
            require(origin == {'version': '0.7.0', 'direct_url': None}, 'Only the pinned published runtime qualifies')
            report['runtime'] = origin
            lock = json.loads((CASE/'framework-rules-source.json').read_text())
            fingerprint = "import hashlib,importlib.metadata as m,json,urllib.request,zipfile;from pathlib import Path;p=Path("+repr(str(scratch/'public-runtime.whl'))+");p.write_bytes(urllib.request.urlopen("+repr(lock['wheel'])+",timeout=60).read());d=m.distribution('teaql');z=zipfile.ZipFile(p);names=[n for n in z.namelist() if n.startswith('teaql/') and n.endswith('.py')];changed=[n for n in names if hashlib.sha256(z.read(n)).hexdigest()!=hashlib.sha256(d.locate_file(n).read_bytes()).hexdigest()];print(json.dumps({'wheelSha256':hashlib.sha256(p.read_bytes()).hexdigest(),'frameworkModules':len(names),'changed':changed}))"
            fingerprints = json.loads(run('published-wheel-fingerprints', [python, '-c', fingerprint]))
            require(fingerprints['wheelSha256'] == lock['wheelSha256'] and fingerprints['frameworkModules'] > 0
                and not fingerprints['changed'], 'Installed runtime framework must match exact immutable public wheel')
            report['published_wheel'] = {'url': lock['wheel'], **fingerprints}
            yield python, run
        except BaseException: failed = True; raise
        finally:
            current = {name: sha(app/name) if (app/name).is_file() else None for name in original}
            changed = [name for name in original if original[name] != current[name]]
            report.update(generated_files_after=current, generated_files_changed=changed,
                generated_files_unchanged=len(original)-len(changed),
                scratch_logical_bytes_before_cleanup=sum(p.stat().st_size for p in scratch.rglob('*') if p.is_file()))
            if not failed: require(not changed and len(original) == 22, 'All 22 original generated files must stay unchanged')
