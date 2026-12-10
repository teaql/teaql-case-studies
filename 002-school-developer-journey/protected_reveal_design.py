#!/usr/bin/env python3
"""Design-only metadata and grant worksheet; no encryption or reveal endpoint."""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET
CASE=Path(__file__).resolve().parent


def require(ok,message):
    if not ok:raise ValueError(message)


def metadata(general,instance):
    """An explicitly limited worksheet merge; portable schema remains pending."""
    result=copy.deepcopy(general)
    for key,value in instance.items():
        require(key in {'state','mode','expiresAt'},'Unsupported sparse override')
        result[key]=value
    return result


def decision(request,grant,context,now):
    require(set(request)=={'method','field','mode','purpose'},'Ordinary input cannot replace trusted context or grant')
    require(request['method']=='POST','Explicit non-prefetchable reveal operation required')
    require(request['purpose'].strip(),'Nonempty business purpose required')
    require(request['mode'] in {'REQUEST_ONCE','SHORT_SESSION'},'Declared reveal mode required')
    require(context['actor'] and context['session'] and context['permission_current'],'Current trusted actor/session/permission required')
    require(context['audit_ready'],'Reveal evidence must be recordable')
    require(grant['binding']==context['session'] and not grant['revoked'],'Active trusted binding required')
    require(grant['issued_at']<=now<grant['expires_at']<=grant['issued_at']+30,'Absolute non-sliding30second worksheet lifetime')
    require(request['field'] in grant['fields'],'Exact modeled field scope required')
    return 'AUTHORIZED_REHEARSAL_ONLY'


def presentation(loaded,is_null,effective,authorized,now):
    if not loaded:return 'NOT_LOADED'
    if is_null:return 'NULL'
    if effective.get('state')=='REVEALED'and authorized and now<effective['expiresAt']:return 'REVEALED_METADATA_ONLY'
    return 'LOCKED_OMIT_ORDINARY_VALUE'


def exercise():
    root=ET.parse(CASE/'model.xml').getroot();require(root.find('school').get('address'),'Use an actual modeled field')
    general={'protected':True,'profile':'worksheet-school-contact','defaultState':'LOCKED','supportedRevealModes':['REQUEST_ONCE','SHORT_SESSION']}
    instance={'state':'REVEALED','mode':'SHORT_SESSION','expiresAt':130};effective=metadata(general,instance)
    checks=[];rejected=[]
    def record(name,ok):require(ok,name);checks.append(name)
    record('sparse-merge-retains-general-profile',effective['profile']==general['profile']and effective['supportedRevealModes']==general['supportedRevealModes'])
    record('ordinary-instance-inherits-locked',presentation(True,False,metadata(general,{}),False,101)=='LOCKED_OMIT_ORDINARY_VALUE')
    record('notloaded-remains-distinct',presentation(False,False,effective,True,101)=='NOT_LOADED')
    record('loaded-null-remains-distinct',presentation(True,True,effective,True,101)=='NULL')
    request={'method':'POST','field':'school.address','mode':'SHORT_SESSION','purpose':'Review the synthetic School location'}
    grant={'binding':'worksheet-session-A','fields':['school.address'],'issued_at':100,'expires_at':130,'revoked':False}
    context={'actor':'worksheet-reviewer','session':'worksheet-session-A','permission_current':True,'audit_ready':True}
    original=copy.deepcopy((general,instance,request,grant,context))
    authorized=decision(request,grant,context,101)=='AUTHORIZED_REHEARSAL_ONLY'
    record('explicit-authorized-request',authorized and presentation(True,False,effective,authorized,101)=='REVEALED_METADATA_ONLY')
    record('new-context-same-trusted-session',decision(request,grant,copy.deepcopy(context),129)=='AUTHORIZED_REHEARSAL_ONLY')
    record('expiry-restores-locked',presentation(True,False,effective,False,130)=='LOCKED_OMIT_ORDINARY_VALUE')
    record('permission-required-even-with-revealed-metadata',presentation(True,False,effective,False,101)=='LOCKED_OMIT_ORDINARY_VALUE')
    def reject(name,req=None,g=None,c=None,now=101):
        args=copy.deepcopy((req or request,g or grant,c or context))
        try:decision(*args,now)
        except ValueError as error:rejected.append({'scenario':name,'diagnostic':str(error)})
        else:raise ValueError('Unsafe rehearsal accepted: '+name)
        record(name,(general,instance,request,grant,context)==original)
    reject('ordinary-get',req={**request,'method':'GET'})
    reject('blank-purpose',req={**request,'purpose':' '})
    reject('untrusted-context-override',req={**request,'context':{'permission_current':True}})
    reject('different-session',c={**context,'session':'worksheet-session-B'})
    reject('permission-revoked',c={**context,'permission_current':False})
    reject('audit-unavailable',c={**context,'audit_ready':False})
    reject('grant-revoked',g={**grant,'revoked':True})
    reject('outside-field-scope',req={**request,'field':'school.name'})
    reject('absolute-expiry',now=130)
    reject('sliding-extension-not-allowed',g={**grant,'expires_at':131})
    require(len(checks)==18 and len(rejected)==10,'Every design scenario required')
    return {'status':'PASS_WORKSHEET_ONLY','qualification':'DESIGN_ONLY','teaql_runtime_feature_verified':False,
        'execution':'Python standard-library metadata/authorization-decision rehearsal only; no TeaQL runtime,cryptography,grant store,HTTP endpoint or client plaintext',
        'profile_model':'model.xml','model_source_sha256':hashlib.sha256((CASE/'model.xml').read_bytes()).hexdigest(),
        'model_uuid':root.get('model_uuid'),'worksheet_field':'school.address','absolute_grant_seconds':30,
        'distinct_presentations':['NOT_LOADED','NULL','LOCKED_OMIT_ORDINARY_VALUE','REVEALED_METADATA_ONLY'],
        'effective_metadata':effective,'checks':checks,'rejected_inputs':rejected,
        'client_boundary':'Expiry limits future authorized disclosure;it cannot recall plaintext already received,copied or photographed.',
        'pending_implementation':['provider-backed authenticated encryption and field binding','key custody/rotation/revocation','portable metadata merge schema','grant persistence and current authorization','actual safe serialization and explicit reveal endpoint','client handling and security review','independent runtime/provider/host execution evidence']}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--report',type=Path,required=True);o=p.parse_args()
    if o.report.exists():p.error('Preserve earlier worksheet evidence')
    result=exercise();result['source_sha256']={name:hashlib.sha256((CASE/name).read_bytes()).hexdigest()for name in ['model.xml',Path(__file__).name,'protected-reveal-authority.json']}
    o.report.parent.mkdir(parents=True,exist_ok=True);o.report.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:result[k]for k in ['status','qualification','teaql_runtime_feature_verified','absolute_grant_seconds','distinct_presentations']}))


if __name__=='__main__':main()
