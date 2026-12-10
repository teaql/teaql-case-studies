from pathlib import Path
from java_source_support import require
import argparse,hashlib,json,os,re,shutil,signal,subprocess,sys,tarfile,tempfile,zipfile
parser=argparse.ArgumentParser(description='Fresh model evaluation, source-candidate generation and progressive public Assist')
parser.add_argument('--preparation',type=Path,required=True);parser.add_argument('--output',type=Path,required=True);options=parser.parse_args()
case=Path(__file__).resolve().parent;prepared_path=options.preparation.resolve();prepared=json.loads(prepared_path.read_text())
if prepared.get('status')!='PASS' or prepared.get('profile')!='SOURCE-CANDIDATE-NOT-PUBLISHED':parser.error('A passing source-preview preparation receipt is required')
skill=Path(prepared['kit'])/'skills/build-teaql-app';out=options.output.resolve();out.mkdir(parents=True,exist_ok=False)
report={'status':'FAIL','commands':[],'stamps':[],'source_model_sha256':hashlib.sha256((case/'model.xml').read_bytes()).hexdigest(),'cleanup_registered':True,'preparation_receipt_sha256':hashlib.sha256(prepared_path.read_bytes()).hexdigest()}
env={**os.environ,'TEAQL_SKILL_DIR':str(skill),'TEAQL_TELEMETRY_ENABLED':'false','PYTHONDONTWRITEBYTECODE':'1'}
lock=json.loads((case/'java-source-lock.json').read_text());build_java=Path(next(c['args'][0]for c in prepared['commands']if c['step']=='build-java-version')).parent.parent

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
try:
 require(prepared['lock_sha256']==sha(case/'java-source-lock.json'), 'Source lock drift after preparation')
 require(shutil.disk_usage(out).free>8*1024**3, 'Source discovery invariant failed')
 generator_source=Path(prepared['source_checkouts']['generator']['path'])
 built_path=Path(prepared['generator_build'])
 built=json.loads(built_path.read_text());require(built['status']=='PASS'and built['profile']=='SOURCE-CANDIDATE-NOT-PUBLISHED', 'Source discovery invariant failed')
 require(subprocess.check_output(['git','rev-parse','HEAD'],cwd=generator_source,text=True).strip()==built['source_commit']and not subprocess.check_output(['git','status','--porcelain'],cwd=generator_source), 'Source discovery invariant failed')
 artifact=Path(built['source_maven_cache'])/'io/teaql/generator/1.1.0/generator-1.1.0.jar'
 require(built['source_artifacts']['io/teaql/generator/1.1.0/generator-1.1.0.jar']==sha(artifact), 'Source discovery invariant failed')
 report.update(generator_origin='source',generator_source_commit=built['source_commit'],generator_source_build=str(built_path),generator_source_build_sha256=sha(built_path),generator_artifact_sha256=sha(artifact))
 with tempfile.TemporaryDirectory(prefix='teaql-case004-java-discovery-')as name:
  scratch=Path(name);report['owned_disposable_root']=name;models=scratch/'models';models.mkdir();shutil.copyfile(case/'model.xml',models/'main.xml');workspace=scratch/'workspace'
  def run(label,args):
   child=subprocess.Popen(list(map(str,args)),cwd=scratch,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True)
   try:a,b=child.communicate(timeout=240)
   except subprocess.TimeoutExpired:os.killpg(child.pid,signal.SIGKILL);a,b=child.communicate()
   finally:
    if child.poll()is None:os.killpg(child.pid,signal.SIGKILL);child.communicate()
   for suffix,data in [('stdout',a),('stderr',b)]: (out/(label+'.'+suffix)).write_bytes(data)
   report['commands'].append(dict(step=label,args=list(map(str,args)),original_exit_code=child.returncode,stdout_sha256=sha(out/(label+'.stdout')),stderr_sha256=sha(out/(label+'.stderr'))));require(child.returncode==0, label+' failed; diagnostics retained')
   print('PASS '+label,flush=True);return a.decode()
  def modeled(label,action,extra=()):
   actor=json.loads(run('capture-'+label,[sys.executable,skill/'scripts/model_provenance.py','capture']));run('stamp-'+label,[sys.executable,skill/'scripts/model_provenance.py','stamp','--input',models]);report['stamps'].append(dict(operation=label,discovery=actor,submitted_model_sha256=sha(models/'main.xml')));return run(label,['cargo-teaql','--endpoint-prefix','https://api.teaql.io/latest/','--input',models,action,*extra])
  require(run('client',['cargo-teaql','--version']).strip()=='teaql '+lock['tools']['cargo_teaql'], 'Source discovery invariant failed')
  report['deployed_components']=run('versions',['cargo-teaql','version']);services=run('services',['cargo-teaql','services']);require('java-app-console'in services, 'Use actual advertised target')
  evaluation=modeled('evaluate','evaluate');report['evaluation']={k:int(re.search(r'\*\*'+k+r'\*\*:\s*(\d+)',evaluation).group(1))for k in ['Errors','Warnings','Suggestions']};require(report['evaluation']['Errors']==0, 'Read and repair model errors before generation')
  print('Model Ready '+json.dumps(report['evaluation']),flush=True)
  # A clean, committed source candidate generates a NEW workspace; no emitted SDK editing.
  extracted=scratch/'generator-artifact';extracted.mkdir()
  with zipfile.ZipFile(artifact)as bundle:
   for member in bundle.infolist():require((extracted/member.filename).resolve().is_relative_to(extracted), 'Source discovery invariant failed')
   bundle.extractall(extracted)
  cp=str(extracted/'BOOT-INF/classes')+':'+str(extracted/'BOOT-INF/lib/*')
  harness=scratch/'harness';harness.mkdir();harness_source=harness/'CommittedCaseWorkspaceGenerator.java'
  harness_source.write_bytes(subprocess.check_output(['git','show',built['source_commit']+':generator/src/test/java/com/skynet/codegenerator/CommittedCaseWorkspaceGenerator.java'],cwd=generator_source))
  run('compile-source-generator-harness',[str(build_java/'bin/javac'),'-cp',cp,'-d',harness,harness_source])
  actor=json.loads(run('capture-generate',[sys.executable,skill/'scripts/model_provenance.py','capture']));run('stamp-generate',[sys.executable,skill/'scripts/model_provenance.py','stamp','--input',models]);report['stamps'].append(dict(operation='generate',discovery=actor,submitted_model_sha256=sha(models/'main.xml')))
  exports=['--add-exports=jdk.compiler/com.sun.tools.javac.'+part+'=ALL-UNNAMED'for part in ['api','file','main','model','parser','processing','tree','util']]+['--add-opens=jdk.compiler/com.sun.tools.javac.'+part+'=ALL-UNNAMED'for part in ['code','comp']]
  run('source-generate',[str(build_java/'bin/java'),*exports,'-cp',str(harness)+':'+cp,'com.skynet.codegenerator.CommittedCaseWorkspaceGenerator',models/'main.xml',workspace]);shutil.copyfile(models/'main.xml',out/'submitted-model.xml')
  instructions={str(p.relative_to(workspace)):p.read_text()for p in workspace.rglob('AGENTS.md')};require(instructions, 'Generated application instructions required')
  (out/'generated-instructions.json').write_text(json.dumps(instructions,indent=2)+'\n');report['generated_instructions_sha256']=sha(out/'generated-instructions.json')
  # Do not discover APIs by reading SDK implementation. Only fingerprint/archive.
  report['workspace_files_sha256']={str(p.relative_to(workspace)):sha(p)for p in workspace.rglob('*')if p.is_file()}
  with tarfile.open(out/'generated-workspace.tar.gz','w:gz')as archive:archive.add(workspace,arcname='workspace')
  report.update(generated_archive_sha256=sha(out/'generated-workspace.tar.gz'),submitted_model_sha256=sha(models/'main.xml'))
  for entity in ['customer_order','order_item','commerce_platform']:
   modeled('assist-query-'+entity,'java-assist-query/'+entity)
   if entity!='commerce_platform':modeled('assist-write-'+entity,'java-assist-write/'+entity);modeled('assist-expression-'+entity,'java-assist-expression/'+entity)
  for entity,fields in {'customer_order':['id','version','commerce_platform','order_status','order_number','buyer_reference','currency_code','total_minor','order_note','create_time','update_time','order_item_list'],'order_item':['id','version','customer_order','sku_code','product_name','quantity','unit_price_minor','line_total_minor'],'commerce_platform':['id']}.items():
   for field in fields:modeled('field-'+entity+'-'+field,'java-assist-query/'+entity+'.'+field)
  modeled('runtime-assembly','java-assist-runtime-custom');modeled('runtime-schema','java-assist-ensure-schema')
  require(report['workspace_files_sha256']=={str(p.relative_to(workspace)):sha(p)for p in workspace.rglob('*')if p.is_file()}, 'Generated workspace changed during Assist discovery')
  report.update(scope='Source-candidate generator plus PUBLIC Assist; no published-generator or native qualification inferred',status='PASS',generated_archive_sha256=sha(out/'generated-workspace.tar.gz'),submitted_model_sha256=sha(models/'main.xml'),scratch_logical_bytes=sum(p.stat().st_size for p in scratch.rglob('*')if p.is_file()))
except Exception as e:report['error']=str(e);print(str(e),file=sys.stderr)
finally:
 report['scratch_removed']=not Path(report.get('owned_disposable_root','/missing-owned-case004')).exists();(out/'result.json').write_text(json.dumps(report,indent=2)+'\n')
 print(json.dumps({'status':report['status'],'scratch_removed':report['scratch_removed']}),flush=True)
sys.exit(0 if report['status']=='PASS'else 1)
