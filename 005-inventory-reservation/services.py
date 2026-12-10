"""Isolated, loopback-only backing services for one run."""
import base64
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import time
from contextlib import contextmanager
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

CASE = Path(__file__).resolve().parent


def request(url, body=None, headers=None, timeout=20):
    data = None if body is None else json.dumps(body).encode()
    req = Request(url, data=data, headers={"Content-Type": "application/json", **(headers or {})})
    with urlopen(req, timeout=timeout) as res:
        return json.load(res)


def eventually(operation, seconds=150):
    deadline = time.monotonic() + seconds
    while True:
        try:
            return operation()
        except (HTTPError, URLError, TimeoutError, AssertionError, ConnectionError) as problem:
            if isinstance(problem, HTTPError) and problem.code in (400, 403, 405, 422):
                raise
            if time.monotonic() >= deadline:
                raise
            time.sleep(1)


def langfuse(env, path, body=None):
    token = base64.b64encode((env["CASE_PUBLIC_KEY"] + ":" + env["CASE_SECRET_KEY"]).encode()).decode()
    return request(env["CASE_LANGFUSE"] + "/api/public/" + path, body, {"Authorization": "Basic " + token})


@contextmanager
def platform():
    command = [shutil.which("docker-compose")] if shutil.which("docker-compose") else ["docker", "compose"]
    command += ["--project-name", "case005-" + secrets.token_hex(6), "-f", str(CASE / "compose.yaml")]
    env = dict(os.environ, CASE_SECRET=secrets.token_hex(24), CASE_ENCRYPTION=secrets.token_hex(32),
               CASE_PUBLIC_KEY="pk-lf-" + secrets.token_hex(16), CASE_SECRET_KEY="sk-lf-" + secrets.token_hex(24))

    def compose(*args, capture=False):
        return subprocess.run(command + list(args), env=env, check=True, text=True,
                              stdout=subprocess.PIPE if capture else None).stdout

    try:
        compose("up", "-d")
        pg = compose("port", "postgres", "5432", capture=True).strip()
        web = compose("port", "web", "3000", capture=True).strip()
        assert pg.startswith("127.0.0.1:") and web.startswith("127.0.0.1:")
        env["CASE_PG"] = f"postgresql://case005:{env['CASE_SECRET']}@{pg}/case005"
        env["CASE_LANGFUSE"] = "http://" + web
        eventually(lambda: langfuse(env, "v2/datasets"), seconds=240)
        yield env
    finally:
        compose("down", "--volumes", "--timeout", "10")
