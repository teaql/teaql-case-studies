"""Independent private-DB verifier; never emits credentials or business payloads."""
from pathlib import Path
import argparse,hashlib,json,re,sqlite3,time

def require(ok,label):
    if not ok:raise ValueError(label)

def unique(pairs):
    result={}
    for k,v in pairs:
        require(k not in result,'Duplicate persisted JSON key')
        result[k]=v
    return result

def load(path):return json.loads(path.read_text(),object_pairs_hook=unique)

def parse(value):return json.loads(value,object_pairs_hook=unique)

# Every column, SQL type, nullability and primary-key position is independent
# of captured observations and covers the complete original Order model.
COMMON=[('id','INTEGER',1,1)]
TIMES=[('create_time','TIMESTAMP',1,0),('update_time','TIMESTAMP',1,0)]
VERSION=[('version','INTEGER',1,0)]
def cols(*names,typ='VARCHAR(100)',nullable=False):return [(n,typ,0 if nullable else 1,0) for n in names]
SCHEMA={
 'commerce_platform_data':COMMON+cols('name')+TIMES+VERSION,
 'customer_order_data':COMMON+cols('order_number','buyer_reference','currency_code')+cols('total_minor',typ='INTEGER')+cols('order_note',nullable=True)+TIMES+VERSION+cols('commerce_platform','order_status',typ='INTEGER'),
 'order_item_data':COMMON+cols('sku_code','product_name')+cols('quantity','unit_price_minor','line_total_minor',typ='INTEGER')+TIMES+VERSION+cols('customer_order',typ='INTEGER'),
 'order_status_data':COMMON+cols('name','code')+cols('display_order',typ='DECIMAL_TEXT(19,7)')+VERSION+cols('commerce_platform',typ='INTEGER'),
 'teaql_id_space':[('type_name','VARCHAR(100)',0,1),('current_level','BIGINT',1,0)],
 'document_permissions':[('subject','TEXT',1,1),('root_id','INTEGER',1,2),('buyer_reference','TEXT',1,0),('allowed','INTEGER',1,0)],
 'document_commands':[('subject','TEXT',1,1),('root_id','INTEGER',1,2),('business_id','TEXT',1,3),('command_id','TEXT',1,4),('request_json','TEXT',1,0),('result_json','TEXT',1,0),('audit_reason','TEXT',1,0),('committed_at','INTEGER',1,0)],
}
STAGES={'initial':(1,3850,2,2500,1,1,[]),'updated':(2,6350,4,5000,2,1,['edit-quantity-1']),'removed':(3,5000,4,5000,2,-2,['edit-quantity-1','remove-pen']),'noop':(3,5000,4,5000,2,-2,['edit-quantity-1','remove-pen','noop-command']),'final':(3,5000,4,5000,2,-2,['edit-quantity-1','remove-pen','noop-command'])}
COMMANDS={'edit-quantity-1':('quantity-request.json','accepted.json',1,2),'remove-pen':('remove-request.json','removed.json',2,3),'noop-command':('noop-request.json','noop-result.json',3,3)}

STAGES.update({
 'audit-committed':(2,6350,4,5000,2,1,['audit-failed-after-commit']),
 'drop-committed':(3,7600,5,6250,3,1,['audit-failed-after-commit','lost-response']),
 'recovery-final':(4,8850,6,7500,4,1,['audit-failed-after-commit','lost-response','concurrent-same-command']),
})
COMMANDS.update({
 'audit-failed-after-commit':('audit-request.json','audit-reconciled.json',1,2),
 'lost-response':('drop-request.json','drop-reconciled.json',2,3),
 'concurrent-same-command':('race-request.json','race-0.json',3,4),
})
RESULTS={'edit-quantity-1':(6350,4,5000,2),'remove-pen':(5000,4,5000,1),'noop-command':(5000,4,5000,1),'audit-failed-after-commit':(6350,4,5000,2),'lost-response':(7600,5,6250,2),'concurrent-same-command':(8850,6,7500,2)}

