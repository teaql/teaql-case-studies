#!/usr/bin/env python3
"""Bind a real model-only evaluation to the exact candidate reviewed by a worksheet."""
import argparse
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import xml.etree.ElementTree as ET
from java_source_support import require,run,sha,write_json
from verify import counts
CASE=Path(__file__).resolve().parent


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--skill-dir',type=Path,required=True);p.add_argument('--report',type=Path,required=True);o=p.parse_args();o.report=o.report.resolve();evidence=o.report.with_suffix('.evidence')
    if o.report.exists()or evidence.exists():p.error('Preserve previous evaluation')
    evidence.mkdir(parents=True,mode=0o700);report={'status':'FAIL','commands':[],'date':datetime.now(timezone.utc).date().isoformat(),
        'source_model':'model-growth.xml','source_model_sha256':sha(CASE/'model-growth.xml'),'teaql_runtime_feature_verified':False}
    env={**os.environ,'TEAQL_SKILL_DIR':str(o.skill_dir.resolve()),'TEAQL_TELEMETRY_ENABLED':'false'}
    try:
        model_root=ET.parse(CASE/'model-growth.xml').getroot();require(len(list(model_root))==3 and model_root.get('model_uuid')=='614def4b-0bc2-4a39-b74d-b35ce7a9b2b2','Saved complete original-identity candidate required')
        with tempfile.TemporaryDirectory(prefix='teaql-case002-review-evaluation-')as directory:
            report['registered_disposable_root']=directory;scratch=Path(directory);model=scratch/'model-growth.xml';shutil.copyfile(CASE/'model-growth.xml',model)
            def command(label,args):return run(report,evidence,label,args,scratch,env,timeout=300)
            require(command('client',['cargo-teaql','--version']).strip()=='teaql 2.0.14','Exact client required')
            report['deployed_components']=command('versions',['cargo-teaql','version'])
            identity=json.loads(command('actual-host',[sys.executable,o.skill_dir/'scripts/model_provenance.py','capture']))
            command('stamp',[sys.executable,o.skill_dir/'scripts/model_provenance.py','stamp','--input',model])
            stamped=ET.parse(model).getroot();require(identity['actor']=={k:stamped.get(k)for k in ['agent','agent_version','llm_provider','llm_model']},'Fresh actual actor required')
            output=command('evaluate',['cargo-teaql','--endpoint-prefix','https://api.teaql.io/latest/','--input',model,'evaluate'])
            evaluation=counts(output);require(not any(evaluation.values()),'Read and repair current model diagnostics before acceptance')
            require(sha(CASE/'model-growth.xml')==report['source_model_sha256'],'Candidate source changed during evaluation')
            shutil.copyfile(model,evidence/'submitted-model-growth.xml')
            report.update(status='PASS_MODEL_EVALUATION_ONLY',model_uuid=stamped.get('model_uuid'),evaluation=evaluation,
                submitted_model_sha256=sha(model),actual_actor=identity['actor'],fresh_model_operations=1,
                scope='Fresh public model evaluation of the saved optional-website candidate only. No generated library,application,Workbench UI,provider or new runtime behavior qualification.')
            report['scratch_logical_bytes_before_cleanup']=sum(v.stat().st_size for v in scratch.rglob('*')if v.is_file())
    except Exception as error:report['error']=str(error)
    finally:
        report['scratch_removed']=not Path(report.get('registered_disposable_root','/missing-owned-review-evaluation')).exists();write_json(o.report,report)
        print(json.dumps({k:report.get(k)for k in ['status','evaluation','error']}),flush=True)
    return 0 if report['status']=='PASS_MODEL_EVALUATION_ONLY'else 1


if __name__=='__main__':sys.exit(main())
