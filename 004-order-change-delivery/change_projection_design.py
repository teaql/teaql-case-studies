#!/usr/bin/env python3
"""In-memory design worksheet, not a TeaQL governed raw/masked stream implementation."""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET
CASE=Path(__file__).resolve().parent
POLICY={'commerce_platform':{'name':'allow'},'order_status':{'name':'allow','code':'allow'},
    'customer_order':{'commerce_platform':'ref:commerce_platform','order_status':'ref:order_status','order_number':'remove',
        'buyer_reference':'buyer','currency_code':'allow','total_minor':'allow','order_note':'remove'},
    'order_item':{'customer_order':'ref:customer_order','sku_code':'allow','product_name':'allow','quantity':'allow','unit_price_minor':'allow','line_total_minor':'allow'}}


def require(ok,message):
    if not ok:raise ValueError(message)


def fingerprint(value):return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()


class Projection:
    def __init__(self,namespace,source_rows,model_hash):
        self.namespace=namespace;self.model_hash=model_hash;self.profile='worksheet-staging-v1';self.checkpoint=0;self.rows={};self.seen={}
        # Deliberately predictable toy tokens. This is not cryptographic
        # pseudonymization,anonymization or a production mapping allocator.
        keys=sorted((r['entity'],r['id'])for r in source_rows)
        self.mapping={key:namespace+'-object-'+str(i+1)for i,key in enumerate(keys)}
        buyers=sorted({r['fields']['buyer_reference']for r in source_rows if r['entity']=='customer_order'})
        self.buyers={value:namespace+'-buyer-'+str(i+1)for i,value in enumerate(buyers)}
    def state(self):return copy.deepcopy((self.checkpoint,self.rows,self.seen,self.mapping,self.buyers))
    def project(self,event):
        require(event['model_hash']==self.model_hash and event['profile']==self.profile,'Pinned model/profile version required;rebuild rather than mix')
        require(type(event['sequence'])is int and event['sequence']>0 and event['transaction'],'Complete synthetic transaction identity required')
        projected=[]
        for row in event['rows']:
            entity=row['entity'];require(entity in POLICY and set(row)=={'entity','id','version','fields'},'Known modeled entity and exact row shape required')
            require(type(row['version'])is int and row['version']>0,'Positive source object version required')
            key=(entity,row['id']);require(key in self.mapping,'Stable source object mapping required')
            fields={}
            for name,value in row['fields'].items():
                require(name in POLICY[entity],'Unclassified field cannot be exported')
                handling=POLICY[entity][name]
                if handling=='remove':continue
                if handling.startswith('ref:'):
                    target=(handling[4:],value);require(target in self.mapping,'Mapped reference closure required');value=self.mapping[target]
                elif handling=='buyer':
                    require(value in self.buyers,'Declared stable buyer mapping required');value=self.buyers[value]
                else:require(value is None or type(value)in [str,int,bool],'Unsupported nested/derived value cannot be exported')
                fields[name]=value
            require(set(fields)=={name for name,kind in POLICY[entity].items()if kind!='remove'},'Complete declared projection required')
            projected.append({'entity':entity,'id':self.mapping[key],'version':row['version'],'fields':fields})
        return{'sequence':event['sequence'],'transaction':self.namespace+'-transaction-'+str(event['sequence']),
            'profile':self.profile,'mapping_namespace':self.namespace,'rows':projected}
    def apply(self,event):
        digest=fingerprint(event);sequence=event['sequence']
        if sequence in self.seen:
            require(self.seen[sequence]==digest,'Duplicate sequence with different content');return'duplicate'
        require(sequence==self.checkpoint+1,'Projection sequence gap or stale event')
        projected=self.project(event);staged=copy.deepcopy(self.rows)
        for row in projected['rows']:
            old=staged.get(row['id']);require(row['version']==(old['version']+1 if old else 1),'Source object version gap')
            staged[row['id']]=row
        self.rows=staged;self.checkpoint=sequence;self.seen[sequence]=digest
        return'applied'