def read(path):
    with sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True) as c:
        c.row_factory=sqlite3.Row
        names=[r[0] for r in c.execute("SELECT name FROM sqlite_schema WHERE type='table' ORDER BY name")]
        require(names==sorted(SCHEMA),'Unexpected table set; refuse to read unknown payload')
        result={}
        for table,columns in SCHEMA.items():
            schema=[(r['name'],r['type'],r['notnull'],r['pk']) for r in c.execute('PRAGMA table_info("'+table+'")')]
            require(schema==columns,'Schema differs: '+table)
            require(all(r['dflt_value'] is None for r in c.execute('PRAGMA table_info(\"'+table+'\")')),'Unexpected SQL default')
            rows=[dict(r) for r in c.execute('SELECT * FROM "'+table+'" ORDER BY 1,2')]
            for row in rows:
                for name,typ,nonnull,_ in columns:
                    value=row[name];expected=int if typ in ('INTEGER','BIGINT','TIMESTAMP') else str
                    require((value is None and not nonnull) or type(value) is expected,'Storage class differs: '+table+'.'+name)
            result[table]=rows
        require(c.execute('PRAGMA quick_check').fetchone()[0]=='ok','SQLite physical check failed')
        require(not c.execute('PRAGMA foreign_key_check').fetchall(),'Foreign-key violation')
        return result

