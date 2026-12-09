#!/usr/bin/env python3
"""Build the locked, unpublished retained-observation fix in owned scratch."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();out=args.output.resolve()
    if out.exists():parser.error('Use a fresh output directory; preserve previous artifacts')
    if sys.version_info[:2]!=(3,10):parser.error('The locked wheel build uses Python 3.10')
    authority=json.loads(Path(__file__).with_name('retained-runtime-source.json').read_text())
    out.mkdir(parents=True)
    report={'status':'FAIL','scope':'Local source candidate only; not a published runtime',
        'authority':authority,'python':sys.version,'commands':[]}
    code=1
    env={**os.environ,'PIP_CONFIG_FILE':os.devnull,'PIP_INDEX_URL':'https://pypi.org/simple',
        'PIP_EXTRA_INDEX_URL':'','PYTHONNOUSERSITE':'1','PYTHONDONTWRITEBYTECODE':'1',
        'SOURCE_DATE_EPOCH':authority['source_date_epoch']}
    env.pop('PYTHONPATH',None);env.pop('PYTHONHOME',None)
    try:
        with tempfile.TemporaryDirectory(prefix='retained-source-build-',dir=out) as own:
            report['owned_scratch']=own;scratch=Path(own);env['TMPDIR']=own
            (out/'build.json').write_text(json.dumps(report,indent=2)+'\n')
            def run(step,argv,cwd=scratch):
                argv=list(map(str,argv))
                process=subprocess.Popen(argv,cwd=cwd,env=env,stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,text=True,start_new_session=True)
                try:output,_=process.communicate(timeout=600)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid,signal.SIGKILL);output,_=process.communicate()
                finally:
                    if process.poll() is None:
                        os.killpg(process.pid,signal.SIGKILL);process.communicate()
                log=out/(step+'.log');log.write_text(output)
                report['commands'].append({'step':step,'argv':argv,'exit_code':process.returncode,
                    'log_sha256':hashlib.sha256(log.read_bytes()).hexdigest()})
                print(step,process.returncode,flush=True)
                if process.returncode:raise RuntimeError(step+' failed; see '+str(log))
                return output.strip()
            repo=scratch/'runtime';run('git-init',['git','init',repo])
            run('git-remote',['git','remote','add','origin',authority['repository']],repo)
            run('git-fetch',['git','fetch','--depth=1','origin',authority['revision']],repo)
            run('git-checkout',['git','checkout','--detach','FETCH_HEAD'],repo)
            if run('source-identity',['git','rev-parse','HEAD'],repo)!=authority['revision']:
                raise RuntimeError('Source revision mismatch')
            python=scratch/'venv/bin/python'
            run('venv',[sys.executable,'-m','venv',scratch/'venv'])
            run('build-tools',[python,'-m','pip','install','--disable-pip-version-check',
                *[name+'=='+version for name,version in authority['build_tools'].items()]])
            run('wheel',[python,'-m','pip','wheel','--no-deps','--no-build-isolation','--wheel-dir',out,repo],repo)
            wheels=list(out.glob('*.whl'))
            if len(wheels)!=1 or wheels[0].name!=authority['wheel_name']:
                raise RuntimeError('Unexpected wheel set')
            digest=hashlib.sha256(wheels[0].read_bytes()).hexdigest()
            report.update(wheel=str(wheels[0]),wheel_sha256=digest,wheel_bytes=wheels[0].stat().st_size)
            if digest!=authority['wheel_sha256']:raise RuntimeError('Wheel differs from locked native-tested artifact')
            report['status']='PASS';code=0
    except Exception as error:report['error']=str(error);print(error,file=sys.stderr)
    finally:
        report['original_exit']=code
        report['scratch_removed']=not Path(report.get('owned_scratch','/missing')).exists()
        (out/'build.json').write_text(json.dumps(report,indent=2)+'\n')
        print(json.dumps({'status':report['status'],'scratch_removed':report['scratch_removed']}),flush=True)
    return code


if __name__=='__main__':raise SystemExit(main())