def exercise():
    fixture=json.loads((CASE/'order-fixture.json').read_text());model=ET.parse(CASE/'model.xml').getroot()
    model_hash=hashlib.sha256((CASE/'model.xml').read_bytes()).hexdigest();rows=[{'entity':'commerce_platform','id':'fixture-platform','version':1,'fields':{'name':fixture['platform']['name']}}]
    for value in model.find('order_status').findall('_value'):
        rows.append({'entity':'order_status','id':value.get('id'),'version':1,'fields':{'name':value.get('name'),'code':value.get('code')}})
    statuses={v.get('code'):v.get('id')for v in model.find('order_status').findall('_value')}
    for index,order in enumerate(fixture['orders'],1):
        key='fixture-order-'+str(index);fields={name:order[name]for name in ['order_number','buyer_reference','currency_code','total_minor','order_note']}
        fields.update(commerce_platform='fixture-platform',order_status=statuses[order['order_status']]);rows.append({'entity':'customer_order','id':key,'version':1,'fields':fields})
        for line,item in enumerate(order['items'],1):rows.append({'entity':'order_item','id':key+'-line-'+str(line),'version':1,'fields':{'customer_order':key,**item}})
    require(len(rows)==13,'Actual complete fixture object closure required')
    first={'sequence':1,'transaction':'worksheet-source-tx-1','model_hash':model_hash,'profile':'worksheet-staging-v1','rows':rows,'audit_free_text':'worksheet-sensitive-audit-marker'}
    raw=copy.deepcopy(first);a=Projection('worksheet-target-A',rows,model_hash);b=Projection('worksheet-target-B',rows,model_hash);checks=[];rejected=[]
    def record(name,ok):require(ok,name);checks.append(name)
    record('initial-snapshot-watermark',a.apply(first)=='applied'and a.checkpoint==1 and len(a.rows)==13)
    order=next(r for r in rows if r['entity']=='customer_order');changed=copy.deepcopy(order);changed['version']=2;changed['fields']['order_note']='worksheet-sensitive-tail-marker'
    tail={**copy.deepcopy(first),'sequence':2,'transaction':'worksheet-source-tx-2','rows':[changed]}
    record('tail-after-watermark',a.apply(tail)=='applied'and a.checkpoint==2 and a.rows[a.mapping[('customer_order',order['id'])]]['version']==2)
    saved=a.state();record('duplicate-idempotent',a.apply(copy.deepcopy(tail))=='duplicate'and a.state()==saved)
    restored=Projection('worksheet-target-A',rows,model_hash)
    restored.mapping=json.loads(json.dumps([{'entity':k[0],'source':k[1],'target':v}for k,v in a.mapping.items()]))
    restored.mapping={(v['entity'],v['source']):v['target']for v in restored.mapping}
    restored.buyers=dict(a.buyers);restored.apply(first);restored.apply(tail)
    record('mapping-survives-worksheet-reconstruction',restored.rows==a.rows)
    projected=list(a.rows.values());orders=[r for r in projected if r['entity']=='customer_order'];items=[r for r in projected if r['entity']=='order_item']
    record('repeat-buyers-and-reference-closure',len({r['fields']['buyer_reference']for r in orders})==1
        and all(r['fields']['customer_order']in a.rows for r in items)
        and all(r['fields']['commerce_platform']in a.rows and r['fields']['order_status']in a.rows for r in orders))
    b.apply(first);b.apply(tail);record('target-namespaces-isolated',set(a.rows).isdisjoint(b.rows)and a.checkpoint==b.checkpoint==2)
    encoded=json.dumps(a.project(tail));record('removed-values-never-in-projection',all(marker not in encoded for marker in ['BUYER-A','worksheet-sensitive','ORD-2026','audit_free_text','order_note']))
    def reject(name,event):
        before=a.state()
        try:a.apply(event)
        except ValueError as error:rejected.append({'scenario':name,'diagnostic':str(error)})
        else:raise ValueError('Invalid projection accepted: '+name)
        record(name,a.state()==before)
    def next_event():
        row=copy.deepcopy(changed);row['version']=3
        return{**copy.deepcopy(tail),'sequence':3,'transaction':'worksheet-source-tx-3','rows':[row]}
    wrong=copy.deepcopy(tail);wrong['rows'][0]['fields']['total_minor']=99;reject('same-sequence-different-content',wrong)
    wrong=next_event();wrong['sequence']=4;reject('source-sequence-gap',wrong)
    wrong=next_event();wrong['profile']='worksheet-staging-v2';reject('policy-version-mix',wrong)
    wrong=next_event();wrong['model_hash']='0'*64;reject('model-version-mix',wrong)
    for name,key,value in [('unclassified-field','new_field','worksheet-sensitive-unknown'),('credential-field','password','worksheet-sensitive-credential'),
        ('nested-value','total_minor',{'raw':'worksheet-sensitive-nested'}),('broken-reference','commerce_platform','missing-platform')]:
        wrong=next_event();wrong['rows'][0]['fields'][key]=value;reject(name,wrong)
    wrong=next_event();wrong['rows'][0]['version']=4;reject('source-object-version-gap',wrong)
    wrong=next_event();bad=copy.deepcopy(wrong['rows'][0]);bad['id']='missing-object';wrong['rows'].append(bad);reject('transaction-projection-no-partial-apply',wrong)
    record('independent-target-progress',b.apply(next_event())=='applied'and b.checkpoint==3 and a.checkpoint==2)
    record('original-fact-and-fixture-unchanged',first==raw and json.loads((CASE/'order-fixture.json').read_text())==fixture)
    require(len(checks)==19 and len(rejected)==10,'Every projection worksheet scenario required')
    return{'status':'PASS_WORKSHEET_ONLY','qualification':'DESIGN_ONLY','teaql_runtime_feature_verified':False,
        'profile_model':'model.xml','model_source_sha256':model_hash,'execution':'Python standard-library in-memory synthetic fact projection only;no TeaQL stream,Outbox,Inbox,broker,provider,network or persistent mapping/worker',
        'source_object_rows':13,'source_order_rows':3,'source_item_rows':6,'snapshot_watermark':1,'first_tail_sequence':2,
        'target_checkpoints':{'worksheet-target-A':a.checkpoint,'worksheet-target-B':b.checkpoint},'repeat_buyer_tokens':1,
        'checks':checks,'rejected_inputs':rejected,'toy_mapping_warning':'Predictable toy tokens are not cryptographic pseudonymization or anonymization;mapping data never belongs in low-trust consumer output.',
        'pending_implementation':['trusted export authorization and revocation','committed source capture and raw/masked channel isolation','durable Inbox/checkpoint/transaction grouping','production mapping/key persistence and rotation','bounded consistent snapshot plus tail','safe retry/dead-letter/errors/artifacts','independent runtime/provider/format/host and security evidence']}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--report',type=Path,required=True);o=p.parse_args()
    if o.report.exists():p.error('Preserve previous worksheet evidence')
    result=exercise();result['source_sha256']={n:hashlib.sha256((CASE/n).read_bytes()).hexdigest()for n in ['model.xml','order-fixture.json',Path(__file__).name,'change-projection-authority.json']}
    o.report.parent.mkdir(parents=True,exist_ok=True);o.report.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:result[k]for k in ['status','qualification','source_object_rows','snapshot_watermark','target_checkpoints']}))


if __name__=='__main__':main()
