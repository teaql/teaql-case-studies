"""Request only public model-aware runtime/tool Assist under fresh actual identity."""
import json
import os
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET
from regeneration_consumer import ACTOR_FIELDS
from verify import require, sha

ACTIONS = ['runtime-custom/school','tool-api','tool-api/http']


def request(options, profile, run):
    skill=Path(options.skill_dir or os.environ['TEAQL_SKILL_DIR'])
    model=Path(profile['_scratch'])/'model.xml';profile['boundary_assist']=[]
    for action in ACTIONS:
        label='boundary-'+action.replace('/','-')
        capture=json.loads(run('capture-'+label,[sys.executable,skill/'scripts/model_provenance.py','capture']))
        run('stamp-'+label,[sys.executable,skill/'scripts/model_provenance.py','stamp','--input',model])
        root=ET.parse(model).getroot();actor={k:root.get(k) for k in ACTOR_FIELDS}
        require(actor==profile['submitted_actor'] and sha(model)==profile['submitted_model_sha256'],
            'Caller/model changed; restart this consumer with evaluation/generation')
        require(capture['actor']=={k:actor[k] for k in ACTOR_FIELDS if k!='skill_version'},'Exact actual caller discovery')
        if os.environ.get('CODEX_THREAD_ID'):require(capture['session_id']==os.environ['CODEX_THREAD_ID'],'Exact active session')
        output=run(label,[os.environ.get('TEAQL_CLI','cargo-teaql'),'--endpoint-prefix','https://api.teaql.io/latest/',
            '--input',model,'python-assist-'+action])
        profile['boundary_assist'].append({'action':action,'model_sha256':sha(model),'discovery':capture})
        if action=='tool-api':
            match=re.search(r'```json\s*(\{[^`]+\})\s*```',output)
            require(match is not None,'Retain actual public Tool API inventory')
            inventory=json.loads(match[1]);require(inventory['package']=='teaql' and inventory['language']=='python','Actual Python inventory')
            profile['public_tool_inventory']=inventory
            profile['inventory_version_scope']='Observed public Assist metadata only; installed runtime version/origin/all-wheel bytes are independently verified. Stale inventory version is not a dependency upgrade or a public fix claim.'
