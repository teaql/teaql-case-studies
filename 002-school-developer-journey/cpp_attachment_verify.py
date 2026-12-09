"""Run the actual attachment task, retained physical stages and independent gates."""
import argparse,hashlib,json,os,re,shutil,sqlite3,subprocess,sys
from pathlib import Path

def require(ok,message):
 if not ok:raise ValueError(message)
def digest(file):return hashlib.sha256(file.read_bytes()).hexdigest()
def main(business,controls,lifetime,output):
 source=Path(__file__).resolve().parent
 business,controls,lifetime,output=[p.resolve() for p in [business,controls,lifetime,output]]
 require(not output.exists(),'Retain prior output and choose a new destination')
 output.mkdir(parents=True);workflow=output/'workflow';workflow.mkdir();store=workflow/'store';database=workflow/'business.sqlite';inputs=source/'inputs'
 receipt={'status':'RUNNING','schemaVersion':1,'profile':'public C++ 0.2.0/Linux SQLite; application-owned FileStore with explicit nullable string keys','python':sys.version,'sourceHashes':{str(p.relative_to(source)):digest(p) for p in sorted(source.rglob('*')) if p.is_file() and '__pycache__' not in p.parts},'binaries':{n:{'sha256':digest(p)} for n,p in [('business',business),('controls',controls),('lifetime',lifetime)]},'commands':[],'stages':[]}
 def save():(output/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
 save()
 environment={k:v for k,v in os.environ.items() if not k.startswith(('TEAQL_LOG_','TEAQL_SQL_','TEAQL_AUDIT_','TEAQL_TOOL_')) and k not in ['TEAQL_DOMAIN','TEAQL_ALLOW_SENSITIVE_PLAINTEXT_LOGS','TEAQL_TRACE_MODE','TEAQL_TRACE_OFF_ACK']}
 environment.update(TEAQL_LOG_FORMAT='json',TEAQL_LOG_ENDPOINT=str(output/'runtime.log'))
 def command(label,args):
  p=subprocess.run(list(map(str,args)),cwd=output,env=environment,text=True,capture_output=True,timeout=120)
  for suffix,body in [('stdout',p.stdout),('stderr',p.stderr)]:(output/(label+'.'+suffix)).write_text(body)
  receipt['commands'].append({'label':label,'args':list(map(str,args)),'exitCode':p.returncode,'stdoutSha256':digest(output/(label+'.stdout')),'stderrSha256':digest(output/(label+'.stderr'))});save()
  require(p.returncode==0,label+' failed; preserve all diagnostics and data');return p
 def inventory():
  return {'business':digest(database),'catalog':digest(store/'catalog.sqlite'),'physical':{p.name:{'sha256':digest(p),'mode':p.stat().st_mode&0o777} for p in sorted((store/'objects').iterdir())}}
 try:
  before=None
  for phase in ['seed','replace','clear','audit-failure','cleanup-old']:
   native=command(phase,[business,phase,database,store,inputs]);require('ATTACHMENT_WORKFLOW_OK '+phase in native.stdout,'Missing actual native workflow marker')
   for name,file in [('business',database),('storage',store/'catalog.sqlite')]:
    with sqlite3.connect(file.resolve().as_uri()+'?mode=ro',uri=True) as src,sqlite3.connect(workflow/(phase+'-'+name+'.sqlite')) as dst:src.backup(dst)
   shutil.copytree(store/'objects',workflow/(phase+'-objects'))
   args=[source/'check_business.py',database,store/'catalog.sqlite',store/'objects',inputs,phase]
   if before:args+=['--before',before]
   normal=command(phase+'-oracle',[sys.executable,*args]);optimized=command(phase+'-oracle-optimized',[sys.executable,'-O',*args])
   require(json.loads(normal.stdout)==json.loads(optimized.stdout),'Ordinary and optimized oracle differ')
   snapshot=output/(phase+'-snapshot.json');snapshot.write_text(normal.stdout);before=snapshot
   old=inventory();read=command('read-'+phase,[business,'read-'+phase,database,store,inputs]);require('ATTACHMENT_WORKFLOW_OK read-'+phase in read.stdout,'Missing actual separate-process read marker')
   require(inventory()==old,'Read process changed database/catalog/physical bytes or file modes')
   for optimized,suffix in [(False,''),(True,'-optimized')]:
    after=command('read-'+phase+'-oracle'+suffix,[sys.executable,*(['-O'] if optimized else []),source/'check_business.py',database,store/'catalog.sqlite',store/'objects',inputs,phase])
    require(json.loads(after.stdout)==json.loads(normal.stdout),'Read process changed full all-column and physical snapshot')
   receipt['stages'].append({'phase':phase,'version':json.loads(normal.stdout)['business']['tables']['school_data'][0]['version'],'status':'PASS'});save();print(phase,'PASS',flush=True)
  old=inventory();copy=command('copy-ledgers',[lifetime,database]);require('COPY_LEDGER_CONTROLS_OK_NO_SAVE' in copy.stdout and inventory()==old,'Copy probe changed physical business state or failed')
  boundaries=command('provider-controls',[controls,output/'controls-store']);match=re.search(r'PROVIDER_CONTROLS_OK checks=(\d+) opened=(\d+) closed=(\d+)',boundaries.stdout)
  require(match is not None and int(match[1])==90 and int(match[2])==16 and int(match[3])==16,'Incomplete native boundary controls')
  with sqlite3.connect((output/'controls-store/catalog.sqlite').resolve().as_uri()+'?mode=ro',uri=True) as con:
   require(con.execute('SELECT COUNT(*) FROM objects').fetchone()[0]==0,'Control catalog contains an orphan')
  require(not list((output/'controls-store/objects').iterdir()),'Control staging/physical orphan')
  command('negative-oracles',[sys.executable,source/'test_checker.py',workflow,output/'negative',inputs])
  negative=json.loads((output/'negative/receipt.json').read_text());require(negative['status']=='PASS' and negative['damagedCopies']==46 and negative['checks']==92 and negative['originalUnchanged'],'Incomplete ordinary/optimized corruption rejection')
  require(inventory()==old,'Negative controls or separate controls changed original business state')
  logs='\n'.join(p.read_text() for p in output.glob('*.stderr'))
  storage_lines=[line for line in logs.splitlines() if line.startswith('[ObjectStorage]')]
  require(storage_lines and not any(marker in '\n'.join(storage_lines) for marker in ['school/1/alice/','SYNTHETIC-ATTACHMENT-BODY-2026','application/pdf','image/png']),'Default storage observer disclosed key, body or custom content metadata')
  receipt.update(status='PASS',nativeCommands=12,independentSQLCommands=20,nativeBoundaryChecks=90,negativeCopies=46,negativeChecks=92,independentReadbacks=5,copyProbeDatabaseUnchanged=True,storageObserverEvents=len(storage_lines));save()
 except Exception as error:receipt.update(status='FAIL',error=str(error));save();raise
 print('ATTACHMENT_FULL_VERIFICATION_PASS 12_NATIVE 20_SQL 90_BOUNDARY 92_NEGATIVE')

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('business',type=Path);p.add_argument('controls',type=Path);p.add_argument('lifetime',type=Path);p.add_argument('output',type=Path);a=p.parse_args();main(a.business,a.controls,a.lifetime,a.output)
