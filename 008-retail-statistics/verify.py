"""Build the pinned generated workspace and check a fresh SQLite store across JVMs."""

import argparse
import hashlib
import io
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import zipfile


ROOT = Path(__file__).resolve().parent
MODEL_SHA = "5d167c471dfa8f0dbbc8da5676e5fa08d98be26c5eb038b3731b603eff61c857"
ARCHIVE_SHA = "837ec3c42a4447d7a39b97eb9d590ea004c2b79ced1812b4ca9d9063b32c7f22"
SOURCES = Path("src/main/java/com/example/retailinsightservice")
MAIN = "com.example.retailinsightservice.RetailDemo"


def java_environment():
    homes = []
    if os.environ.get("JAVA_HOME"):
        homes.append(Path(os.environ["JAVA_HOME"]).expanduser())
    if shutil.which("javac"):
        homes.append(Path(shutil.which("javac")).resolve().parent.parent)
    sdk = Path.home() / ".sdkman/candidates/java"
    homes.extend([sdk / "21.0.6-amzn", *sorted(sdk.glob("21.*")), sdk / "current"])
    for home in dict.fromkeys(homes):
        tools = home.resolve() / "bin"
        if not all(os.access(tools / name, os.X_OK) for name in ("java", "javac")):
            continue
        probe = subprocess.run([tools / "javac", "-version"], text=True,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        version = re.search(r"\bjavac (\d+)", probe.stdout)
        if probe.returncode == 0 and version and int(version.group(1)) >= 21:
            print(f"Using {probe.stdout.strip()}", flush=True)
            return dict(os.environ, JAVA_HOME=str(tools.parent),
                        PATH=str(tools) + os.pathsep + os.environ.get("PATH", ""),
                        TEAQL_TELEMETRY_ENABLED="false")
    raise ValueError("JDK 21 or newer required. Set JAVA_HOME to a full JDK.")


def checked_bytes(name, expected):
    path = ROOT / name
    if path.is_symlink():
        raise ValueError(f"Refusing symbolic link {name}")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"SHA-256 mismatch for {name}")
    return data


def assemble(work):
    checked_bytes("model.xml", MODEL_SHA)
    archive = checked_bytes("java-app-console.zip", ARCHIVE_SHA)
    app = work / "java-app-console"
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        for member in z.infolist():
            name = member.filename
            rel = PurePosixPath(name)
            kind = stat.S_IFMT(member.external_attr >> 16)
            if (not rel.parts or rel.is_absolute() or ".." in rel.parts
                    or "\\" in name or ":" in name
                    or kind not in (0, stat.S_IFDIR, stat.S_IFREG)):
                raise ValueError(f"Unsafe archive entry {name!r}")
            if not member.is_dir():
                out = app / rel
                out.parent.mkdir(parents=True, exist_ok=True)
                with z.open(member) as src, out.open("xb") as dest:
                    shutil.copyfileobj(src, dest)
    for name in ("RetailDemo.java", "RetailSeed.java", "RetailReports.java", "ReportChecks.java"):
        source = ROOT / name
        if source.is_symlink() or not source.is_file():
            raise ValueError(f"Expected a regular application source at {source}")
        with source.open("rb") as src, (app / SOURCES / source.name).open("xb") as dest:
            shutil.copyfileobj(src, dest)
    shutil.copyfile(ROOT / "pom.xml", work / "pom.xml")
    return app


def library_hashes(lib):
    result = {}
    for path in lib.rglob("*"):
        rel = path.relative_to(lib)
        if rel.parts[0] == "target":
            continue
        if path.is_symlink():
            raise ValueError(f"Unexpected generated library symlink {rel}")
        if path.is_file():
            result[rel] = hashlib.sha256(path.read_bytes()).digest()
    if Path("pom.xml") not in result:
        raise ValueError("Missing generated library POM")
    return result


def verify(work, offline):
    app = assemble(work)
    env = java_environment()
    lib = app / "lib"
    before = library_hashes(lib)
    jar = app / "target/retail-insight-service-0.0.1-SNAPSHOT.jar"
    database = work / "retail.sqlite"
    mvn = ["mvn", "-B", "-ntp"]
    if offline:
        mvn.append("--offline")
    subprocess.run([*mvn, "package"], cwd=work, env=env, check=True)
    for phase in ("seed", "report"):
        subprocess.run(["java", "-cp", jar, MAIN, phase, database],
                       cwd=app, env=env, check=True)
        print(f"PASS {phase}", flush=True)
    subprocess.run([sys.executable, "-B", ROOT / "check_store.py", database],
                   cwd=work, env=env, check=True)
    if before != library_hashes(lib):
        raise ValueError("Generated domain library changed during verification")
    print(f"PASS SQLite checks and {len(before)} unchanged generated library files")


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--offline", action="store_true", help="Use only cached Maven dependencies")
    args = parser.parse_args()
    size = 0
    try:
        with tempfile.TemporaryDirectory(prefix="teaql-retail-") as directory:
            work = Path(directory).resolve()
            try:
                verify(work, args.offline)
            finally:
                size = sum(p.stat().st_size for p in work.rglob("*")
                           if not p.is_symlink() and p.is_file())
    except subprocess.CalledProcessError as error:
        print(f"FAIL {error}", file=sys.stderr)
        return error.returncode if error.returncode > 0 else 128 - error.returncode
    except (OSError, ValueError, zipfile.BadZipFile) as error:
        print(f"FAIL {error}", file=sys.stderr)
        return 1
    finally:
        if size and not work.exists():
            print(f"Removed temporary workspace ({size:,} bytes)", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
