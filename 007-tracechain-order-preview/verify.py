"""Verify the published TypeScript consumer in an isolated directory."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import uuid
from zipfile import ZipFile

CASE = Path(__file__).resolve().parent
SOURCE = ('orders.ts', 'package.json', 'package-lock.json', 'tsconfig.json', 'domain.zip',
          'generated-hashes.json', 'build-waterfall.cjs', 'readback.cjs',
          'intent-waterfall.mjs', 'native-order-tree.mjs', 'article.json', 'openobserve.sql')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(test, message):
    if not test:
        raise ValueError(message)


def run(args, work, **kwargs):
    result = subprocess.run(args, cwd=work, text=True, stdout=subprocess.PIPE, **kwargs)
    if result.returncode:
        print(result.stdout[-3000:])
        result.check_returncode()
    return result.stdout


def install(work):
    for name in ('package.json', 'package-lock.json', 'tsconfig.json', 'orders.ts'):
        shutil.copyfile(CASE / name, work / name)
    manifest = json.loads((CASE / 'generated-hashes.json').read_text())
    with ZipFile(CASE / 'domain.zip') as archive:
        files = [f for f in archive.namelist() if not f.endswith('/')]
        require(sorted(files) == sorted(manifest), 'Generated source inventory changed')
        for name in files:
            dest = (work / name).resolve()
            require(dest.is_relative_to(work / 'src'), 'Unexpected generated path')
            dest.parent.mkdir(exist_ok=True, parents=True)
            dest.write_bytes(archive.read(name))
            require(digest(dest) == manifest[name], 'Generated file changed: ' + name)
    run(['npm', 'ci', '--prefer-offline', '--no-audit', '--no-fund'], work)
    run(['node', 'node_modules/typescript/bin/tsc'], work)
    packages = {}
    for name in ('teaql-ts', 'better-sqlite3', 'typescript', '@opentelemetry/sdk-trace-base'):
        package = work / 'node_modules' / name
        require(package.resolve().is_relative_to(work), 'External dependency: ' + name)
        info = json.loads((package / 'package.json').read_text())
        packages[info['name']] = info['version']
    require(packages['@teaql/teaql'] == '0.7.0', 'Unexpected runtime package')
    return packages


def exercise(work, live):
    service = 'teaql-cui-' + uuid.uuid4().hex[:12]
    env = dict(PATH=os.environ['PATH'], TMPDIR=str(work),
               TEAQL_TELEMETRY_ENABLED=str(live).lower(),
               TEAQL_TELEMETRY_SERVICE_NAME=service,
               TEAQL_TELEMETRY_OTLP_ENDPOINT='http://127.0.0.1:4318')
    started = datetime.now(timezone.utc).isoformat()
    raw = run(['node', 'dist/orders.js'], work, env=env)
    rows = [json.loads(s) for s in raw.splitlines() if s.startswith('{"label":')]
    require([r['label'] for r in rows] == list('ABCD'), 'Missing order result')
    for r, count in zip(rows, (3, 4, 5, 5)):
        names = [f'Box {n}' for n in range(1, count + 1)]
        require(r['items'] == names and r['preview'] == names[:3], 'Unexpected preview')
        negative = r['label'] == 'D'
        require(r['itemCount'] == (None if negative else count), 'Unexpected itemCount')
        require(r['displayed'] == (3 if negative else count), 'Unexpected displayed total')
        print(r['label'], 'stored', count, 'preview', len(r['preview']), 'displayed', r['displayed'])
    return dict(service=service, started=started, cases=rows)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--live-env', type=Path, help='Local file with CES_OBSERVE_AUTH')
    parser.add_argument('--receipt', type=Path)
    parser.add_argument('--output', type=Path, help='New folder for replay HTML and optional live data')
    args = parser.parse_args()
    if args.output and args.output.exists():
        parser.error('Choose a new output directory')
    if args.receipt and args.receipt.exists():
        parser.error('Choose a new receipt path')
    with tempfile.TemporaryDirectory(prefix='teaql-order-') as temp:
        work = Path(temp).resolve()
        packages = install(work)
        app = exercise(work, bool(args.live_env))
        article = CASE / 'article.json'
        require(json.loads(article.read_text())['app']['sourceSha256'] == digest(CASE/'orders.ts'),
                'Article application differs from this case')
        replay = ['node', CASE / 'build-waterfall.cjs']
        run([*replay, article, 'article.html'], work)
        report = dict(status='PASS', profile='npm+SQLite', started=app['started'],
                      node=run(['node', '-v'], work).strip(), packages=packages,
                      model_source_sha256=digest(CASE / 'model.xml'),
                      runner_sha256=digest(CASE / 'verify.py'),
                      source_sha256={name: digest(CASE / name) for name in SOURCE},
                      cases=app['cases'], articleReplay='PASS', live=False)
        outputs = ['article.html']
        if args.live_env:
            (work / 'orders.json').write_text(json.dumps(app))
            print(run(['node', CASE / 'readback.cjs', 'orders.json', args.live_env.resolve(), 'live.json'], work))
            run([*replay, 'live.json', 'live.html'], work)
            trace = json.loads((work/'live.json').read_text())['traces']
            report['live'] = dict(service=app['service'], pageSQL=trace['pageSQL'],
                                  traces=[dict(label=c['label'], traceId=c['id'], spans=c['spans'],
                                               SQL=len(c['statements'])) for c in trace['cases']])
            outputs.extend(['live.html','live.json'])
        if args.output:
            args.output.mkdir()
            for name in outputs:
                shutil.copyfile(work / name, args.output / name)
        if args.receipt:
            with args.receipt.open('x') as out:
                json.dump(report, out, indent=2)
                out.write('\n')
        print('PASS', packages, 'article replay and label mapping', 'live' if args.live_env else 'offline replay')


if __name__ == '__main__':
    main()
