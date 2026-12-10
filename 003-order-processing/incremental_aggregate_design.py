#!/usr/bin/env python3
"""In-memory design worksheet, not a TeaQL incremental aggregation implementation."""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET
CASE=Path(__file__).resolve().parent


def require(ok,message):
    if not ok:raise ValueError(message)


def digest(value):return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()


class Worksheet:
    def __init__(self,rows,definition='worksheet-v1'):
        self.definition=definition
        self.rows=copy.deepcopy(rows)
        self.cells=self.recompute()
        self.seen={}
    def recompute(self):
        cells={}
        for row in self.rows.values():
            key=str(row['status_id']);cells[key]=cells.get(key,0)+row['total_minor']
        return cells
    def state(self):return copy.deepcopy((self.rows,self.cells,self.seen))
    def apply(self,event):
        fingerprint=digest(event);change=event['change_set_id']
        if change in self.seen:
            require(self.seen[change]==fingerprint,'Same change identity with different content')
            return 'duplicate'
        key=event['source_key'];current=self.rows[key];after=event['after']
        require(after['version']==current['version']+1,'Gap or stale source version')
        require(event['before']==current,'Before contribution mismatch')
        require(type(after['total_minor']) is int and after['total_minor']>=0,'Integer nonnegative minor units required')
        require(type(after['status_id']) is int and after['status_id']>0,'Stable dimension object identity required')
        # Stage all in-memory changes together. This does not implement a durable
        # transaction, Inbox, worker, delivery path or materialized database.
        cells=copy.deepcopy(self.cells);old=str(current['status_id']);new=str(after['status_id'])
        cells[old]=cells.get(old,0)-current['total_minor'];cells[new]=cells.get(new,0)+after['total_minor']
        rows=copy.deepcopy(self.rows);rows[key]=copy.deepcopy(after)
        expected={}
        for value in rows.values():
            cell=str(value['status_id']);expected[cell]=expected.get(cell,0)+value['total_minor']
        require({k:v for k,v in cells.items()if v!=0}=={k:v for k,v in expected.items()if v!=0},'Incremental cells differ from complete recomputation')
        self.rows,self.cells=rows,cells;self.seen[change]=fingerprint
        return 'applied'


