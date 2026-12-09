#!/usr/bin/env python3
"""Review two regenerated consumers through model/Assist/compiler/data evidence."""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import sys
import xml.etree.ElementTree as ET
from regeneration_consumer import ACTOR_FIELDS, consumer
from check_regeneration_database import check, stable_business_values
from verify import CASE, require, sha

SOURCES = ['model.xml', 'model-growth.xml', 'school_app.py', 'school_edit.py', 'school-fixture.json',
    'dependencies.txt', 'framework-rules-source.json', 'verify.py', 'regeneration_consumer.py',
    'check_admissions_database.py', 'check_readiness_database.py', 'check_regeneration_database.py', 'verify_regeneration.py',
    'regeneration-fixture.json', 'school_regeneration_probe.py']
PHASES = ['create', 'update', 'read', 'reject', 'missing']


def model_inventory(root, path='root'):
    result = {path+'/@'+key: value for key, value in root.attrib.items()
        if not (path == 'root' and key in ACTOR_FIELDS)}
    for i, child in enumerate(root): result.update(model_inventory(child, path+'/'+child.tag+'['+str(i)+']'))
    return result


def intended_change(first, second):
    before, after = model_inventory(first), model_inventory(second)
    delta = {key: [before.get(key), after.get(key)] for key in before.keys() | after.keys() if before.get(key) != after.get(key)}
    require(delta == {'root/@version': ['1.0.0', '1.0.1'],
        'root/school[2]/@website': [None, 'https://school.example.org?']}, 'Only the declared optional-website/version change is intended')
    require(first.get('model_uuid') == second.get('model_uuid') and first.get('parent_model_uuid') == second.get('parent_model_uuid'),
        'Preserve the committed model lineage')
    return delta


