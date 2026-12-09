"""Keep damaged copies; reject them in ordinary and optimized Python."""
import hashlib,json,shutil,sqlite3,subprocess,sys
from pathlib import Path
from check_business import inspect_all
from decimal_constraints import install

BASE=Path(__file__).resolve().parent
STATE='audit-failure'
CASES={
 'school-name':('business',"UPDATE school_data SET name='wrong'"),
 'school-address':('business',"UPDATE school_data SET address='wrong'"),
 'school-date':('business',"UPDATE school_data SET established_date='2000-01-01'"),
 'school-capacity':('business','UPDATE school_data SET student_capacity=801'),
 'school-active':('business','UPDATE school_data SET active=0'),
 'school-version':('business','UPDATE school_data SET version=99'),
 'school-created':('business','UPDATE school_data SET create_time=0'),
 'school-updated':('business','UPDATE school_data SET update_time=0'),
 'contract-key':('business',"UPDATE school_data SET contract_key='wrong'"),
 'contract-null':('business','UPDATE school_data SET contract_key=NULL'),
 'cover-still-bound':('business',"UPDATE school_data SET cover_key='school/1/alice/cover.png'"),
 'school-root':('business','UPDATE school_data SET platform=99'),
 'school-type':('business','UPDATE school_data SET school_type=1002'),
 'root-name':('business',"UPDATE platform_data SET name='wrong'"),
 'root-url':('business',"UPDATE platform_data SET base_url='https://wrong.invalid'"),
 'root-version':('business','UPDATE platform_data SET version=99'),
 'root-timestamp':('business','UPDATE platform_data SET update_time=0'),
 'constant-name':('business',"UPDATE school_type_data SET name='wrong' WHERE id=1001"),
 'constant-code':('business',"UPDATE school_type_data SET code='wrong' WHERE id=1001"),
 'constant-order':('business',"UPDATE school_type_data SET display_order='9' WHERE id=1001"),
 'constant-version':('business','UPDATE school_type_data SET version=99 WHERE id=1001'),
 'constant-root':('business','UPDATE school_type_data SET platform=99 WHERE id=1001'),
 'floor-low':('business',"UPDATE teaql_id_space SET current_level=0 WHERE type_name='school'"),
 'floor-high':('business',"UPDATE teaql_id_space SET current_level=99 WHERE type_name='school'"),
 'extra-floor':('business',"INSERT INTO teaql_id_space VALUES('extra',1)"),
 'missing-school':('business','DELETE FROM school_data'),
 'extra-root':('business','INSERT INTO platform_data SELECT 2,name,base_url,create_time,update_time,version FROM platform_data'),
 'extra-school':('business','INSERT INTO school_data SELECT 2,name,address,established_date,student_capacity,active,create_time,update_time,contract_key,cover_key,version,platform,school_type FROM school_data'),
 'schema-nullability':('business','ALTER TABLE school_data RENAME COLUMN contract_key TO lost_contract_key'),
 'missing-object':('storage',"DELETE FROM objects WHERE object_key LIKE '%v1.pdf'"),
 'wrong-object-key':('storage',"UPDATE objects SET object_key='wrong' WHERE object_key LIKE '%v1.pdf'"),
 'catalog-size':('storage',"UPDATE objects SET size=size+1 WHERE object_key LIKE '%v1.pdf'"),
 'catalog-mime':('storage',"UPDATE objects SET content_type='text/plain' WHERE object_key LIKE '%v1.pdf'"),
 'catalog-mime-null':('storage',"UPDATE objects SET content_type=NULL WHERE object_key LIKE '%v1.pdf'"),
 'catalog-metadata':('storage',"UPDATE objects SET metadata='{\"fixture\":\"wrong\"}' WHERE object_key LIKE '%v1.pdf'"),
 'catalog-metadata-type':('storage',"UPDATE objects SET metadata='{\"fixture\":true}' WHERE object_key LIKE '%v1.pdf'"),
 'catalog-metadata-duplicate':('storage',"UPDATE objects SET metadata='{\"fixture\":\"wrong\",\"fixture\":\"synthetic\"}' WHERE object_key LIKE '%v1.pdf'"),
 'catalog-metadata-invalid':('storage',"UPDATE objects SET metadata='{' WHERE object_key LIKE '%v1.pdf'"),
 'catalog-path':('storage',"UPDATE objects SET file_name='../outside' WHERE object_key LIKE '%v1.pdf'"),
 'catalog-schema':('storage','ALTER TABLE objects RENAME COLUMN metadata TO lost_metadata'),
 'extra-table':('storage','CREATE TABLE unexpected(value TEXT)'),
}

def tree_identity(folder):
 return {str(p.relative_to(folder)):hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.rglob('*') if p.is_file()}

def main(source,output,inputs):
 if output.exists():raise ValueError('Never overwrite retained failures')
 args=(source/(STATE+'-business.sqlite'),source/(STATE+'-storage.sqlite'),source/(STATE+'-objects'),inputs,STATE)
 inspect_all(*args);original=tree_identity(source);output.mkdir();records=[]
 cases=dict(CASES)
 for name in ['file-missing','file-same-size-corruption','file-extra-staging','file-mode','file-symlink']:cases[name]=('physical',None)
 for name,(target,sql) in cases.items():
  folder=output/name;folder.mkdir()
  for db in ['business','storage']:shutil.copy2(source/(STATE+'-'+db+'.sqlite'),folder/(db+'.sqlite'))
  shutil.copytree(source/(STATE+'-objects'),folder/'objects')
  if sql:
   with sqlite3.connect(folder/(target+'.sqlite')) as con:
    install(con);con.execute('PRAGMA foreign_keys=OFF');con.execute(sql);con.commit()
  else:
   physical=next((folder/'objects').iterdir())
   if name=='file-missing':physical.unlink()
   elif name=='file-same-size-corruption':
    data=physical.read_bytes();physical.write_bytes(bytes([data[0]^1])+data[1:])
   elif name=='file-extra-staging':(folder/'objects'/'upload-unused').write_bytes(b'owned damaged-copy control')
   elif name=='file-mode':physical.chmod(0o644)
   elif name=='file-symlink':
    physical.unlink();physical.symlink_to((inputs/'contract-v1.pdf').resolve())
  for optimized in [False,True]:
   command=[sys.executable]+(['-O'] if optimized else [])+[str(BASE/'check_business.py'),str(folder/'business.sqlite'),str(folder/'storage.sqlite'),str(folder/'objects'),str(inputs),STATE]
   p=subprocess.run(command,text=True,capture_output=True,timeout=30);label='optimized' if optimized else 'ordinary'
   (folder/(label+'.stdout')).write_text(p.stdout);(folder/(label+'.stderr')).write_text(p.stderr)
   records.append({'case':name,'optimized':optimized,'exitCode':p.returncode})
   if p.returncode!=1 or 'Traceback' not in p.stderr:raise ValueError('Damaged copy accepted or abnormal rejection: '+name)
 if tree_identity(source)!=original:raise ValueError('Original evidence mutated')
 receipt={'status':'PASS','damagedCopies':len(cases),'checks':len(records),'originalUnchanged':True,'results':records}
 (output/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n');print(json.dumps({k:v for k,v in receipt.items() if k!='results'}))

if __name__=='__main__':
 import argparse
 p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('output',type=Path);p.add_argument('inputs',type=Path);a=p.parse_args();main(a.source.resolve(),a.output.resolve(),a.inputs.resolve())
