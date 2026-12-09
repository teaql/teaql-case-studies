"""Refresh deployed runtime-custom help; retain the separate source-rendered recipe."""
import json
import os
from pathlib import Path
import re
import sys
from verify import CASE,require,sha


def request(options,profile,run):
    skill=Path(options.skill_dir or os.environ['TEAQL_SKILL_DIR']);model=Path(profile['_scratch'])/'model.xml'
    capture=json.loads(run('capture-runtime-custom',[sys.executable,skill/'scripts/model_provenance.py','capture']))
    run('stamp-runtime-custom',[sys.executable,skill/'scripts/model_provenance.py','stamp','--input',model])
    require(sha(model)==profile['submitted_model_sha256'] and capture['actor']=={k:profile['submitted_actor'][k]for k in capture['actor']},'Stable actual caller/model; re-evaluate if identity changes')
    output=run('assist-runtime-custom',['cargo-teaql','--endpoint-prefix','https://api.teaql.io/latest/','--input',model,'python-assist-runtime-custom/school'])
    source=json.loads((CASE/'cache-lock-assist-source.json').read_text());md=(CASE/'cache-lock-assist-candidate.md').read_text()
    recipe=(CASE/'cache_lock_recipe.py').read_text();blocks=re.findall(r'```python\n(.*?)\n```',md,re.S)
    require(sha(CASE/'cache-lock-assist-candidate.md')==source['rendered_assist_sha256']and sha(CASE/'cache_lock_recipe.py')==source['extracted_recipe_sha256']and blocks[-1]+'\n'==recipe,'Exact source-rendered candidate and extracted helper')
    missing=[n for n in ['get_from_local_cache','try_local_lock']if n not in output]
    profile.update(runtime_custom_assist={'model_sha256':sha(model),'discovery':capture,'public_missing_symbols':missing},recipe_source=source)
