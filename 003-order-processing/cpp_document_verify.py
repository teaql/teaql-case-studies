from pathlib import Path
import hashlib,json,os,re,sqlite3,subprocess,time
from argparse import ArgumentParser
parser=ArgumentParser(description="Run a private local Order document scenario; outputs never include credentials")
parser.add_argument('--binary',type=Path,required=True)
parser.add_argument('--private-root',type=Path,required=True)
parser.add_argument('--output',type=Path,required=True)
parser.add_argument('--scenario',choices=['business','boundaries','recovery'],required=True)
args=parser.parse_args()
source=Path(__file__).resolve().parent
binary=args.binary.resolve();private_root=args.private_root.resolve();output_root=args.output.resolve()
private_root.mkdir(mode=0o700,parents=True,exist_ok=True);require_private_mode=private_root.stat().st_mode & 0o777
if require_private_mode!=0o700:raise SystemExit('Private root must have mode 0700')
output_root.mkdir(parents=True,exist_ok=True)
private=private_root/args.scenario;private.mkdir(mode=0o700)
out=output_root/args.scenario;out.mkdir()
database=private/'business.sqlite';commands=[]
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
receipt={'status':'RUNNING','scope':'Full original Order model; application-owned typed generated-Q/audited-save document service over public reference/document SPI','sourceHashes':{n:sha(source/n) for n in ['main.cpp','document_support.hpp','document_service.hpp','strict_json.hpp']},'binarySha256':sha(binary),'privateDirectory':str(private),'commands':commands}
def save():(out/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
def require(ok,label):
 if not ok:raise ValueError(label)
def write(name,data):
 p=private/name;fd=os.open(p,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
 with os.fdopen(fd,'w') as f:json.dump(data,f,ensure_ascii=False)
 return p
def load(name):return json.loads((private/name).read_text())
def safe_wire(name):
 data=load(name);token=data.pop('documentToken');data['credentialSummary']={'bytes':len(token.encode()),'sha256':hashlib.sha256(token.encode()).hexdigest(),'keyId':token.split('.')[1]};return data
def capture(label):
 with sqlite3.connect(database.resolve().as_uri()+'?mode=ro',uri=True) as c:
  c.row_factory=sqlite3.Row;names=[r[0] for r in c.execute("SELECT name FROM sqlite_schema WHERE type='table' ORDER BY name")]
  require(names==['commerce_platform_data','customer_order_data','document_commands','document_permissions','order_item_data','order_status_data','teaql_id_space'],'Unexpected data table before sanitized capture')
  data={'databaseSha256':sha(database),'tables':{}}
  for name in names:
   rows=[dict(r) for r in c.execute('SELECT * FROM "'+name+'" ORDER BY 1,2')]
   if name=='document_commands':
    for row in rows:
     for field in ['request_json','result_json']:
      raw=row.pop(field);parsed=json.loads(raw);token=parsed.pop('documentToken');row[field+'Summary']={'sha256':hashlib.sha256(raw.encode()).hexdigest(),'bytes':len(raw.encode()),'credentialSha256':hashlib.sha256(token.encode()).hexdigest(),'credentialBytes':len(token.encode()),'keyId':token.split('.')[1],'publicFixtureProjection':parsed}
   data['tables'][name]={'schema':[dict(r) for r in c.execute('PRAGMA table_info("'+name+'")')],'rows':rows}
 fd=os.open(private/(label+'.sqlite'),os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
 with os.fdopen(fd,'wb') as f:f.write(database.read_bytes())
 (out/(label+'-sanitized-sql.json')).write_text(json.dumps(data,indent=2)+'\n');return data

def run(label,mode,input_value=None,output_name=None,expected_code=0,marker=None,actor=None,root=None,control=None,keyset=None,environment=None):
 args=[str(binary),mode,str(database),str(private)]
 if mode in ['permission','keygen']:args+=[input_value]
 elif mode in ['open','accept']:
  args+=[str(input_value),str(private/output_name)]
  options=[actor,root,control,keyset,environment];defaults=['fixture-alice','1','300' if mode=='open' else 'none','v1','fixture']
  last=max((i for i,v in enumerate(options) if v is not None),default=-1)
  args +=[str(options[i] if options[i] is not None else defaults[i]) for i in range(last+1)]
 try:
  p=subprocess.run(args,cwd=private,env=dict(os.environ,TEAQL_LOG_FORMAT='json',TEAQL_LOG_ENDPOINT=str(private/'runtime.log')),text=True,capture_output=True,timeout=120)
 except subprocess.TimeoutExpired as error:
  for channel,body in [('stdout',error.stdout),('stderr',error.stderr)]:
   fd=os.open(private/(label+'.timeout.'+channel),os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
   with os.fdopen(fd,'wb') as f:f.write(body if isinstance(body,bytes) else (body or '').encode())
  commands.append({'label':label,'args':args,'exitCode':None,'timedOutSeconds':120,'subprocessRunKilledAndReapedChild':True});save();raise
 # First persist full streams privately. Public copies are released only after checking.
 for channel,body in [('stdout',p.stdout),('stderr',p.stderr)]:
  fd=os.open(private/(label+'.'+channel),os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
  with os.fdopen(fd,'w') as f:f.write(body)
  require(not re.search(r'tqd1\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]{30,}',body),'Credential detected in process stream; retain it privately and fix logging')
  (out/(label+'.'+channel)).write_text(body)
 commands.append({'label':label,'args':args,'exitCode':p.returncode,'expectedExitCode':expected_code,'stdoutSha256':hashlib.sha256(p.stdout.encode()).hexdigest(),'stderrSha256':hashlib.sha256(p.stderr.encode()).hexdigest()});save()
 require(p.returncode==expected_code,'Actual native status differs: '+label)
 if marker:require(marker in p.stdout,'Actual native outcome differs: '+label)
 print(label,'PASS',flush=True);return p

def business():
    save()
    try:
     run('init','init',marker='DOCUMENT_FIXTURE_INITIALIZED');initial=capture('initial')
     run('open','open','ORD-2026-1001','opened.json',marker='OPEN_SUCCESS');doc=load('opened.json');require(doc['body']['totalMinor']=='3850' and len(doc['body']['lines'])==2,'Initial complete projection differs');(out/'open-sanitized.json').write_text(json.dumps(safe_wire('opened.json'),indent=2)+'\n')
     request={**doc,'commandId':'edit-quantity-1'};request['body']['lines'][0]['quantity']='4';request_file=write('quantity-request.json',request)
     run('update','accept',request_file,'accepted.json',marker='ACCEPT_SUCCESS revision=2');accepted=load('accepted.json');require(accepted['newRevision']=='2' and accepted['body']['totalMinor']=='6350' and accepted['body']['lines'][0]['quantity']=='4','Actual quantity update or arithmetic differs');state=capture('updated');before=sha(database)
     run('replay','accept',request_file,'replayed.json',marker='REPLAY_SUCCESS revision=2');require(load('replayed.json')==accepted and sha(database)==before,'Exact command replay changed response or DB bytes')
     stale=json.loads(json.dumps(request));stale['commandId']='stale-command';stale['body']['lines'][0]['quantity']='5';stale_file=write('stale-request.json',stale)
     run('stale','accept',stale_file,'stale-output.json',expected_code=2,marker='DOCUMENT_REVISION_CONFLICT');require(sha(database)==before,'Rejected stale edit changed DB')
     run('fresh-open','open','ORD-2026-1001','fresh.json',marker='OPEN_SUCCESS');fresh=load('fresh.json')
     readonly=json.loads(json.dumps(fresh));readonly['commandId']='readonly-change';readonly['body']['currencyCode']='EUR';readonly_file=write('readonly-request.json',readonly)
     run('readonly','accept',readonly_file,'readonly-output.json',expected_code=2,marker='DOCUMENT_PROJECTION_VIOLATION');require(sha(database)==before,'Projection rejection changed DB')
     rollback=json.loads(json.dumps(fresh));rollback['commandId']='rollback-command';rollback['body']['lines'][0]['quantity']='5';rollback_file=write('rollback-request.json',rollback)
     run('rollback','accept',rollback_file,'rollback-output.json',expected_code=2,marker='DOCUMENT_VALIDATION_FAILED',control='rollback');require(sha(database)==before,'Forced post-journal rollback changed database bytes')
     remove=json.loads(json.dumps(fresh));remove['commandId']='remove-pen';remove['body']['removedRowKeys']=[remove['body']['lines'][1]['rowKey']];remove['body']['lines']=remove['body']['lines'][:1];remove_file=write('remove-request.json',remove)
     run('remove','accept',remove_file,'removed.json',marker='ACCEPT_SUCCESS revision=3');removed=load('removed.json');require(removed['body']['totalMinor']=='5000' and len(removed['body']['lines'])==1,'Explicit removal result differs');capture('removed');before=sha(database)
     run('remove-replay','accept',remove_file,'removed-replay.json',marker='REPLAY_SUCCESS revision=3');require(load('removed-replay.json')==removed and sha(database)==before,'Removed-child command replay differs')
     run('noop-open','open','ORD-2026-1001','noop-open.json',marker='OPEN_SUCCESS');noop={**load('noop-open.json'),'commandId':'noop-command'};noop_file=write('noop-request.json',noop)
     run('noop','accept',noop_file,'noop-result.json',marker='ACCEPT_SUCCESS revision=3');require(load('noop-result.json')['newRevision']=='3','No-op advanced business version');capture('noop')
     run('revoke','permission','deny',marker='DOCUMENT_PERMISSION_UPDATED');before=sha(database)
     run('revoked-replay','accept',remove_file,'denied-output.json',expected_code=2,marker='ROUND_TRIP_REFERENCE_AUTHORIZATION_REQUIRED');require(sha(database)==before,'Revoked replay changed data')
     run('restore','permission','allow',marker='DOCUMENT_PERMISSION_UPDATED')
     receipt.update(status='PASS',nativeCommands=len(commands),scenario='initial/open/quantity/replay/stale/readonly/post-journal rollback/remove/replay/no-op/revoke/restore',finalDatabaseSha256=sha(database));capture('final');save();print('FULL_ORDER_DOCUMENT_INITIAL_WORKFLOW_PASS; INDEPENDENT_REDACTED_SQL_AND_BOUNDARY_CONTROLS_STILL_REQUIRED')
    except Exception as error:receipt.update(status='FAIL',error=str(error));save();raise

def boundaries():
    save()
    try:
     run('init','init',marker='DOCUMENT_FIXTURE_INITIALIZED')
     run('open','open','ORD-2026-1001','opened.json',marker='OPEN_SUCCESS')
     original=load('opened.json');before=sha(database)
     def reject(label,mutate=lambda d:None,marker='DOCUMENT_PROJECTION_VIOLATION',**options):
      data=json.loads(json.dumps(original));data['commandId']='reject-'+label;mutate(data)
      f=write(label+'-request.json',data);run(label,'accept',f,label+'-result.json',expected_code=2,marker=marker,**options)
      require(sha(database)==before,'Rejected '+label+' changed database bytes')
     reject('wrong-actor',marker='ROUND_TRIP_REFERENCE_SCOPE_MISMATCH',actor='fixture-bob')
     reject('wrong-root',marker='ROUND_TRIP_REFERENCE_SCOPE_MISMATCH',root='2')
     reject('wrong-environment',marker='ROUND_TRIP_REFERENCE_INVALID',environment='other')
     reject('tampered-tag',lambda d:d.update(documentToken=d['documentToken'][:-5]+('A' if d['documentToken'][-5]!='A' else 'B')+d['documentToken'][-4:]),marker='ROUND_TRIP_REFERENCE_INVALID')
     reject('unknown-key',lambda d:d['body'].update(unknown='x'))
     reject('missing-key',lambda d:d['body'].pop('orderNote'))
     reject('readonly-root',lambda d:d['body'].update(totalMinor='1'))
     reject('readonly-line',lambda d:d['body']['lines'][0].update(skuCode='OTHER'))
     reject('implicit-removal',lambda d:d['body']['lines'].pop())
     reject('unknown-row-key',lambda d:d['body']['lines'][0].update(rowKey='forged'))
     reject('reordered-rows',lambda d:d['body']['lines'].reverse())
     reject('duplicate-row',lambda d:d['body']['lines'].__setitem__(1,d['body']['lines'][0]))
     reject('duplicate-removed-key',lambda d:d['body'].update(removedRowKeys=['unknown','unknown']))
     reject('unknown-removed-key',lambda d:d['body'].update(removedRowKeys=['unknown']))
     reject('unknown-business',lambda d:d.update(businessId='ORD-2026-1002'))
     for label,value in [('numeric-quantity',4),('zero-quantity','0'),('negative-quantity','-1'),('leading-zero','04'),('plus-sign','+4'),('overflow','9223372036854775808'),('multiply-overflow','9223372036854775807')]:
      reject(label,lambda d,v=value:d['body']['lines'][0].update(quantity=v),marker='DOCUMENT_VALIDATION_FAILED')
     reject('null-body',lambda d:d.update(body=None),marker='DOCUMENT_VALIDATION_FAILED')
     reject('invalid-command',lambda d:d.update(commandId='space is invalid'),marker='DOCUMENT_VALIDATION_FAILED')
     run('ttl-open','open','ORD-2026-1001','ttl.json',marker='OPEN_SUCCESS',control='1');expired={**load('ttl.json'),'commandId':'expired'};expiredfile=write('expired-request.json',expired);time.sleep(2)
     run('expired','accept',expiredfile,'expired-result.json',expected_code=2,marker='ROUND_TRIP_REFERENCE_EXPIRED');require(sha(database)==before,'Expired token changed DB')
     run('rotate-key','keygen','v2',marker='DOCUMENT_KEY_CREATED')
     retained={**original,'commandId':'retained-key-noop'};retainedfile=write('retained-key-request.json',retained)
     run('retained-key','accept',retainedfile,'retained-key-result.json',marker='ACCEPT_SUCCESS revision=1',keyset='v2+v1');require(load('retained-key-result.json')['documentToken'].split('.')[1]=='v2','Rotated signer not selected');capture('retained-key');before=sha(database)
     run('removed-key','accept',retainedfile,'removed-key-result.json',expected_code=2,marker='ROUND_TRIP_REFERENCE_INVALID',keyset='v2');require(sha(database)==before,'Removed old key command changed DB')
     # Ordinary Json parsing collapses duplicate keys: this control must fail until app boundary is strict.
     duplicated=json.dumps({**original,'commandId':'duplicate-json-key'})
     duplicated=duplicated.replace('"quantity": "2"','"quantity": "2", "quantity": "4"',1)
     require(duplicated.count('"quantity"')==3,'Duplicate fixture construction failed')
     fd=os.open(private/'duplicate-json-request.json',os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
     with os.fdopen(fd,'w') as f:f.write(duplicated)
     run('duplicate-json','accept',private/'duplicate-json-request.json','duplicate-json-result.json',expected_code=2,marker='DOCUMENT_VALIDATION_FAILED');require(sha(database)==before,'Duplicate JSON changed DB')

     for label,raw in [
      ('escaped-duplicate',json.dumps({**original,'commandId':'escaped-duplicate'}).replace('"quantity": "2"','"quantity": "2", "\\u0071uantity": "4"',1)),
      ('top-duplicate',json.dumps({**original,'commandId':'top-duplicate'})[:-1]+', "commandId":"top-duplicate"}'),
      ('malformed-json','{"broken":'),
      ('depth-limit',json.dumps({**original,'commandId':'deep','body':[[[[None]]]]}).replace('[[[[null]]]]','['*34+'null'+']'*34))]:
      fd=os.open(private/(label+'-raw.json'),os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
      with os.fdopen(fd,'w') as f:f.write(raw)
      run(label,'accept',private/(label+'-raw.json'),label+'-result.json',expected_code=2,marker='DOCUMENT_VALIDATION_FAILED');require(sha(database)==before,'Rejected malformed input changed DB')
     fd=os.open(private/'bad-utf8.json',os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
     with os.fdopen(fd,'wb') as f:f.write(b'{"x":"\xff"}')
     run('bad-utf8','accept',private/'bad-utf8.json','bad-utf8-result.json',expected_code=2,marker='DOCUMENT_VALIDATION_FAILED');require(sha(database)==before,'Bad UTF-8 changed DB')
     receipt.update(status='PASS',nativeCommands=len(commands),finalDatabaseSha256=sha(database));save();print('FULL_ORDER_DOCUMENT_BOUNDARY_CONTROLS_PASS')
    except Exception as error:receipt.update(status='FAIL',error=str(error));save();raise

def recovery():
    save()
    try:
     run('init','init',marker='DOCUMENT_FIXTURE_INITIALIZED');capture('initial')
     run('open','open','ORD-2026-1001','opened.json',marker='OPEN_SUCCESS');doc=load('opened.json')
     audit={**doc,'commandId':'audit-failed-after-commit'};audit['body']['lines'][0]['quantity']='4';af=write('audit-request.json',audit)
     run('audit','accept',af,'audit-not-written.json',expected_code=2,marker='DOCUMENT_UNDERLYING AUDIT_AFTER_COMMIT',control='audit');require(not (private/'audit-not-written.json').exists(),'Audit failure emitted a success file');capture('audit-committed');before=sha(database)
     run('audit-retry','accept',af,'audit-reconciled.json',marker='REPLAY_SUCCESS revision=2');require(sha(database)==before and load('audit-reconciled.json')['body']['totalMinor']=='6350','Audit reconciliation changed committed business data')
     run('drop-open','open','ORD-2026-1001','drop-open.json',marker='OPEN_SUCCESS');drop={**load('drop-open.json'),'commandId':'lost-response'};drop['body']['lines'][0]['quantity']='5';df=write('drop-request.json',drop)
     run('drop','accept',df,'drop-not-written.json',expected_code=10,marker='RESPONSE_LOST_AFTER_COMMIT',control='drop');require(not (private/'drop-not-written.json').exists(),'Lost-response control emitted a success file');capture('drop-committed');before=sha(database)
     run('drop-retry','accept',df,'drop-reconciled.json',marker='REPLAY_SUCCESS revision=3');require(sha(database)==before and load('drop-reconciled.json')['body']['totalMinor']=='7600','Lost response reconciliation changed data')
     run('race-open','open','ORD-2026-1001','race-open.json',marker='OPEN_SUCCESS');race={**load('race-open.json'),'commandId':'concurrent-same-command'};race['body']['lines'][0]['quantity']='6';rf=write('race-request.json',race)
     children=[]
     try:
      for i in range(2):
       args=[str(binary),'accept',str(database),str(private),str(rf),str(private/f'race-{i}.json')]
       o=(private/f'race-{i}.stdout').open('x');e=(private/f'race-{i}.stderr').open('x');os.chmod(o.name,0o600);os.chmod(e.name,0o600)
       p=subprocess.Popen(args,cwd=private,env=dict(os.environ,TEAQL_LOG_FORMAT='json',TEAQL_LOG_ENDPOINT=str(private/f'race-{i}.runtime.log')),stdout=o,stderr=e,text=True);children.append((p,o,e,args))
      for i,(p,o,e,args) in enumerate(children):
       try:rc=p.wait(timeout=120)
       except subprocess.TimeoutExpired:p.kill();p.wait();raise
       finally:o.close();e.close()
       stdout=(private/f'race-{i}.stdout').read_text();stderr=(private/f'race-{i}.stderr').read_text();require(not re.search(r'tqd1\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]{30,}',stdout+stderr),'Credential in concurrent streams')
       (out/f'race-{i}.stdout').write_text(stdout);(out/f'race-{i}.stderr').write_text(stderr)
       commands.append(dict(label=f'race-{i}',args=args,exitCode=rc,expectedExitCode=0,reaped=True));save();require(rc==0 and 'SUCCESS revision=4' in stdout,'Concurrent native operation failed')
      require(load('race-0.json')==load('race-1.json'),'Same-command concurrent results differ')
      outs=[(private/f'race-{i}.stdout').read_text() for i in range(2)];require(sum('ACCEPT_SUCCESS' in s for s in outs)==1 and sum('REPLAY_SUCCESS' in s for s in outs)==1,'Concurrent outcomes were not one commit and one replay')
     finally:
      for p,o,e,args in children:
       if p.poll() is None:p.kill()
       p.wait();o.close();e.close()
     final=capture('final');roots=final['tables']['customer_order_data']['rows'];lines=final['tables']['order_item_data']['rows'];journals=final['tables']['document_commands']['rows']
     require(roots[0]['version']==4 and roots[0]['total_minor']==8850 and lines[0]['version']==4 and lines[0]['quantity']==6 and len(journals)==3,'Recovery/concurrency physical state differs')
     receipt.update(status='PASS',nativeCommands=len(commands),finalDatabaseSha256=sha(database),concurrentChildrenReaped=True);save();print('FULL_ORDER_DOCUMENT_AUDIT_LOSS_CONCURRENCY_PASS')
    except Exception as error:receipt.update(status='FAIL',error=str(error));save();raise

{'business':business,'boundaries':boundaries,'recovery':recovery}[args.scenario]()
