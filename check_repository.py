#!/usr/bin/env python3
"""Check case layout, links, syntax, and every current dated execution profile locally."""
import ast
import hashlib
import json
from pathlib import Path
import re

ROOT=Path(__file__).resolve().parent


def require(ok,message):
    if not ok:raise RuntimeError(str(message))


def check_current_receipt(case,path,receipt):
    hashes=dict(receipt['source_sha256']);model=receipt.get('profile_model','model.xml')
    require(isinstance(model,str) and Path(model).name==model,'Model must be case-local: '+str(path))
    hashes[model]=receipt['model_source_sha256']
    if 'runner_sha256' in receipt:hashes['verify.py']=receipt['runner_sha256']
    for name,expected in hashes.items():
        source=(case/name).resolve();require(source.is_relative_to(case),'Source path escape: '+name)
        require(source.is_file(),source)
        require(hashlib.sha256(source.read_bytes()).hexdigest()==expected,str(path)+': source drift: '+name)


def main():
    index=(ROOT/'README.md').read_text();ids=set();profiles=0;designs=0
    for case in sorted(p for p in ROOT.iterdir() if p.is_dir() and not p.name.startswith('.')):
        require(re.fullmatch(r'\d{3}-[a-z0-9]+(?:-[a-z0-9]+)*',case.name),case)
        require(case.name[:3] not in ids,'Duplicate case ID: '+str(case));ids.add(case.name[:3])
        require((case/'README.md').is_file() and ']('+case.name+'/)' in index,case)
        for guide in case.glob('*.md'):
            for target in re.findall(r'\]\(([^)]+)\)',guide.read_text()):
                if '://' not in target and not target.startswith('#'):
                    require((guide.parent/target.split('#')[0]).exists(),str(guide)+': '+target)
        for source in case.glob('*.py'):ast.parse(source.read_text(),filename=str(source))
        current={}
        for path in sorted(case.glob('verification-*.json')):
            receipt=json.loads(path.read_text());require(receipt['status'] in {'PASS','FAIL'},path)
            match=re.fullmatch(r'verification-(\d{4}-\d{2}-\d{2})(?:\.([a-z0-9-]+))?\.json',path.name)
            require(match is not None,'Declare a dated profile receipt: '+str(path))
            # Each profile gets its own current receipt; old dates keep their identity.
            current[match[2] or 'default']=(path,receipt)
        for profile,(path,receipt) in current.items():
            check_current_receipt(case,path,receipt)
            profiles+=1
        current_design={}
        for path in sorted(case.glob('design-*.json')):
            match=re.fullmatch(r'design-(\d{4}-\d{2}-\d{2})\.([a-z0-9-]+)\.json',path.name)
            if match:current_design[match[2]]=(path,json.loads(path.read_text()))
        for profile,(path,receipt) in current_design.items():
            require(receipt['status']=='PASS_WORKSHEET_ONLY' and receipt['qualification']=='DESIGN_ONLY'
                and receipt['teaql_runtime_feature_verified'] is False,'Design rehearsal must not become runtime qualification: '+str(path))
            check_current_receipt(case,path,receipt);designs+=1
        print('PASS '+case.name+': layout, all Markdown links, Python syntax, '+str(len(current))+' current source profiles')
    print('PASS '+str(len(ids))+' stable cases; '+str(profiles)+' independent current receipt/source identities; '+str(designs)+' design-only worksheets; no hosted Actions')


if __name__=='__main__':main()
