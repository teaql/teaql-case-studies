#!/usr/bin/env python3
"""Evaluate complete School, publicly generate Rust and discover the actual APIs."""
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
CASE=Path(__file__).resolve().parent


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--skill-dir',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    o=p.parse_args();o.output=o.output.resolve()
    if o.output.exists():p.error('Preserve previous discovery; choose a fresh output')
    o.output.mkdir(parents=True,mode=0o700)
    lock=json.loads((CASE/'rust-release-lock.json').read_text())
    report={'status':'FAIL','commands':[],'stamps':[],'generator_origin':'public-service',
        'source_lock_sha256':sha(CASE/'rust-release-lock.json'),'model_source_sha256':sha(CASE/'model.xml')}
    env={**os.environ,'TEAQL_SKILL_DIR':str(o.skill_dir.resolve()),'TEAQL_TELEMETRY_ENABLED':'false','PYTHONDONTWRITEBYTECODE':'1'}
    try:
        require(shutil.disk_usage(o.output).free>5*1024**3,'Need5GiB before Rust workspace preparation')
        root=ET.parse(CASE/'model.xml').getroot()
        require(root.get('model_uuid')=='614def4b-0bc2-4a39-b74d-b35ce7a9b2b2' and len(list(root))==3,'Original complete School model required')
        report['model_uuid']=root.get('model_uuid')
        with tempfile.TemporaryDirectory(prefix='teaql-case002-rust-discovery-') as directory:
            scratch=Path(directory);report['registered_disposable_root']=directory
            model=scratch/'model.xml';shutil.copyfile(CASE/'model.xml',model)
            def command(label,args):return run(report,o.output,label,args,scratch,env,timeout=300)
            def modeled(label,target,extra=()):
                identity=json.loads(command('capture-'+label,[sys.executable,o.skill_dir/'scripts/model_provenance.py','capture']))
                command('stamp-'+label,[sys.executable,o.skill_dir/'scripts/model_provenance.py','stamp','--input',model])
                stamped=ET.parse(model).getroot()
                require(stamped.get('model_uuid')==report['model_uuid'] and identity['actor']=={k:stamped.get(k) for k in ['agent','agent_version','llm_provider','llm_model']},'Fresh actual actor and stable model identity required')
                report['stamps'].append({'operation':label,'discovery':identity,'model_sha256':sha(model)})
                return command(label,['cargo-teaql','--endpoint-prefix','https://api.teaql.io/latest/','--input',model,target,*extra])
            require(command('client',['cargo-teaql','--version']).strip()=='teaql '+lock['client'],'Exact public client')
            report['rustc']=command('rustc',['rustc','--version']).strip();report['cargo']=command('cargo',['cargo','--version']).strip()
            require(report['rustc'].startswith('rustc '+lock['rustc']+' ') and report['cargo'].startswith('cargo '+lock['cargo']+' '),'Exact native toolchain')
            report['deployed_components']=command('versions',['cargo-teaql','version']);services=command('services',['cargo-teaql','services'])
            require('rust-lib-core' in services and 'rust-app-console' in services,'Advertised public Rust targets required')
            report['evaluation']=counts(modeled('evaluate','evaluate'));require(not any(report['evaluation'].values()),'Read diagnostics and repair the model first')
            print('Model Ready — Rust School:0 errors,0 warnings,0 suggestions',flush=True)
            library=scratch/'rust-lib-core';app=scratch/'rust-app-console'
            modeled('generate-library','rust-lib-core',['--output',library]);modeled('generate-workspace','rust-app-console',['--output',app])
            instructions={str(path.relative_to(app)):path.read_text() for path in app.rglob('AGENTS.md')};require(instructions,'Generated application instructions required');write_json(o.output/'generated-instructions.json',instructions)
            # Archive and fingerprints only; never search/read domain-library source to discover APIs.
            original={str(path.relative_to(scratch)):sha(path) for base in [library,app]for path in base.rglob('*')if path.is_file()}
            report['workspace_files_sha256']=original;report['generated_library_sha256']={n:h for n,h in original.items()if n.startswith('rust-lib-core/')}
            require(report['generated_library_sha256'],'Complete generated library required')
            archive=o.output/'generated-workspaces.tar.gz'
            with tarfile.open(archive,'w:gz')as bundle:
                bundle.add(library,arcname='rust-lib-core');bundle.add(app,arcname='rust-app-console')
            actions=[('write-platform','write/platform'),('query-platform','query/platform'),('expression-platform','expression/platform'),('write-school','write/school'),('query-school','query/school'),('expression-school','expression/school')]
            fields=['platform.id','platform.name','school.id','school.version','school.name','school.address','school.platform','school.school_type','school.student_capacity','school.established_date','school.active','school.create_time','school.update_time']
            actions += [('field-'+field.replace('.','-'),'query/'+field)for field in fields]
            actions += [('runtime-custom','runtime-custom/school'),('ensure-schema','ensure-schema')]
            for label,target in actions:modeled(label,'rust-assist-'+target)
            shutil.copyfile(model,o.output/'submitted-model.xml')
            report.update(status='PASS',submitted_model_sha256=sha(model),generated_archive_sha256=sha(archive),
                fresh_model_operations=len(report['stamps']),scratch_logical_bytes_before_cleanup=sum(path.stat().st_size for path in scratch.rglob('*')if path.is_file()),
                scope='Public full School Rust generation and actual-caller progressive Assist only. No native business/runtime qualification yet.')
    except Exception as error:report['error']=str(error)
    finally:
        report['scratch_removed']=not Path(report.get('registered_disposable_root','/missing-owned-rust-school-discovery')).exists();write_json(o.output/'result.json',report)
        print(json.dumps({k:report.get(k)for k in ['status','error','fresh_model_operations','scratch_removed']}),flush=True)
    return 0 if report['status']=='PASS' else 1


if __name__=='__main__':sys.exit(main())
