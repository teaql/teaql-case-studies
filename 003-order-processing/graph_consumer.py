"""Extend the existing owned public consumer with graph-task field Assist."""
from contextlib import contextmanager
import os
from pathlib import Path
import sys
from native_consumer import published_consumer

EXTRA_ASSIST=('query/commerce_platform.customer_order_list','expression/commerce_platform',
    'query/order_item.customer_order','query/order_status','expression/order_status','query/order_status.name',
    'query/order_status.code','query/customer_order.buyer_reference',
    'query/customer_order.commerce_platform','list-page/customer_order')


@contextmanager
def graph_consumer(options, report, evidence, sources):
    with published_consumer(options,report,evidence,sources) as (python,run):
        argv=next(command['argv'] for command in report['commands'] if command['step']=='evaluate')
        model=Path(argv[argv.index('--input')+1])
        skill=options.skill_dir or os.environ.get('TEAQL_SKILL_DIR')
        for action in EXTRA_ASSIST:
            label='assist-'+action.replace('/','-').replace('.','-')
            if skill:
                run('stamp-'+label,[sys.executable,Path(skill)/'scripts/model_provenance.py','stamp','--input',model])
            run(label,[os.environ.get('TEAQL_CLI','cargo-teaql'),'--endpoint-prefix',
                'https://api.teaql.io/latest/','--input',model,'python-assist-'+action])
        yield python,run
