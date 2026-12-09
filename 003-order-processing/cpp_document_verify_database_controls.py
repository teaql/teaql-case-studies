from decimal import Decimal
from pathlib import Path
import json,os,re,sqlite3,subprocess,shutil,hashlib,importlib.util
from argparse import ArgumentParser
parser=ArgumentParser();parser.add_argument('--private-root',type=Path,required=True);parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
script=Path(__file__).resolve().parent/'check_document_database.py';private=args.private_root.resolve();out=args.output.resolve()/'sql';out.mkdir(parents=True);records=[]
spec=importlib.util.spec_from_file_location('oracle',script);oracle=importlib.util.module_from_spec(spec);spec.loader.exec_module(oracle)
def run(label,database,private_dir,stage,expected):
 for optimization in [False,True]:
  args=['python3']+(['-O'] if optimization else [])+[str(script),'--database',str(database),'--private',str(private_dir),'--stage',stage]
  p=subprocess.run(args,text=True,capture_output=True);(out/(label+('-optimized' if optimization else '-normal')+'.stdout')).write_text(p.stdout);(out/(label+('-optimized' if optimization else '-normal')+'.stderr')).write_text(p.stderr)
  records.append(dict(label=label,optimization=optimization,args=args,exitCode=p.returncode,expectedExitCode=expected))
  (out/'sql-commands.json').write_text(json.dumps(records,indent=2)+'\n')
  if p.returncode!=expected:raise ValueError('SQL verifier exit differs: '+label)
for stage in ['initial','updated','removed','noop','final']:run('sql-business-'+stage,private/'business'/(stage+'.sqlite'),private/'business',stage,0)
for stage in ['initial','audit-committed','drop-committed','final']:run('sql-recovery-'+stage,private/'recovery'/(stage+'.sqlite'),private/'recovery','recovery-final' if stage=='final' else stage,0)
# Private corruption copies keep credential-bearing journal bytes out of archives.
mutants=private/'sql-corruptions';mutants.mkdir(mode=0o700);source=private/'business/final.sqlite'
def decimal_valid(value):
 # Runtime Decimal canonical text: bounded 96-bit coefficient and scale <= 28.
 if not isinstance(value,str) or not re.fullmatch(r'-?(0|[1-9][0-9]*)(\.[0-9]*[1-9])?',value) or value=='-0':return 0
 digits=value.lstrip('-').split('.');return int(int(''.join(digits))<=2**96-1 and (len(digits[1]) if len(digits)>1 else 0)<=28)

index=0
for table,columns in oracle.SCHEMA.items():
 for column,typ,nonnull,pk in columns:
  index+=1;path=mutants/f'{index:02d}-{table}-{column}.sqlite';shutil.copyfile(source,path);os.chmod(path,0o600)
  with sqlite3.connect(path) as c:
   c.create_function('teaql_decimal_valid',1,decimal_valid,deterministic=True)
   c.create_collation('TEAQL_DECIMAL',lambda a,b:(Decimal(a)>Decimal(b))-(Decimal(a)<Decimal(b)))
   if column=='allowed':value=0
   elif typ in ['INTEGER','BIGINT','TIMESTAMP']:
    value=1 if column in ['create_time','update_time'] else 9999999999999 if column=='committed_at' else 99
   elif typ=='DECIMAL_TEXT(19,7)':value='99'
   elif column in ['request_json','result_json']:value='{}'
   else:value='UNEXPECTED_FIXTURE_VALUE'
   c.execute('UPDATE "'+table+'" SET "'+column+'"=? WHERE rowid=(SELECT rowid FROM "'+table+'" ORDER BY rowid LIMIT 1)',(value,))
  run('sql-corrupt-'+str(index),path,private/'business','final',1)
path=mutants/'47-unknown-table.sqlite';shutil.copyfile(source,path);os.chmod(path,0o600)
with sqlite3.connect(path) as c:c.execute('CREATE TABLE unexpected_private_payload(value TEXT)')
run('sql-corrupt-47',path,private/'business','final',1)
(out/'sql-verification.json').write_text(json.dumps(dict(status='PASS',checkerSha256=hashlib.sha256(script.read_bytes()).hexdigest(),positiveDatabaseStates=9,positiveExecutions=18,corruptionCopies=47,negativeExecutions=94,commands=len(records),credentialsRetainedPrivately=True),indent=2)+'\n');print('PRIVATE_DOCUMENT_SQL_ALL_COLUMN_AND_47_CORRUPTIONS_PASS')
