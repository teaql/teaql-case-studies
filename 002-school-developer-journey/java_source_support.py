"""Owned source-preview preparation utilities; never discover generated SDK APIs."""
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import tarfile
import xml.etree.ElementTree as ET


def require(value, message):
    if not value:
        raise RuntimeError(message)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def private_write(path, data):
    path = Path(path)
    with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), 'wb') as stream:
        stream.write(data)


def write_json(path, data):
    private_write(path, (json.dumps(data, indent=2) + '\n').encode())


def clean_env(java_home=None):
    env = {**os.environ, 'MAVEN_SKIP_RC': 'true', 'TEAQL_TELEMETRY_ENABLED': 'false',
           'PYTHONDONTWRITEBYTECODE': '1'}
    for key in ['MAVEN_ARGS', 'MAVEN_OPTS', 'JAVA_TOOL_OPTIONS', 'JDK_JAVA_OPTIONS']:
        env.pop(key, None)
    if java_home is not None:
        env['JAVA_HOME'] = str(java_home)
    return env


def run(report, out, label, args, cwd, env, timeout=1200):
    args = list(map(str, args))
    child = subprocess.Popen(args, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             start_new_session=True)
    timed_out = False
    try:
        stdout, stderr = child.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        os.killpg(child.pid, signal.SIGKILL)
        stdout, stderr = child.communicate()
    finally:
        if child.poll() is None:
            os.killpg(child.pid, signal.SIGKILL)
            child.communicate()
    for suffix, data in [('stdout', stdout), ('stderr', stderr)]:
        private_write(out / (label + '.' + suffix), data)
    report.setdefault('commands', []).append({'step': label, 'args': args,
        'original_exit_code': child.returncode, 'timed_out': timed_out,
        'stdout_sha256': sha(out / (label + '.stdout')), 'stderr_sha256': sha(out / (label + '.stderr'))})
    print(label + ' exit=' + str(child.returncode), flush=True)
    require(not timed_out and child.returncode == 0, label + ' failed; original diagnostics retained')
    return stdout.decode()


def git(path, *args):
    return subprocess.check_output(['git', *args], cwd=path, text=True).strip()


def verify_checkout(path, revision):
    require(git(path, 'rev-parse', 'HEAD') == revision, 'Source revision differs: ' + str(path))
    require(not git(path, 'status', '--porcelain'), 'Source checkout must be clean: ' + str(path))


def archive_source(repo, revision, target):
    data = subprocess.check_output(['git', 'archive', revision], cwd=repo)
    target.mkdir()
    with tarfile.open(fileobj=io.BytesIO(data)) as bundle:
        for member in bundle.getmembers():
            require(not member.issym() and not member.islnk()
                    and (target / member.name).resolve().is_relative_to(target), 'Archive path escape')
        bundle.extractall(target)


def retain_tests(source, out):
    suites = []
    for file in source.glob('*/target/surefire-reports/TEST-*.xml'):
        dest = out / 'junit' / file.parent.parent.parent.name / file.name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(file, dest)
        suite = ET.parse(file).getroot()
        suites.append({key: suite.get(key, '0') for key in ['name', 'tests', 'failures', 'errors', 'skipped']})
    # Keep newly retained framework fixtures before disposing build output.
    for file in source.rglob('*'):
        if file.is_file() and file.suffix in ['.sqlite', '.db']:
            dest = out / 'databases' / file.relative_to(source)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(file, dest)
            dest.chmod(0o600)
    return suites


def totals(suites):
    return {key: sum(int(row[key]) for row in suites) for key in ['tests', 'failures', 'errors', 'skipped']}


def logical_bytes(path):
    return sum(file.stat().st_size for file in path.rglob('*') if file.is_file())