def exercise():
    fixture=json.loads((CASE/'fixture.json').read_text());root=ET.parse(CASE/'model.xml').getroot()
    constants={v.get('code'):int(v.get('id'))for v in root.find('order_status').findall('_value')}
    require(constants['DRAFT']==1001 and constants['CONFIRMED']==1002,'Actual model status object IDs required')
    require(len(fixture['orders'])==3,'Original three-Order fixture required')
    rows={}
    for i,order in enumerate(fixture['orders'],1):
        require(len(order['items'])==2 and sum(line['quantity']*line['unit_price_minor']for line in order['items'])==order['total_minor']==3850,'Original complete fixture arithmetic required')
        # These worksheet source keys are synthetic stable identities, not claimed
        # TeaQL database IDs or mutable Order display numbers.
        rows['fixture-order-'+str(i)]={'version':1,'status_id':constants[order['order_status']],'total_minor':order['total_minor']}
    w=Worksheet(rows);checks=[]
    def record(name,ok):require(ok,name);checks.append(name)
    record('bootstrap-recompute',w.cells=={'1001':11550})
    edited=copy.deepcopy(fixture['orders'][0])
    notebook=next(line for line in edited['items']if line['sku_code']=='SKU-NOTEBOOK')
    notebook['quantity']+=1
    notebook['line_total_minor']=notebook['quantity']*notebook['unit_price_minor']
    edited['total_minor']=sum(line['line_total_minor']for line in edited['items'])
    require(edited['total_minor']==5100,'Actual local notebook arithmetic required')
    first='fixture-order-1';before=copy.deepcopy(w.rows[first]);after={**before,'version':2,'total_minor':edited['total_minor']}
    event={'change_set_id':'worksheet-change-1','source_key':first,'before':before,'after':after}
    record('correct-notebook-contribution',w.apply(event)=='applied' and w.cells=={'1001':12800})
    baseline=w.state();record('duplicate-event',w.apply(event)=='duplicate' and w.state()==baseline)
    # Two transport routes supply the same logical contribution change. Route
    # identity is not an extra source contribution or part of the change digest.
    route_results=[w.apply(copy.deepcopy(event))for _ in ['status-route','platform-route']]
    record('two-routes-one-contribution',route_results==['duplicate','duplicate'] and w.state()==baseline)
    rejected=[]
    def reject(name,invalid):
        original=w.state()
        try:w.apply(invalid)
        except ValueError as error:rejected.append({'scenario':name,'diagnostic':str(error)})
        else:raise ValueError('Invalid design input accepted: '+name)
        record(name,w.state()==original)
    current=copy.deepcopy(w.rows[first])
    reject('future-version-gap',{'change_set_id':'worksheet-gap','source_key':first,'before':current,'after':{**current,'version':4}})
    wrong=copy.deepcopy(event);wrong['after']['total_minor']=5200;reject('same-id-different-bytes',wrong)
    reject('before-value-mismatch',{'change_set_id':'worksheet-wrong-before','source_key':first,'before':before,'after':{**current,'version':3}})
    reject('floating-point-money',{'change_set_id':'worksheet-float','source_key':first,'before':current,'after':{**current,'version':3,'total_minor':5100.0}})
    moved={**current,'version':3,'status_id':constants['CONFIRMED']}
    record('move-between-object-cells',w.apply({'change_set_id':'worksheet-change-2','source_key':first,'before':current,'after':moved})=='applied' and w.cells=={'1001':7700,'1002':5100})
    renamed=copy.deepcopy(root)
    confirmed=next(value for value in renamed.find('order_status').findall('_value')if value.get('code')=='CONFIRMED')
    confirmed.set('name','Reviewed and accepted')
    renamed_ids={value.get('code'):int(value.get('id'))for value in renamed.find('order_status').findall('_value')}
    record('object-identity-survives-label-change',confirmed.get('name')!='Confirmed'
        and renamed_ids==constants and w.cells[str(renamed_ids['CONFIRMED'])]==5100 and 'Confirmed'not in w.cells)
    rebuilt=Worksheet(w.rows,definition='worksheet-v2')
    record('isolated-definition-recompute',rebuilt.definition!=w.definition and rebuilt.cells==w.cells)
    record('source-fixture-unchanged',json.loads((CASE/'fixture.json').read_text())==fixture)
    require(len(checks)==12 and len(rejected)==4,'All design worksheet cases must execute')
    return {'status':'PASS_WORKSHEET_ONLY','qualification':'DESIGN_ONLY','teaql_runtime_feature_verified':False,
        'execution':'Python standard-library in-memory arithmetic; no TeaQL package, provider, network, worker or durable state',
        'definition_versions':['worksheet-v1','worksheet-v2'],'synthetic_source_keys':True,
        'initial_total_minor':11550,'updated_total_minor':12800,'updated_order_minor':5100,
        'final_cells_by_model_object_id':w.cells,'checks':checks,'rejected_inputs':rejected,
        'contribution_identity':['definition version','stable source object key','target object cell'],
        'pending_implementation':['durable Inbox and cell update in one transaction','committed change ingestion and relation routing','snapshot watermark and tail catch-up','calendar and definition migration','crash/retry/gap recovery','independent persistent rebuild reconciliation','performance and runtime/provider qualification']}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--report',type=Path,required=True);o=p.parse_args()
    if o.report.exists():p.error('Preserve previous worksheet evidence')
    result=exercise();result['source_sha256']={n:hashlib.sha256((CASE/n).read_bytes()).hexdigest()for n in ['model.xml','fixture.json',Path(__file__).name]}
    o.report.parent.mkdir(parents=True,exist_ok=True);o.report.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:result[k]for k in ['status','qualification','initial_total_minor','updated_total_minor','final_cells_by_model_object_id']}))


if __name__=='__main__':main()
