"""Current retained-page Assist in an isolated public-package consumer."""
from contextlib import contextmanager
import os
from pathlib import Path
import sys
from graph_consumer import graph_consumer


@contextmanager
def retained_consumer(options,report,evidence,sources):
    with graph_consumer(options,report,evidence,sources) as (python,run):
        argv=next(v['argv'] for v in report['commands'] if v['step']=='evaluate')
        model=Path(argv[argv.index('--input')+1]);skill=options.skill_dir or os.environ.get('TEAQL_SKILL_DIR')
        if skill:run('stamp-assist-retained-runtime',[sys.executable,Path(skill)/'scripts/model_provenance.py','stamp','--input',model])
        run('assist-retained-runtime',[os.environ.get('TEAQL_CLI','cargo-teaql'),'--endpoint-prefix',
            'https://api.teaql.io/latest/','--input',model,'python-assist-runtime-custom/customer_order'])
        yield python,run
