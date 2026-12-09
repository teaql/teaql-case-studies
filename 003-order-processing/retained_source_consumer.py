"""Explicit published-versus-source isolation; source wheels never count as releases."""
from contextlib import contextmanager
import json
from pathlib import Path
import zipfile
import hashlib
from retained_consumer import retained_consumer as public_consumer
from verify import CASE,sha
from check_database import require


@contextmanager
def selected_retained_consumer(options,report,evidence,sources):
    with public_consumer(options,report,evidence,sources) as (python,run):
        generated=next(v['argv'] for v in report['commands'] if v['step']=='generate')
        app=Path(generated[generated.index('--output')+1])
        # Fingerprints only; domain library files are never read for API discovery.
        report['generated_python_sha256']={str(p.relative_to(app)):sha(p) for p in app.rglob('*.py') if '__pycache__' not in p.parts}
        report['runtime_mode']='published'
        if options.runtime_wheel is not None:
            wheel=options.runtime_wheel.resolve();authority=json.loads((CASE/'retained-runtime-source.json').read_text())
            require(authority['status']=='source-candidate-not-published' and wheel.is_file()
                and sha(wheel)==authority['wheel_sha256'],'Require the exact locked local source-candidate wheel')
            with zipfile.ZipFile(wheel) as archive:
                for name,digest in authority['critical_package_files'].items():
                    require(hashlib.sha256(archive.read(name)).hexdigest()==digest,'Runtime source byte drift: '+name)
            report['published_package_preparation_only']=report.pop('runtime')
            run('install-source-override',[python,'-m','pip','install','--no-index','--no-deps','--force-reinstall',wheel])
            origin=json.loads(run('source-runtime-origin',[python,'-c',
                "import importlib.metadata as m,json;d=m.distribution('teaql');print(json.dumps({'version':d.version,'direct_url':d.read_text('direct_url.json')}))"]))
            require(origin['version']==authority['runtime_version'] and origin['direct_url'] is not None,
                'A source wheel must retain its explicit local dependency origin')
            report.update(runtime=origin,runtime_mode='source-candidate',runtime_source=authority)
        yield python,run
