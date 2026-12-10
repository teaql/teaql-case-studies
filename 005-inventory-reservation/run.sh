#!/usr/bin/env bash
set -euo pipefail
source_dir=$(cd -- "$(dirname -- "$0")" && pwd)
if [[ $# != 1 || -e $1 ]]; then
  echo 'Usage: bash run.sh NEW_RECEIPT.json (the path must be unused)' >&2
  exit 2
fi
receipt=$(realpath -m -- "$1")
python_bin=${CASE_PYTHON:-python3.12}
"$python_bin" -c 'import sys; assert sys.version_info[:2] == (3, 12), "Python 3.12 is required"'
[[ $(cargo teaql --version) == 'teaql 2.0.14' ]]
node -e 'if (process.versions.node.split(".")[0] !== "24") throw Error("Node 24 is required")'
df -h "${TMPDIR:-/tmp}"
stage=$(mktemp -d "${TMPDIR:-/tmp}/case005-run.XXXXXXXX")
trap 'rc=$?; rm -rf -- "$stage"; exit "$rc"' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
export TMPDIR="$stage" PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1
export npm_config_cache="$stage/npm-cache" PIP_CACHE_DIR="$stage/pip-cache"
export LANGSMITH_TRACING=false LANGCHAIN_TRACING_V2=false
source_commit=$(git -C "$source_dir" rev-parse HEAD)
case_dir="$stage/case"
mkdir "$case_dir"
cp "$source_dir"/{*.ts,*.mts,*.py,*.sql,model.xml,compose.yaml,run.sh,generated.sha256,requirements.in,requirements.lock,package.json,package-lock.json} "$case_dir/"
kit_commit=77093b5fb9113ef869a129ffc6e67c4765000864
curl -fsSL --retry 2 "https://codeload.github.com/teaql/teaql-agent-kit/tar.gz/$kit_commit" -o "$stage/kit.tar.gz"
echo "9b0668b0ada4edaa29abd4c2a0c2067243bdecef9008734bd789d529f57654e6  $stage/kit.tar.gz" | sha256sum -c -
tar -xzf "$stage/kit.tar.gz" -C "$stage" "teaql-agent-kit-$kit_commit/skills/build-teaql-app"
stamp="$stage/teaql-agent-kit-$kit_commit/skills/build-teaql-app/scripts/model_provenance.py"
cp "$case_dir/model.xml" "$stage/model.xml"
endpoint=https://api.teaql.io/latest/
cli=(cargo teaql --cwd "$stage" --endpoint-prefix "$endpoint" --input "$stage/model.xml")
curl -fsSL --retry 2 "${endpoint}version" -o "$stage/version.md"
"$python_bin" "$stamp" stamp --input "$stage/model.xml"
"${cli[@]}" evaluate > "$stage/evaluation.md"
for finding in Errors Warnings Suggestions; do
  grep -Fxq -- "- **$finding**: 0" "$stage/evaluation.md" || { cat "$stage/evaluation.md" >&2; exit 1; }
done
"$python_bin" "$stamp" stamp --input "$stage/model.xml"
"${cli[@]}" typescript-app-console --output workspace
ws="$stage/workspace"
check=("$python_bin" "$case_dir/generated.py" "$ws" "$stage/evaluation.md" "$stage/version.md")
"${check[@]}"
cp "$case_dir"/{reservations.ts,contracts.ts,server.mts} "$ws/src/"
cp "$case_dir"/{package.json,package-lock.json} "$ws/"
(
  cd "$ws"
  npm ci --registry=https://registry.npmjs.org --no-audit --no-fund
  ./node_modules/.bin/tsc --noEmit --module preserve --moduleResolution bundler
)
"$python_bin" -m venv "$stage/venv"
"$stage/venv/bin/python" -m pip install --disable-pip-version-check --index-url https://pypi.org/simple \
  --require-hashes -r "$case_dir/requirements.lock"
"${check[@]}"
"$stage/venv/bin/python" "$case_dir/verify.py" "$ws" "$receipt" "$source_dir" "$source_commit"
