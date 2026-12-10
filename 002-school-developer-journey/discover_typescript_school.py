#!/usr/bin/env python3
"""Evaluate the complete School model, publicly generate TypeScript and request actual Assist."""
import argparse
import json
import os
from pathlib import Path
import shutil
import sys
import tarfile
import tempfile
import xml.etree.ElementTree as ET
from java_source_support import require,run,sha,write_json
from verify import counts
CASE=Path(__file__).resolve().parent


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--skill-dir',type=Path,required=True);p.add_argument('--output',type=Path,required=True);o=p.parse_args();o.output=o.output.resolve()
    if o.output.exists():p.error('Preserve previous discovery; use a fresh output')
    o.output.mkdir(parents=True,mode=0o700);lock=json.loads((CASE/'typescript-release-lock.json').read_text())
    report={'status':'FAIL','commands':[],'stamps':[],'generator_origin':'public-service',
        'source_lock_sha256':sha(CASE/'typescript-release-lock.json'),'model_source_sha256':sha(CASE/'model.xml')}
    env={**os.environ,'TEAQL_SKILL_DIR':str(o.skill_dir.resolve()),'TEAQL_TELEMETRY_ENABLED':'false','PYTHONDONTWRITEBYTECODE':'1'}
    try:
        require(shutil.disk_usage(o.output).free>3*1024**3,'Need3GiB before Node workspace preparation')
        root=ET.parse(CASE/'model.xml').getroot();require(root.get('model_uuid')=='614def4b-0bc2-4a39-b74d-b35ce7a9b2b2'and len(list(root))==3,'Original complete School model required');report['model_uuid']=root.get('model_uuid')
        with tempfile.TemporaryDirectory(prefix='teaql-case002-typescript-discovery-')as directory:
            scratch=Path(directory);report['registered_disposable_root']=directory;model=scratch/'model.xml';shutil.copyfile(CASE/'model.xml',model)
            library=scratch/'typescript-lib-core';app=scratch/'typescript-app-console'
            def command(label,args):return run(report,o.output,label,args,scratch,env,timeout=300)
            def modeled(label,target,extra=()):
                identity=json.loads(command('capture-'+label,[sys.executable,o.skill_dir/'scripts/model_provenance.py','capture']))
                command('stamp-'+label,[sys.executable,o.skill_dir/'scripts/model_provenance.py','stamp','--input',model])
                stamped=ET.parse(model).getroot();require(stamped.get('model_uuid')==report['model_uuid']and identity['actor']=={k:stamped.get(k)for k in ['agent','agent_version','llm_provider','llm_model']},'Actual fresh actor/stable identity required')
                report['stamps'].append({'operation':label,'discovery':identity,'model_sha256':sha(model)})
                return command(label,['cargo-teaql','--endpoint-prefix','https://api.teaql.io/latest/','--input',model,target,*extra])
            try:
                require(command('client',['cargo-teaql','--version']).strip()=='teaql '+lock['client'],'Exact public client')
                report['node']=command('node',['node','--version']).strip();report['npm']=command('npm',['npm','--version']).strip()
                require(report['node']=='v'+lock['node']and report['npm']==lock['npm'],'Exact Node/npm tools')
                report['deployed_components']=command('versions',['cargo-teaql','version']);services=command('services',['cargo-teaql','services'])
                require('typescript-lib-core'in services and'typescript-app-console'in services,'Advertised TypeScript targets required')
                report['evaluation']=counts(modeled('evaluate','evaluate'));require(not any(report['evaluation'].values()),'Read diagnostics and repair model before generation')
                print('Model Ready — TypeScript School:0 errors,0 warnings,0 suggestions',flush=True)
                modeled('generate-library','typescript-lib-core',['--output',library]);modeled('generate-workspace','typescript-app-console',['--output',app])
                instructions={str(path.relative_to(app)):path.read_text()for path in app.rglob('AGENTS.md')};require(instructions,'Application instructions required');write_json(o.output/'generated-instructions.json',instructions)
                actions=[('write-platform','write/platform'),('query-platform','query/platform'),('expression-platform','expression/platform'),('write-school','write/school'),('query-school','query/school'),('expression-school','expression/school')]
                fields=['platform.id','platform.name','school.id','school.version','school.name','school.address','school.platform','school.school_type','school.student_capacity','school.established_date','school.active','school.create_time','school.update_time']
                actions += [('field-'+field.replace('.','-'),'query/'+field)for field in fields]
                actions += [('runtime-custom','runtime-custom'),('ensure-schema','ensure-schema')]
                for label,target in actions:modeled(label,'typescript-assist-'+target)
                report.update(status='PASS',fresh_model_operations=len(report['stamps']),scope='Public complete School TypeScript generation/current caller/progressive Assist only. Native Node runtime,SQLite and browser qualification pending.')
            finally:
                # Preserve complete or partial generated fixtures and diagnostics,
                # without reading/searching domain source for API discovery.
                existing=[base for base in [library,app]if base.is_dir()]
                report['workspace_files_sha256']={str(path.relative_to(scratch)):sha(path)for base in existing for path in base.rglob('*')if path.is_file()}
                report['generated_library_sha256']={n:h for n,h in report['workspace_files_sha256'].items()if n.startswith('typescript-lib-core/')}
                if existing:
                    archive=o.output/'generated-workspaces.tar.gz'
                    with tarfile.open(archive,'w:gz')as bundle:
                        for base in existing:bundle.add(base,arcname=base.name)
                    report['generated_archive_sha256']=sha(archive)
                if model.exists():shutil.copyfile(model,o.output/'submitted-model.xml');report['submitted_model_sha256']=sha(model)
                report['scratch_logical_bytes_before_cleanup']=sum(path.stat().st_size for path in scratch.rglob('*')if path.is_file())
    except Exception as error:report['status']='FAIL';report['error']=str(error)
    finally:
        report['scratch_removed']=not Path(report.get('registered_disposable_root','/missing-owned-typescript-discovery')).exists();write_json(o.output/'result.json',report)
        print(json.dumps({k:report.get(k)for k in ['status','error','fresh_model_operations','scratch_removed']}),flush=True)
    return 0 if report['status']=='PASS'else 1


if __name__=='__main__':sys.exit(main())
