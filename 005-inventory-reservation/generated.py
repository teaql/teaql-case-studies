"""Verify the generated ZIP and installed TypeScript source as opaque bytes."""
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from zipfile import ZipFile

CASE = Path(__file__).resolve().parent


def source_digest(workspace):
    tree = sha256()
    with ZipFile(workspace / "domain.zip") as archive:
        paths = sorted(name for name in archive.namelist() if name.startswith("src/") and not name.endswith("/"))
        if not paths or len(paths) != len(set(paths)):
            raise ValueError("Missing or duplicate generated files")
        for name in paths:
            original = archive.read(name)
            if (workspace / name).read_bytes() != original:
                raise ValueError(f"Generated source changed: {name}")
            tree.update((sha256(original).hexdigest() + "  " + name + "\n").encode())
    return tree.hexdigest(), len(paths)


def main():
    workspace, report, version = map(Path, sys.argv[1:])
    digest, count = source_digest(workspace)
    if digest != (CASE / "generated.sha256").read_text().strip():
        raise ValueError(f"Generated TypeScript source differs from the qualified case: {digest}")
    evaluation = {key.lower(): int(value) for key, value in re.findall(
        r"\*\*(Errors|Warnings|Suggestions)\*\*:\s*(\d+)", report.read_text())}
    if evaluation != {"errors": 0, "warnings": 0, "suggestions": 0}:
        raise ValueError(f"Unexpected model evaluation: {evaluation}")
    server = re.search(r"Generator Server\*\*\s*\|\s*`([^`]+)`", version.read_text())
    if not server:
        raise ValueError("Missing generator build identity")
    info = json.loads((workspace / "teaql" / "model-provenance.json").read_text())
    record = {"evaluation": evaluation, "cli": "cargo-teaql 2.0.14", "serverBuild": server[1],
              "agentKitCommit": "77093b5fb9113ef869a129ffc6e67c4765000864",
              "generatorVersion": info["generatorVersion"], "modelUuid": info["modelUuid"],
              "modelRevision": info["revisionHash"], "generatedFiles": count, "generatedSourceSha256": digest}
    (workspace / "generation-receipt.json").write_text(json.dumps(record) + "\n")


if __name__ == "__main__":
    main()
