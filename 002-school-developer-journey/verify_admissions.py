#!/usr/bin/env python3
"""Verify partial-update invariants and trusted reviewer derivation on real SQLite."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import sqlite3
import sys
import xml.etree.ElementTree as ET
from admissions_consumer import admissions_consumer
from verify import CASE, sha, require
from check_admissions_database import snapshot, check_created, check

SOURCES = ['model.xml', 'school_app.py', 'school-fixture.json', 'dependencies.txt', 'verify.py', 'admissions_consumer.py',
    'admissions_rules.py', 'school_admissions.py', 'check_admissions_database.py', 'verify_admissions.py',
    'delta_setup.py', 'delta-assist-school.md', 'delta-assist-source.json',
    'framework-rules-source.json', 'missing-assist-admissions-2026-12-10.json']


def clone(source, target):
    with sqlite3.connect(source.as_uri()+'?mode=ro',uri=True) as reader, sqlite3.connect(target) as writer:
        reader.backup(writer)


def verify(options, report, evidence):
    original=ET.parse(CASE/'model.xml').getroot(); additive=ET.parse(CASE/'model-admissions.xml').getroot()
    require(original.get('model_uuid') == additive.get('model_uuid') and additive.get('version') == '1.0.3',
        'Preserve original model identity through the additive fresh-database profile')
    report['model_scope']={'version':'1.0.3','same_model_uuid':additive.get('model_uuid'),
        'database':'Fresh SQLite only; no existing-database migration qualification'}
    authority=json.loads((CASE/'delta-assist-source.json').read_text())
    require(authority['status']=='source-rendered-candidate-not-deployed'
        and authority['rendered_school_sha256']==sha(CASE/'delta-assist-school.md'), 'Keep the exact undeployed recipe identity')
    report['assist_authority']=authority
    with admissions_consumer(options, report, evidence, SOURCES) as (python,run):
        protocol=json.loads((CASE/'framework-rules-source.json').read_text())
        command="import importlib.metadata as m,hashlib,json;d=m.distribution('teaql');names="+repr(list(protocol['files']))+";print(json.dumps({n:hashlib.sha256(d.locate_file(n).read_bytes()).hexdigest() for n in names}))"
        hashes=json.loads(run('published-framework-fingerprints',[python,'-c',command]))
        require(hashes==protocol['files'],'Require exact published Checker/Value/Context interfaces, not a source runtime override')
        report['framework_files']=hashes
        run('compile',[python,'-m','py_compile',CASE/'admissions_rules.py',CASE/'school_admissions.py',CASE/'delta_setup.py'])
        database=evidence/'admissions.sqlite';report['cases']=[];report['independent_after']={}
        baseline=None;previous=None;concurrent=evidence/'concurrency.sqlite'
        for phase in ['create','capacity-reject','close','zero-capacity','reopen-reject',
            'positive-reopen','unrelated-edit','guards','restart','concurrency','restart-concurrency']:
            selected=concurrent if phase in {'concurrency','restart-concurrency'} else database
            output=run(phase,[python,'-O',CASE/'school_admissions.py','--database',selected,'--phase',phase])
            values=[json.loads(line.removeprefix('SCHOOL_ADMISSIONS_RESULT ')) for line in output.splitlines()
                if line.startswith('SCHOOL_ADMISSIONS_RESULT ')]
            require(len(values)==1 and values[0]['status']=='PASS' and values[0]['scopeReleased'], 'Require complete native result and released save scope')
            report['cases'].append(values[0])
            if phase=='create':
                baseline=check_created(database,json.loads((CASE/'school-fixture.json').read_text()))
                (evidence/'baseline.json').write_text(json.dumps(baseline,indent=2)+'\n');clone(database,concurrent)
            actual=check(selected,baseline,phase)
            if phase in {'capacity-reject','reopen-reject','guards','restart'}:
                require(actual==previous,'Rejected/read-only admissions phase changed any column/timestamp')
            if phase=='restart-concurrency':
                require(actual==report['independent_after']['concurrency'],'Restart changed the concurrent winner')
            report['independent_after'][phase]=actual
            if selected==database:previous=actual
        report['independent_before']=baseline
        for name,phase in [(database,'restart'),(concurrent,'restart-concurrency')]:
            run('oracle-optimized-'+phase,[sys.executable,'-O',CASE/'check_admissions_database.py',name,
                '--baseline',evidence/'baseline.json','--phase',phase])
        report['negative_oracles']=[]
        for label,statement,expected in [
            ('actor',"UPDATE school_data SET reviewed_by_reference='client-spoof' WHERE id=1",'Admissions field mismatch: reviewed_by_reference'),
            ('constant',"UPDATE school_type_data SET name='Changed constant' WHERE id=1001",'Unrelated admissions domain table changed: school_type_data')]:
            damaged=evidence/('corrupted-'+label+'.sqlite');clone(database,damaged)
            with sqlite3.connect(damaged) as writer:writer.execute(statement)
            try:check(damaged,baseline,'restart')
            except RuntimeError as error:
                require(str(error)==expected,'Precise independent corruption diagnostic')
                report['negative_oracles'].append({'status':'PASS','diagnostic':str(error),'database_sha256':sha(damaged)})
            else:raise RuntimeError('Independent oracle accepted corrupted admissions data')
        require(all(sha(CASE/n)==v for n,v in report['source_sha256'].items()), 'Source drift during admissions execution')
        report['native_processes']=11;report['database_sha256']={f.name:sha(f) for f in evidence.glob('*.sqlite')}
        report['policy_boundary']='Application-owned single-School validation/attribution; generated-default mutation policy retained, not tenant or row-authorization approval'


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--report',type=Path,required=True)
    p.add_argument('--skill-dir',type=Path);options=p.parse_args();options.report=options.report.resolve();evidence=options.report.with_suffix('.evidence')
    if options.report.exists() or evidence.exists():p.error('Protect earlier native evidence')
    evidence.mkdir(parents=True);report={'status':'FAIL','observed_at':datetime.now(timezone.utc).isoformat(),'commands':[],
        'scope':'Published Python0.7.0 / Python3.10 / Linux / file SQLite; additive School1.0.3 on fresh DB, single-save owner/version-bound full validation view over real delta-only callbacks, active/capacity invariant, context-derived reviewer field, DTO/scope/base-check/NotLoaded controls and real concurrent version guard. Undeployed bundled Assist candidate; no migration, authorization or other-runtime/provider qualification.'}
    try:verify(options,report,evidence);report['status']='PASS'
    except Exception as error:report['error']=str(error);print(error,file=sys.stderr)
    finally:
        if '_scratch' in report:report['scratch_removed']=not Path(report.pop('_scratch')).exists()
        if not report.get('scratch_removed'):report['status']='FAIL'
        options.report.write_text(json.dumps(report,indent=2)+'\n')
        print(json.dumps({'status':report['status'],'report':str(options.report),'scratch_removed':report.get('scratch_removed')}),flush=True)
    return 0 if report['status']=='PASS' else 1


if __name__=='__main__':raise SystemExit(main())