def fixture(rows,stage,baseline):
    version,total,quantity,line_total,line_version,removed_version,command_ids=STAGES[stage]
    for table in ['commerce_platform_data','customer_order_data','order_item_data']:
        expected_count={'commerce_platform_data':1,'customer_order_data':3,'order_item_data':6}[table]
        require(len(rows[table])==expected_count,'Physical fixture row count differs: '+table)
        for row in rows[table]:
            idx=row['id'];created=row['create_time'];updated=row['update_time']
            require(type(idx) is int and idx>0,'Nonpositive fixture identity')
            require(1767225600000<=created<=updated<=int(time.time()*1000)+60000,'Invalid fixture timestamp')
            if baseline is None:require(created==updated,'Seed timestamp pair differs')
            else:
                old=next((r for r in baseline[table] if r['id']==idx),None);require(old is not None,'Unexpected entity identity')
                require(created==old['create_time'],'Creation timestamp changed')
            if table=='commerce_platform_data':expected={'id':1,'name':'Example Order Platform','version':1}
            elif table=='customer_order_data':
                expected={'id':idx,'order_number':f'ORD-2026-{1000+idx}','buyer_reference':'BUYER-A','currency_code':'USD','total_minor':total if idx==1 else 3850,'order_note':['Leave at reception',None,''][idx-1] if idx in [1,2,3] else 'INVALID','version':version if idx==1 else 1,'commerce_platform':1,'order_status':1001}
            else:
                notebook=idx%2==1
                expected={'id':idx,'sku_code':'SKU-NOTEBOOK' if notebook else 'SKU-PEN','product_name':'Notebook' if notebook else 'Pen','quantity':quantity if idx==1 else 2 if notebook else 3,'unit_price_minor':1250 if notebook else 450,'line_total_minor':line_total if idx==1 else 2500 if notebook else 1350,'version':line_version if idx==1 else removed_version if idx==2 else 1,'customer_order':(idx+1)//2}
            actual={k:v for k,v in row.items() if k not in ('create_time','update_time')}
            require(actual==expected,'Complete business scalar differs: '+table)
            if baseline is not None:
                old=next(r for r in baseline[table] if r['id']==idx)
                changed=(table=='customer_order_data' and idx==1 and version>1) or (table=='order_item_data' and idx==1 and line_version>1)
                require(updated>old['update_time'] if changed else updated==old['update_time'],'Mutation timestamp differs: '+table)
    require([r['id'] for r in rows['customer_order_data']]==[1,2,3],'Order identity set differs')
    require([r['id'] for r in rows['order_item_data']]==list(range(1,7)),'Line identity set differs')
    expected_status=[dict(id=1001+i,name=name,code=name.upper(),display_order=str(i+1),version=1,commerce_platform=1) for i,name in enumerate(['Draft','Confirmed','Cancelled'])]
    require(rows['order_status_data']==expected_status,'Complete status constants differ')
    require(rows['teaql_id_space']==[dict(type_name=n,current_level=v) for n,v in [('commerce_platform',1),('customer_order',3),('order_item',6),('order_status',1003)]],'ID-space floor differs')
    require(rows['document_permissions']==[dict(subject='fixture-alice',root_id=1,buyer_reference='BUYER-A',allowed=1),dict(subject='fixture-bob',root_id=1,buyer_reference='BUYER-B',allowed=1)],'Current permission fixture differs')
    require(sorted(r['command_id'] for r in rows['document_commands'])==sorted(command_ids),'Command set differs')

def verify(path,stage,private):
    baseline=read(private/'initial.sqlite');fixture(baseline,'initial',None)
    rows=read(path);fixture(rows,stage,baseline)
    for row in rows['document_commands']:
        request_name,result_name,previous,next_revision=COMMANDS[row['command_id']]
        require((row['subject'],row['root_id'],row['business_id'],row['audit_reason'])==('fixture-alice',1,'ORD-2026-1001','Apply or confirm an authorized Order document command'),'Command authority/audit scope differs')
        require(baseline['customer_order_data'][0]['create_time']<=row['committed_at']<=int(time.time()*1000)+60000,'Command timestamp differs')
        expected_request=load(private/request_name);expected_request.pop('commandId')
        actual_request=parse(row['request_json']);actual_result=parse(row['result_json']);expected_result=load(private/result_name)
        require(actual_request==expected_request and actual_result==expected_result,'Persisted command payload/result differs')
        require(set(actual_request)=={'businessId','documentToken','body'} and set(actual_result)=={'businessId','documentToken','body','previousRevision','newRevision'},'Journal envelope differs')
        require(actual_result['previousRevision']==str(previous) and actual_result['newRevision']==str(next_revision),'Persisted revision pair differs')
        total,quantity,line_total,line_count=RESULTS[row['command_id']]
        body=actual_result['body']
        require({k:v for k,v in body.items() if k!='lines'}==dict(orderNumber='ORD-2026-1001',currencyCode='USD',totalMinor=str(total),orderNote='Leave at reception',removedRowKeys=[]),'Complete accepted root projection differs')
        require(len(body['lines'])==line_count,'Accepted visible child count differs')
        row_keys=[]
        for i,line in enumerate(body['lines']):
            require({k:v for k,v in line.items() if k!='rowKey'}==dict(skuCode='SKU-NOTEBOOK' if i==0 else 'SKU-PEN',productName='Notebook' if i==0 else 'Pen',quantity=str(quantity) if i==0 else '3',unitPriceMinor='1250' if i==0 else '450',lineTotalMinor=str(line_total) if i==0 else '1350'),'Complete accepted child projection differs')
            require(re.fullmatch(r'item-[0-9a-f]{32}',line['rowKey']) is not None,'Opaque child row key differs')
            row_keys.append(line['rowKey'])
        require(len(set(row_keys))==line_count,'Duplicate accepted row key')
        for document in [actual_request,actual_result]:
            token=document['documentToken'];require(isinstance(token,str) and re.fullmatch(r'tqd1\.v1\.[A-Za-z0-9_-]{30,}',token) is not None,'Persisted credential framing differs')
            body=document['body'];require(set(body)=={'orderNumber','currencyCode','totalMinor','orderNote','lines','removedRowKeys'},'Body field set differs')
            require(all(set(line)=={'rowKey','skuCode','productName','quantity','unitPriceMinor','lineTotalMinor'} for line in body['lines']),'Line field set differs')
    return {'status':'PASS','stage':stage,'databaseSha256':hashlib.sha256(path.read_bytes()).hexdigest(),'tables':len(SCHEMA),'columns':sum(len(c) for c in SCHEMA.values()),'physicalBusinessRows':sum(len(rows[t]) for t in ['commerce_platform_data','customer_order_data','order_item_data','order_status_data']),'journalRows':len(rows['document_commands']),'privacy':'No credential, raw journal, key or business payload emitted'}

if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--database',type=Path,required=True);a.add_argument('--private',type=Path,required=True);a.add_argument('--stage',choices=STAGES,required=True);args=a.parse_args()
    try:print(json.dumps(verify(args.database,args.stage,args.private),sort_keys=True))
    except Exception as e:
        # Deliberately omit exception text: malformed private input can carry secrets.
        print(json.dumps({'status':'FAIL','stage':args.stage,'errorType':type(e).__name__,'privacy':'Private payload withheld'}));raise SystemExit(1)