def verify(options, report, evidence):
    first = ET.parse(CASE/'model.xml').getroot(); second = ET.parse(CASE/'model-growth.xml').getroot()
    report.update(source_sha256={n: sha(CASE/n) for n in SOURCES}, model_source_sha256=sha(CASE/'model.xml'),
        profile_model='model.xml', model_delta=intended_change(first, second), profiles=[], model_diff_controls=[])
    for label, mutate in [('replaced-model-uuid', lambda r: r.set('model_uuid', '00000000-0000-4000-8000-000000000001')),
        ('unexpected-field-removal', lambda r: r.find('school').attrib.pop('address')),
        ('required-website-instead-of-optional', lambda r: r.find('school').set('website', 'https://school.example.org'))]:
        altered = deepcopy(second); mutate(altered)
        try: intended_change(first, altered)
        except RuntimeError as error: report['model_diff_controls'].append({'control': label, 'status': 'REJECTED', 'diagnostic': str(error)})
        else: raise RuntimeError('Model intent gate accepted altered input: '+label)
    fixture = json.loads((CASE/'school-fixture.json').read_text()); report['independent_oracle_processes'] = 0
    for profile, model in [('baseline', 'model.xml'), ('regenerated', 'model-growth.xml')]:
        current = {}; report['profiles'].append(current)
        try:
            with consumer(options, profile, model, current, evidence, SOURCES) as (python, run):
                run('compile', [python, '-m', 'py_compile', CASE/'school_app.py', CASE/'school_edit.py', CASE/'school_regeneration_probe.py'])
                database = evidence/(profile+'.sqlite'); current.update(cases=[], independent_after={})
                created = None; updated = None
                for phase in PHASES:
                    script = 'school_app.py' if phase == 'create' else 'school_edit.py'
                    output = run(phase, [python, '-O', CASE/script, '--database', database, '--phase', phase])
                    captures = [json.loads(line) for line in output.splitlines() if line.startswith('{"committed_audits":')]
                    require(len(captures) == 1 and captures[0]['status'] == 'PASS', 'Exactly one actual business result required')
                    result = captures[0]
                    require(result['phase'] == phase and result['committed_audits'] == (4 if phase == 'create' else 1 if phase == 'update' else 0),
                        'Exact initial seed plus business audit behavior')
                    actual = check(database, fixture, profile, phase, created)
                    if phase == 'create':
                        created = actual; (evidence/(profile+'-created.json')).write_text(json.dumps(created, indent=2)+'\n')
                    elif phase == 'update': updated = actual
                    else: require(actual == updated, 'Read/rejected/not-found phase changed complete stored state')
                    current['cases'].append(result); current['independent_after'][phase] = actual
                run('oracle-optimized', [sys.executable, '-O', CASE/'check_regeneration_database.py', database,
                    '--profile', profile, '--phase', 'missing', '--created', evidence/(profile+'-created.json')])
                report['independent_oracle_processes'] += 1
                current['negative_oracles'] = []
                controls = [('capacity', 'UPDATE school_data SET student_capacity=7 WHERE id=1', 'Regeneration School field: student_capacity')]
                if profile == 'regenerated': controls += [
                    ('website', "UPDATE school_data SET website='unreviewed.example' WHERE id=1", 'Regeneration optional website must stay SQL NULL'),
                    ('constant', "UPDATE school_type_data SET name='Changed constant' WHERE id=1001", 'Regeneration constant values')]
                for label, sql, expected in controls:
                    damaged = evidence/(profile+'-corrupted-'+label+'.sqlite')
                    with sqlite3.connect(database.as_uri()+'?mode=ro', uri=True) as source, sqlite3.connect(damaged) as target: source.backup(target)
                    with sqlite3.connect(damaged) as target: target.execute(sql)
                    output = run('oracle-negative-'+label, [sys.executable, '-O', CASE/'check_regeneration_database.py', damaged,
                        '--profile', profile, '--phase', 'missing', '--created', evidence/(profile+'-created.json')], allowed=(1,))
                    values = [json.loads(line.removeprefix('REGENERATION_ORACLE ')) for line in output.splitlines() if line.startswith('REGENERATION_ORACLE ')]
                    require(values == [{'status': 'FAIL', 'diagnostic': expected}], 'Precise optimized oracle rejection required')
                    current['negative_oracles'].append({'control': label, 'status': 'REJECTED', 'original_exit_code': 1, 'diagnostic': expected, 'database_sha256': sha(damaged)})
                    report['independent_oracle_processes'] += 1
                if profile == 'regenerated':
                    current['new_field_cases'] = []; current['independent_new_field_after'] = {}
                    for phase in ['roundtrip', 'restart']:
                        output = run('new-field-'+phase, [python, '-O', CASE/'school_regeneration_probe.py', '--database', database, '--phase', phase])
                        values = [json.loads(line.removeprefix('REGENERATION_FIELD_RESULT ')) for line in output.splitlines() if line.startswith('REGENERATION_FIELD_RESULT ')]
                        require(len(values) == 1 and values[0]['status'] == 'PASS', 'Actual new generated field API execution')
                        actual = check(database, fixture, profile, 'website', created)
                        if phase == 'restart': require(actual == current['independent_new_field_after']['roundtrip'], 'New-process field read changed stored values')
                        current['new_field_cases'].append(values[0]); current['independent_new_field_after'][phase] = actual
                    run('new-field-oracle-optimized', [sys.executable, '-O', CASE/'check_regeneration_database.py', database,
                        '--profile', profile, '--phase', 'website', '--created', evidence/(profile+'-created.json')])
                    report['independent_oracle_processes'] += 1
                current['database_sha256'] = sha(database)
                require(all(sha(CASE/n) == digest for n, digest in report['source_sha256'].items()), 'Application/model/tool source changed during verification')
            current['status'] = 'PASS'
        finally:
            if '_scratch' in current: current['scratch_removed'] = not Path(current.pop('_scratch')).exists()
            require(current.get('scratch_removed'), 'Disposable consumer must be removed after its children finish')
    baseline, regenerated = report['profiles']
    require(baseline['submitted_actor'] == regenerated['submitted_actor'], 'Compare model output under the same actual caller provenance')
    for phase in PHASES:
        require(stable_business_values(baseline['independent_after'][phase]) == stable_business_values(regenerated['independent_after'][phase]),
            'All established business values must remain equivalent across the two fresh profiles')
    before, after = baseline['generated_files_before'], regenerated['generated_files_before']
    changed = sorted(name for name in before.keys() | after.keys() if before.get(name) != after.get(name))
    require(changed, 'Evaluated optional-field regeneration must change generated output')
    submitted_first = ET.parse(evidence/'baseline-submitted-model.xml').getroot()
    submitted_second = ET.parse(evidence/'regenerated-submitted-model.xml').getroot()
    require(intended_change(submitted_first, submitted_second) == report['model_delta'], 'Submitted model intent changed during provenance stamping')
    report.update(status='PASS', native_processes=12, native_business_processes=12,
        fresh_consumers=2, fresh_databases=True, schema_migration_claimed=False,
        changed_generated_files=changed, application_files_unchanged=['school_app.py', 'school_edit.py'],
        model_uuid=submitted_first.get('model_uuid'), submitted_actor=baseline['submitted_actor'],
        provenance_scope='Current Agent Kit stamps before every model call; unavailable fields remain unknown; caller declaration is not authenticated provider attestation',
        generated_source_scope='File-byte hashes only; no generated domain-source API discovery or manual modification',
        runtime_scope='Immutable public Python0.7.0 wheel and public generator; Linux/Python3.10/file SQLite; no existing-database migration, other-runtime/provider, host, authorization or exporter qualification')


def main():
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('--report', type=Path, required=True)
    parser.add_argument('--skill-dir', type=Path); options = parser.parse_args(); options.report = options.report.resolve()
    evidence = options.report.with_suffix('.evidence')
    if options.report.exists() or evidence.exists(): parser.error('Protect earlier native evidence')
    evidence.mkdir(parents=True); report = {'status': 'FAIL', 'observed_at': datetime.now(timezone.utc).isoformat()}
    try: verify(options, report, evidence)
    except Exception as error: report['status'] = 'FAIL'; report['error'] = str(error); print(error, file=sys.stderr)
    finally:
        report['scratch_removed'] = bool(report.get('profiles')) and all(p.get('scratch_removed') for p in report['profiles'])
        if not report['scratch_removed']: report['status'] = 'FAIL'
        options.report.write_text(json.dumps(report, indent=2)+'\n')
        print(json.dumps({'status': report['status'], 'scratch_removed': report['scratch_removed']}), flush=True)
    return 0 if report['status'] == 'PASS' else 1


if __name__ == '__main__': raise SystemExit(main())
