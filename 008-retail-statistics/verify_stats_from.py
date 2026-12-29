"""Check direct IDs and nested roll-up codes against the same case 008 orders."""

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import verify


def run_dashboard(work, offline):
    app = verify.assemble(work)
    env = verify.java_environment()
    original = verify.library_hashes(app / "lib")
    for name in ("StoreDashboard.java", "NestedStoreDashboard.java", "DashboardChecks.java"):
        src = verify.ROOT / name
        if src.is_symlink() or not src.is_file():
            raise ValueError(f"Expected regular application source: {name}")
        with src.open("rb") as source, (app / verify.SOURCES / name).open("xb") as dest:
            shutil.copyfileobj(source, dest)

    mvn = ["mvn", "-B", "-ntp"]
    if offline:
        mvn.append("--offline")
    subprocess.run([*mvn, "package"], cwd=work, env=env, check=True)
    jar = app / "target/retail-insight-service-0.0.1-SNAPSHOT.jar"
    db = work / "retail.sqlite"
    java = ["java", "-cp", jar]
    subprocess.run([*java, verify.MAIN, "seed", db], cwd=app, env=env, check=True)
    for mode in ("direct", "rollup"):
        check_mode(work, app, env, java, db, mode)
    if original != verify.library_hashes(app / "lib"):
        raise ValueError("Generated library files changed")
    print(f"PASS {len(original)} unchanged generated library files")


def check_mode(work, app, env, java, db, mode):
    print(f"Checking {mode} dashboard in a fresh JVM", flush=True)
    options = ["--rollup"] if mode == "rollup" else []
    dashboard = "com.example.retailinsightservice.DashboardChecks"
    report = work / f"{mode}.tsv"
    with report.open("xb") as out:
        subprocess.run([*java, dashboard, db, *options], cwd=app, env=env, check=True, stdout=out)
    lines = report.read_text(encoding="utf-8").splitlines()
    for line in lines:
        print(line, flush=True)
    check = [sys.executable, "-B", verify.ROOT / "check_dashboard.py", db, *options]
    subprocess.run([*check, report], cwd=work, env=env, check=True)

    # Exchanging the two E2 channel amounts keeps the total correct. The checker must reject it.
    positions = [i for i, line in enumerate(lines) if line.startswith("BUCKET\tE2\tbyChannel\t")]
    if len(positions) != 2:
        raise ValueError("Expected exactly two E2 channels")
    i, j = positions
    first, left = lines[i].rsplit("\t", 1)
    second, right = lines[j].rsplit("\t", 1)
    if left == right:
        raise ValueError("E2 channel amounts must differ for the negative control")
    lines[i], lines[j] = first + "\t" + right, second + "\t" + left
    swapped = work / f"{mode}-swapped.tsv"
    swapped.write_text("\n".join(lines) + "\n", encoding="utf-8")
    control = subprocess.run([*check, swapped], cwd=work, env=env, capture_output=True, text=True)
    if control.returncode != 1 or "FAIL SQLite dashboard: ('E2', 'byChannel'," not in control.stderr:
        raise ValueError(f"Expected an E2 channel mismatch, got {control.stderr.strip()!r}")
    print(f"PASS {mode} negative control: swapping E2 channel amounts preserved the sum and failed reconciliation")


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--offline", action="store_true", help="Use cached Maven dependencies")
    args = parser.parse_args()
    try:
        with tempfile.TemporaryDirectory(prefix="teaql-store-dashboard-") as directory:
            run_dashboard(Path(directory).resolve(), args.offline)
    except subprocess.CalledProcessError as error:
        print(f"FAIL {error}", file=sys.stderr)
        return error.returncode if error.returncode > 0 else 128 - error.returncode
    except (OSError, ValueError) as error:
        print(f"FAIL {error}", file=sys.stderr)
        return 1
    print("PASS temporary workspace removed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
