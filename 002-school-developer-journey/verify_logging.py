#!/usr/bin/env python3
"""Compare actual JSON/human School logs and exact published startup settings."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sys
from regeneration_consumer import consumer
from check_readiness_database import inspect, verify_values
from verify import CASE, require, sha
from verify_diagnostics import SOURCES as DIAGNOSTIC_SOURCES

SOURCES = DIAGNOSTIC_SOURCES+['school_logging.py', 'verify_logging.py']
KEYS = ['TEAQL_DOMAIN', 'TEAQL_LOG_ENDPOINT', 'TEAQL_LOG_FORMAT',
    'TEAQL_LOG_MAX_SIZE', 'TEAQL_LOG_MAX_FILES', 'TEAQL_ALLOW_SENSITIVE_PLAINTEXT_LOGS']


def verify(options, report, evidence):
    current = {}; report['profiles'] = [current]
    report.update(source_sha256={n:sha(CASE/n) for n in SOURCES}, profile_model='model-diagnostics.xml',
        model_source_sha256=sha(CASE/'model-diagnostics.xml'))
    try:
        with consumer(options, 'logging', 'model-diagnostics.xml', current, evidence, SOURCES) as (python, run):
            private = json.loads((CASE/'diagnostics-fixture.json').read_text())
            fixture = {**json.loads((CASE/'school-fixture.json').read_text()), 'address': private['address']}
            database = evidence/'school.sqlite'
            run('compile', [python, '-m', 'py_compile', CASE/'school_logging.py'])
            clean = ['env', *[part for key in KEYS for part in ['-u', key]]]
            run('seed', [*clean, python, '-O', CASE/'school_diagnostics.py', '--database', database, '--phase', 'create'])
            baseline = verify_values(inspect(database), fixture, True)
            current.update(cases=[], rejected=[])
            def one(name, settings=None, args=(), expected_error=None):
                root = evidence/('logs-'+name); root.mkdir()
                output = run(name, [*clean, *[k+'='+v for k,v in (settings or {}).items()], python, '-O',
                    CASE/'school_logging.py', '--database', database, '--log-root', root, *args],
                    allowed=(1,) if expected_error else (0,))
                # consumer.run returns stdout; parser failures and stderr sinks
                # are retained in its combined log, so inspect that actual log.
                output = (evidence/('logging-'+name+'.log')).read_text()
                require(all(v not in output for v in [private['address'],private['updated_address']]), 'Captured stream has no private canary')
                require(inspect(database) == baseline, 'Logging configuration/read must not alter stored state')
                if expected_error:
                    require('RuntimeLoggingError: '+expected_error in output, 'Precise startup parser rejection')
                    failures = [json.loads(s) for s in output.splitlines() if s.startswith('{')]
                    require(len(failures) == 1 and failures[0]['event'] == 'logging.failure'
                        and failures[0]['error_code'] == expected_error, 'Exact fixed value-free logging failure event')
                    current['rejected'].append({'case': name, 'exit_code': 1, 'error': expected_error})
                    return None, root
                values = [json.loads(s.removeprefix('LOGGING_RESULT ')) for s in output.splitlines() if s.startswith('LOGGING_RESULT ')]
                require(len(values) == 1 and values[0]['status'] == 'PASS' and values[0]['rows'] == 1, 'Actual same School operation')
                result = values[0]; current['cases'].append({'name': name, **result})
                if result['path']:
                    path = Path(result['path']); require(path.is_relative_to(evidence), 'Only owned log destinations')
                    text = path.read_text(); require(text and all(v not in text for v in [private['address'], private['updated_address']]), 'Actual sink must omit private canaries')
                    require('operation.success' in text and 'sql' in text.lower(), 'Real operation and SQL diagnostics reach sink')
                    result['captured_log_sha256'] = sha(path)
                return result, root
            default, _ = one('default')
            require(default['log_name'] == 'school-management-service' and default['log_format'] == 'json'
                and default['max_size_bytes'] == 50*1024**2 and default['max_closed_files'] == 7,
                'Exact documented unset defaults')
            events = [json.loads(s) for s in Path(default['path']).read_text().splitlines()]
            require(all(e['runtime'] == 'python' and e['log_name'] == default['log_name'] for e in events), 'JSON actual structured name/runtime')
            human, _ = one('human', {'TEAQL_LOG_FORMAT':'human', 'TEAQL_DOMAIN':'school-env'})
            require(human['log_name'] == 'school-env' and '[TeaQL][school-env][INFO]' in Path(human['path']).read_text(), 'Human output is observed, not illustrated')
            override, _ = one('precedence', {'TEAQL_LOG_FORMAT':'human', 'TEAQL_DOMAIN':'school-env'}, ['--log-name','school-explicit','--app-format','json'])
            require(override['log_format'] == 'json' and override['log_name'] == 'school-explicit', 'Explicit application name/format precedence')
            empty, _ = one('empty-name-endpoint', {'TEAQL_DOMAIN':'', 'TEAQL_LOG_ENDPOINT':''})
            require(empty['log_name'] == 'school-management-service', 'Empty domain/endpoint fall back')
            for name, destination in [('explicit-file',str(evidence/'explicit.log')),
                ('file-uri',(evidence/'file-uri.log').as_uri())]:
                actual, _ = one(name, {'TEAQL_LOG_ENDPOINT':destination})
                require(actual['path'] == str(evidence/('explicit.log' if name == 'explicit-file' else 'file-uri.log')),
                    'Observed configured file endpoint')
            for key, values, error in [
                ('TEAQL_LOG_FORMAT',['','JSON',' json ','invalid'],'invalid_log_format'),
                ('TEAQL_LOG_MAX_SIZE',['','0','-1','wrong'],'invalid_log_max_size'),
                ('TEAQL_LOG_MAX_FILES',['','-1','wrong'],'invalid_log_max_files'),
                ('TEAQL_DOMAIN',['../outside','NUL'],'invalid_log_name'),
                ('TEAQL_LOG_ENDPOINT',['https://example.org/logs'],'invalid_log_endpoint')]:
                for i, value in enumerate(values): one('reject-'+key.lower()+'-'+str(i), {key:value}, expected_error=error)
            for endpoint in ['stdout','-','stderr']:
                actual, _ = one('stream-'+endpoint.replace('-','dash'), {'TEAQL_LOG_ENDPOINT':endpoint})
                require(actual['path'] is None and actual['stream'] == ('stderr' if endpoint == 'stderr' else 'stdout'), 'Exact stdout/stderr aliases')
            # Exercise rotation with real records in exact task-owned destinations.
            rotation = "from teaql.runtime import RuntimeLogger;from pathlib import Path;import json,os,time;root=Path(__import__('sys').argv[1]);n=int(__import__('sys').argv[2]);log=RuntimeLogger(log_name='rotation',working_directory=root,environment={'TEAQL_LOG_MAX_SIZE':'256','TEAQL_LOG_MAX_FILES':str(n)});[log.write('INFO','case.rotation','X'*150,index=i) for i in range(8)];p=log.path;archives=sorted(q.name for q in p.parent.glob(p.name+'.*') if q.suffix[1:].isdigit());assert len(archives)==n,(archives,n);print('ROTATION_RESULT '+json.dumps({'active':p.exists(),'closed':archives,'max_size_bytes':log.max_size,'max_closed_files':log.max_files}));os.utime(p,(time.time()-172800,time.time()-172800));assert log.write('INFO','case.next-day','next UTC day');print('DAILY_RESULT '+json.dumps({'active':p.exists(),'closed':sorted(q.name for q in p.parent.glob(p.name+'.*') if q.suffix[1:].isdigit())}))"
            current['rotation'] = []
            for n in [0,2]:
                root = evidence/('rotation-'+str(n)); root.mkdir()
                output = run('rotation-'+str(n), [*clean, python, '-c', rotation, root, str(n)])
                # Python assertions are enabled only in this direct probe; business/oracles run optimized above.
                records = [json.loads(line.split(' ',1)[1]) for line in output.splitlines() if line.startswith(('ROTATION_RESULT ','DAILY_RESULT '))]
                require(len(records) == 2 and all(v['active'] and len(v['closed']) == n for v in records), 'Actual size/day/retention behavior')
                current['rotation'].append({'max_closed_files':n, 'observed':records})
            current['database_sha256'] = sha(database)
            require(all(sha(CASE/n) == digest for n,digest in report['source_sha256'].items()), 'Source changed during logging verification')
        current['status'] = 'PASS'
    finally:
        if '_scratch' in current: current['scratch_removed'] = not Path(current.pop('_scratch')).exists()
    report.update(status='PASS', native_business_processes=10,
        scope='Published Python0.7.0 / Linux / SQLite; real identical Q read, file/stream sinks and parser/size/day retention. No seven-runtime, browser or concurrent-writer qualification')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report', type=Path, required=True); parser.add_argument('--skill-dir', type=Path)
    options = parser.parse_args(); options.report = options.report.resolve(); evidence = options.report.with_suffix('.evidence')
    if options.report.exists() or evidence.exists(): parser.error('Protect earlier evidence')
    evidence.mkdir(parents=True); report = {'status':'FAIL', 'observed_at':datetime.now(timezone.utc).isoformat()}
    try: verify(options, report, evidence)
    except Exception as error: report.update(status='FAIL',error=str(error)); print(error,file=sys.stderr)
    finally:
        report['scratch_removed'] = bool(report.get('profiles')) and all(p.get('scratch_removed') for p in report['profiles'])
        if not report['scratch_removed']: report['status']='FAIL'
        options.report.write_text(json.dumps(report,indent=2)+'\n')
        print(json.dumps({'status':report['status'],'scratch_removed':report['scratch_removed']}),flush=True)
    return 0 if report['status']=='PASS' else 1


if __name__=='__main__': raise SystemExit(main())
