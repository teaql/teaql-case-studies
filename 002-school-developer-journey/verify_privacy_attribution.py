#!/usr/bin/env python3
"""Rerun existing native privacy/attribution tasks with sealed public package/SDK identity."""
import argparse
from contextlib import contextmanager
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import platform
import re
import sys
import tarfile
import xml.etree.ElementTree as ET
import verify_admissions
import verify_diagnostics
from java_source_support import require,run as host_run,sha,write_json
CASE=Path(__file__).resolve().parent


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--profile',choices=['privacy','actor'],required=True)
    p.add_argument('--skill-dir',type=Path,required=True);p.add_argument('--report',type=Path,required=True);o=p.parse_args();o.report=o.report.resolve();evidence=o.report.with_suffix('.evidence')
    if o.report.exists()or evidence.exists():p.error('Preserve earlier full task execution')
    evidence.mkdir(parents=True,mode=0o700);feature='privacy-boundary'if o.profile=='privacy'else'actor-attribution'
    module=verify_diagnostics if o.profile=='privacy'else verify_admissions;model='model-diagnostics.xml'if o.profile=='privacy'else'model-admissions.xml'
    sources=sorted(set(module.SOURCES)|{Path(__file__).name,'java_source_support.py',model})
    report={'status':'FAIL','profile':feature,'runtime_origin':'release','date':datetime.now(timezone.utc).date().isoformat(),
        'profile_model':model,'model_source_sha256':sha(CASE/model),'source_sha256':{name:sha(CASE/name)for name in sources},
        'host':{'system':platform.system(),'machine':platform.machine()},'commands':[],'native_application_source_changed':False}
    raw={'status':'FAIL','commands':[]};raw_evidence=evidence/'native.evidence';raw_evidence.mkdir(mode=0o700)
    base=module.consumer if o.profile=='privacy'else module.admissions_consumer;sealed=[]
    try:
        require(sys.version.split()[0]=='3.10.12'and report['host']=={'system':'Linux','machine':'x86_64'},'Exact executed Python/Linux task profile required')
        actual=json.loads(host_run(report,evidence,'actual-host',[sys.executable,o.skill_dir/'scripts/model_provenance.py','capture'],CASE,os.environ.copy()))
        @contextmanager
        def guarded(*args):
            current=args[3]if o.profile=='privacy'else args[1];out=args[4]if o.profile=='privacy'else args[2]
            with base(*args)as (python,execute):
                scratch=Path(current['_scratch']);app=scratch/'python-app-console'
                sdk=current.get('generated_files_before')or{str(f.relative_to(app)):sha(f)for f in app.rglob('*')if f.is_file()
                    and 'build'not in f.relative_to(app).parts and not any(v.endswith('.egg-info')for v in f.relative_to(app).parts)}
                require(len(sdk)==22 and all(sha(app/name)==value for name,value in sdk.items()),'All22 exact original generated SDK/workspace artifacts required')
                submitted=ET.parse(scratch/'model.xml').getroot();require({k:submitted.get(k)for k in actual['actor']}==actual['actor'],'Native task must use this actual discovered actor')
                stamps=[v for v in current['commands']if v['step'].startswith('stamp-')]
                require(len(stamps)>=12,'Fresh helper stamp before model operations required')
                for command in stamps:
                    path=out/((current.get('profile','')+'-'if o.profile=='privacy'else'')+command['step']+'.log')
                    stamp=json.loads(path.read_text());require(stamp['actor']==actual['actor'],'Every retained model stamp must match this actual actor')
                archive=out/'original-sdk.tar.gz'
                with tarfile.open(archive,'w:gz')as bundle:
                    for name in sorted(sdk):bundle.add(app/name,arcname=name)
                name=re.search(r'(?m)^name\s*=\s*"([^"]+)"',current['generated_instructions']['pyproject.toml']).group(1)
                expected={n:h for n,h in sdk.items()if n.endswith('.py')and not n.startswith('app/')}
                code="import hashlib,importlib.metadata as m,json;d=m.distribution("+repr(name)+");names=sorted(str(f)for f in d.files if str(f).endswith('.py'));print(json.dumps({n:hashlib.sha256(d.locate_file(n).read_bytes()).hexdigest()for n in names}))"
                installed=json.loads(execute('actual-installed-generated-sdk',[python,'-c',code]));require(installed==expected,'Installed generated Python SDK bytes must match original artifacts')
                lock=json.loads((CASE/'framework-rules-source.json').read_text())
                code="import hashlib,importlib.metadata as m,json,urllib.request,zipfile;from pathlib import Path;p=Path("+repr(str(scratch/'sealed-public-runtime.whl'))+");p.write_bytes(urllib.request.urlopen("+repr(lock['wheel'])+",timeout=60).read());d=m.distribution('teaql');z=zipfile.ZipFile(p);names=[n for n in z.namelist()if n.startswith('teaql/')and n.endswith('.py')];print(json.dumps({'version':d.version,'direct_url':d.read_text('direct_url.json'),'wheel_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'framework_modules':len(names),'changed':[n for n in names if hashlib.sha256(z.read(n)).hexdigest()!=hashlib.sha256(d.locate_file(n).read_bytes()).hexdigest()]}))"
                public=json.loads(execute('sealed-public-wheel',[python,'-c',code]));require(public=={'version':'0.7.0','direct_url':None,'wheel_sha256':lock['wheelSha256'],'framework_modules':92,'changed':[]},'Exact immutable public runtime wheel and every installed framework module')
                record={'generated_sdk_files':22,'generated_sdk_sha256':sdk,'installed_generated_python_sha256':installed,
                    'original_sdk_archive_sha256':sha(archive),'public_runtime':public,'initial_model_stamp_operations':len(stamps)};sealed.append(record)
                try:yield python,execute
                finally:
                    record['generated_sdk_unchanged']=all((app/n).is_file()and sha(app/n)==h for n,h in sdk.items())
                    require(record['generated_sdk_unchanged'],'SDK source changed during native business verification')
        if o.profile=='privacy':module.consumer=guarded
        else:module.admissions_consumer=guarded
        try:module.verify(o,raw,raw_evidence);raw['status']='PASS'
        finally:
            if o.profile=='privacy':module.consumer=base
            else:module.admissions_consumer=base
            if '_scratch'in raw:raw['scratch_removed']=not Path(raw.pop('_scratch')).exists()
            elif raw.get('profiles'):
                raw['scratch_removed']=all(profile.get('scratch_removed')for profile in raw['profiles'])
            write_json(evidence/'native.json',raw)
        require(raw['status']=='PASS'and raw.get('scratch_removed')and len(sealed)==1 and sealed[0]['generated_sdk_unchanged'],'Full original native verifier and owned cleanup required')
        require(report['source_sha256']=={name:sha(CASE/name)for name in sources},'Task source changed during execution')
        after=json.loads(host_run(report,evidence,'actual-host-after',[sys.executable,o.skill_dir/'scripts/model_provenance.py','capture'],CASE,os.environ.copy()))
        require(all(actual[k]==after[k]for k in ['actor','session_id','turn_id']),'Actual caller changed during verification')
        report.update(status='PASS',published_runtime_version='0.7.0',python='3.10.12',actual_actor=actual['actor'],
            current_host_matches_retained_model_stamps=True,generated_sdk_files=22,generated_sdk_unchanged=True,
            generated_sdk_sha256=sealed[0]['generated_sdk_sha256'],installed_generated_python_sha256=sealed[0]['installed_generated_python_sha256'],
            original_sdk_archive_sha256=sealed[0]['original_sdk_archive_sha256'],public_runtime=sealed[0]['public_runtime'],
            native_receipt_sha256=sha(evidence/'native.json'),native_scratch_removed=True,
            native_business_processes=5 if o.profile=='privacy'else 11,
            scope='Exact public Python0.7.0/Python3.10.12/Linux x86_64/file SQLite existing native '+feature+' task only. Original business/verifier assertions unchanged;22original SDK artifacts and actual installed generated Python modules sealed;all92installed runtime modules match immutable public wheel. No other runtime/provider,external authentication,row/tenant authorization,encryption/reveal endpoint or general serialization qualification.')
        if o.profile=='privacy':report.update(masking_is_database_encryption=False,private_field='school.address',independent_oracle_processes=3,retained_damaged_databases=2,synthetic_protocol_controls=1)
        else:report.update(attribution_field='school.reviewed_by_reference',trusted_actors=['registry-admin-7','registry-admin-9'],native_input_scope_controls=17,retained_damaged_databases=2,
            assist_status='source-rendered-candidate-not-deployed;original native runtime remains immutable public0.7.0')
    except Exception as error:
        report['error']=str(error)
        if not(evidence/'native.json').exists():write_json(evidence/'native.json',raw)
    finally:
        write_json(o.report,report);print(json.dumps({k:report.get(k)for k in ['status','profile','error','native_business_processes']}),flush=True)
    return 0 if report['status']=='PASS'else 1


if __name__=='__main__':sys.exit(main())
