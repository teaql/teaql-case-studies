"""Progressive diagnostics/relation Assist with fresh actual caller discovery."""
import json
import os
from pathlib import Path
import sys
import xml.etree.ElementTree as ET
from regeneration_consumer import ACTOR_FIELDS
from verify import require, sha

ACTIONS = ['debug/school', 'query/platform.school_list', 'query/platform.name',
    'query/school.school_type', 'query/school_type', 'query/school_type.name',
    'expression/platform', 'expression/school_type']


def request(options, profile, run):
    skill = Path(options.skill_dir or os.environ['TEAQL_SKILL_DIR'])
    model = Path(profile['_scratch'])/'model.xml'
    profile['additional_assist'] = []
    for action in ACTIONS:
        label = 'additional-'+action.replace('/','-').replace('.','-')
        capture = json.loads(run('capture-'+label, [sys.executable, skill/'scripts/model_provenance.py', 'capture']))
        run('stamp-'+label, [sys.executable, skill/'scripts/model_provenance.py', 'stamp', '--input', model])
        root = ET.parse(model).getroot(); actor = {key:root.get(key) for key in ACTOR_FIELDS}
        require(actor == profile['submitted_actor'] and sha(model) == profile['submitted_model_sha256'],
            'Caller/model changed: restart this consumer with evaluation and generation before further Assist')
        require(capture['actor'] == {k:actor[k] for k in ACTOR_FIELDS if k != 'skill_version'}, 'Exact fresh caller declaration')
        if os.environ.get('CODEX_THREAD_ID'):
            require(capture['session_id'] == os.environ['CODEX_THREAD_ID'], 'Exact active session required')
        run(label, [os.environ.get('TEAQL_CLI','cargo-teaql'), '--endpoint-prefix',
            'https://api.teaql.io/latest/', '--input', model, 'python-assist-'+action])
        profile['additional_assist'].append({'action':action, 'model_sha256':sha(model), 'discovery':capture})
