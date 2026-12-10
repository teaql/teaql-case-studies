#!/usr/bin/env python3
"""Design-only review packet rehearsal; no Workbench UI or deployment approval."""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET
CASE=Path(__file__).resolve().parent
ROLES=['model-evaluation','model-review-workbench','database-design','architecture','model-library','initial-workspace']
PROJECT='teaql-harness-workbench'


def require(ok,message):
    if not ok:raise ValueError(message)


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def accept_for_review(packet,identity,model_hash):
    require(packet['project']==PROJECT,'Retain approved engineering project name')
    require(packet['model_uuid']==identity,'Review must bind the original model identity')
    require(packet['candidate_sha256']==model_hash,'Review must bind the exact candidate bytes')
    require(packet['retained_evaluation']['errors']==0,'Retained model evaluation must have zero errors')
    require(len(packet['required_artifact_roles'])==6 and set(packet['required_artifact_roles'])==set(ROLES),'Six distinct handoff artifact responsibilities required')
    require(packet['decision']=='needs-human-review','A worksheet cannot grant deployment approval')
    require(packet['reviewer'] and packet['reason'].strip(),'Explicit reviewer and review reason required')
    require(packet['qualification']=='DESIGN_ONLY'and packet['production_ready']is False,'Design packet cannot promote runtime or production status')
    return 'READY_FOR_HUMAN_REVIEW_ONLY'


def exercise():
    original=ET.parse(CASE/'model.xml').getroot();candidate=ET.parse(CASE/'model-growth.xml').getroot()
    retained=json.loads((CASE/'model-review-evaluation-2026-12-10.json').read_text())
    require(retained['status']=='PASS_MODEL_EVALUATION_ONLY'and retained['source_model_sha256']==sha(CASE/'model-growth.xml'),'Exact current candidate source receipt')
    profile=retained
    require(profile['evaluation']=={'errors':0,'warnings':0,'suggestions':0}and profile['fresh_model_operations']==1,'Use actual fresh model evaluation,not an invented run')
    additions=[];relations=[]
    for entity in candidate:
        previous=original.find(entity.tag);require(previous is not None,'This worksheet reviews an additive existing-object example')
        additions.extend(entity.tag+'.'+field for field in sorted(set(entity.attrib)-set(previous.attrib))if not field.startswith('_'))
        for field,value in entity.attrib.items():
            if value.endswith('()')and candidate.find(value[:-2])is not None:relations.append([entity.tag,field,value[:-2]])
    constants=lambda root:{e.tag:{v.get('code'):v.get('id')for v in e.findall('_value')}for e in root if e.findall('_value')}
    packet={'project':PROJECT,'model_uuid':original.get('model_uuid'),'candidate_sha256':sha(CASE/'model-growth.xml'),
        'retained_evaluation':profile['evaluation'],'retained_evaluation_receipt':'model-review-evaluation-2026-12-10.json',
        'required_artifact_roles':ROLES,'decision':'needs-human-review','reviewer':'worksheet-developer',
        'reason':'Review the optional School website and its data/lifecycle implications','qualification':'DESIGN_ONLY','production_ready':False}
    checks=[];rejected=[]
    def record(name,ok):require(ok,name);checks.append(name)
    record('original-model-identity',original.get('model_uuid')==candidate.get('model_uuid')=='614def4b-0bc2-4a39-b74d-b35ce7a9b2b2')
    record('actual-additive-field',additions==['school.website']and candidate.find('school').get('website')=='https://school.example.org?')
    record('constant-object-identities-unchanged',constants(original)==constants(candidate))
    record('actual-three-model-relations',sorted(relations)==[['school','platform','platform'],['school','school_type','school_type'],['school_type','platform','platform']])
    record('six-artifact-responsibilities',len(ROLES)==6)
    record('ready-for-review-only',accept_for_review(packet,original.get('model_uuid'),sha(CASE/'model-growth.xml'))=='READY_FOR_HUMAN_REVIEW_ONLY')
    original_packet=copy.deepcopy(packet)
    mutations=[('project-rename','project','TeaQL Monetization Workbench'),('different-model','model_uuid','another-model'),
        ('changed-candidate','candidate_sha256','0'*64),('nonzero-evaluation','retained_evaluation',{'errors':1,'warnings':0,'suggestions':0}),
        ('missing-artifact','required_artifact_roles',ROLES[:-1]),('duplicate-artifact','required_artifact_roles',ROLES[:-1]+[ROLES[0]]),
        ('production-approval','decision','approved-for-production'),('missing-reviewer','reviewer',''),
        ('blank-reason','reason',' '),('runtime-promotion','production_ready',True)]
    for name,key,value in mutations:
        invalid=copy.deepcopy(packet);invalid[key]=value
        try:accept_for_review(invalid,original.get('model_uuid'),sha(CASE/'model-growth.xml'))
        except ValueError as error:rejected.append({'scenario':name,'diagnostic':str(error)})
        else:raise ValueError('Invalid review accepted: '+name)
        record(name,packet==original_packet)
    require(len(checks)==16 and len(rejected)==10,'Every review scenario required')
    return{'status':'PASS_WORKSHEET_ONLY','qualification':'DESIGN_ONLY','teaql_runtime_feature_verified':False,
        'profile_model':'model.xml','model_source_sha256':sha(CASE/'model.xml'),'engineering_project_name':PROJECT,
        'execution':'Python standard-library XML/model-diff and review-packet rehearsal only;no Workbench application,UI,generation,provider or fresh native run',
        'added_fields':additions,'relationships':sorted(relations),'required_artifact_roles':ROLES,
        'packet':packet,'result':'READY_FOR_HUMAN_REVIEW_ONLY','checks':checks,'rejected_inputs':rejected,
        'pending_implementation':['role-specific usable review UI','trusted review identity and permissions','versioned artifact generation and source binding','review decision persistence and collaboration','database migration review and implementation','complete business/customization/integration/production qualification']}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--report',type=Path,required=True);o=p.parse_args()
    if o.report.exists():p.error('Preserve earlier worksheet evidence')
    result=exercise();result['source_sha256']={n:sha(CASE/n)for n in ['model.xml','model-growth.xml','model-review-evaluation-2026-12-10.json','evaluate_model_review.py',Path(__file__).name,'model-review-authority.json','development-model-review-receipt-binding-001.json','development-model-review-receipt-binding-source-001.tar.gz','development-model-review-literal-002.json','development-model-review-literal-source-002.tar.gz']}
    o.report.parent.mkdir(parents=True,exist_ok=True);o.report.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:result[k]for k in ['status','qualification','engineering_project_name','added_fields','result']}))


if __name__=='__main__':main()
