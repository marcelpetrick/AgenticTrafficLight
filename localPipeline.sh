#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Run every install, lint, test, coverage, mutation and release check.
# CI runs this same script. It stops at the first failure.
set -euo pipefail
shopt -s inherit_errexit
cd "$(dirname "$0")"

PYTHON="${PYTHON:-python3}"
PYTHON_VERSION="$(cat .python-version)"
ACTIONLINT_VERSION=1.7.12
SHELLCHECK_VERSION=0.12.0
MARKDOWN=(README.md AGENTS.md docs)
PYTHON_SOURCES=(traffic_light.py agent_status.py tests tools)

step() { printf '\n==> %s\n' "$1"; }

step "Install the pinned dependencies"
found="$("$PYTHON" -c 'import platform; print(platform.python_version())')"
if [ "$found" != "$PYTHON_VERSION" ]; then
  echo "Python $PYTHON_VERSION is required, $PYTHON is $found. Set PYTHON to the right interpreter." >&2
  exit 1
fi
# Rebuild the environment when the interpreter or a pin changes.
stamp="$(cat .python-version requirements-dev.txt requirements-monitor.txt | sha256sum)"
if [ ! -x .venv/bin/python ] || [ "$(cat .venv/.pipeline-stamp 2>/dev/null)" != "$stamp" ]; then
  rm -rf .venv
  "$PYTHON" -m venv .venv
  .venv/bin/python -m pip install --quiet --only-binary=:all: -r requirements-dev.txt
  printf '%s\n' "$stamp" > .venv/.pipeline-stamp
fi
export PATH="$PWD/.venv/bin:$PATH"

step "Fetch the pinned binary tools"
# fetch_tool VAR NAME URL SHA256 MEMBER: download once into .cache, check the
# checksum before unpacking, and store the tool path in VAR. It runs in this
# shell, not in $(...), so a failed check stops the script.
fetch_tool() {
  local dir=".cache/$2" tool
  tool="$PWD/$dir/$(basename "$5")"
  if [ ! -x "$tool" ]; then
    rm -rf "$dir"
    mkdir -p "$dir"
    curl --fail --silent --show-error --location "$3" --output "$dir/archive.tar.gz"
    if ! printf '%s  %s\n' "$4" "$dir/archive.tar.gz" | sha256sum --check --quiet; then
      rm -rf "$dir"
      echo "Checksum mismatch for $2." >&2
      exit 1
    fi
    tar -xzf "$dir/archive.tar.gz" -C "$dir" --strip-components="$(tr -cd / <<<"$5" | wc -c)" "$5"
  fi
  printf -v "$1" '%s' "$tool"
}
case "$(uname -m)" in
  x86_64)
    actionlint_arch=amd64 shellcheck_arch=x86_64
    actionlint_sha256=8aca8db96f1b94770f1b0d72b6dddcb1ebb8123cb3712530b08cc387b349a3d8
    shellcheck_sha256=11b3672390576d2dc9d7172d52d51a90f917100b07e0f840a1a96bcc6bc9294e ;;
  aarch64 | arm64)
    actionlint_arch=arm64 shellcheck_arch=aarch64
    actionlint_sha256=325e971b6ba9bfa504672e29be93c24981eeb1c07576d730e9f7c8805afff0c6
    shellcheck_sha256=67c620344c90f87fe229844d537bc45499c9e6bb93efeb136d0ccf05b6f51aed ;;
  *) echo "No pinned actionlint or ShellCheck build for $(uname -m)." >&2; exit 1 ;;
esac
actionlint="" shellcheck=""
fetch_tool actionlint "actionlint-$ACTIONLINT_VERSION-$actionlint_arch" \
  "https://github.com/rhysd/actionlint/releases/download/v$ACTIONLINT_VERSION/actionlint_${ACTIONLINT_VERSION}_linux_$actionlint_arch.tar.gz" \
  "$actionlint_sha256" actionlint
fetch_tool shellcheck "shellcheck-$SHELLCHECK_VERSION-$shellcheck_arch" \
  "https://github.com/koalaman/shellcheck/releases/download/v$SHELLCHECK_VERSION/shellcheck-v$SHELLCHECK_VERSION.linux.$shellcheck_arch.tar.gz" \
  "$shellcheck_sha256" "shellcheck-v$SHELLCHECK_VERSION/shellcheck"

step "Lint and format checks"
ruff check "${PYTHON_SOURCES[@]}"
black --check "${PYTHON_SOURCES[@]}"
pymarkdown --config .pymarkdown.json scan "${MARKDOWN[@]}"
yamllint --strict .github .yamllint
git ls-files -z -- '*.sh' | xargs -0 "$shellcheck"
"$actionlint" .github/workflows/*.yml
# udevadm comes from the host. It needs systemd 254 or later.
udevadm verify udev/70-cleware-ampel.rules
# Source and config files carry the license tag. JSON, .python-version,
# Markdown, images and LICENSE cannot or need not carry it.
missing_spdx="$(git ls-files -- '*.py' '*.sh' '*.yml' '*.toml' '*.txt' '*.rules' .gitignore .yamllint \
  | while read -r file; do
      grep -q 'SPDX-License-Identifier: GPL-3.0-or-later' < <(head -3 "$file") || echo "$file"
    done)"
[ -z "$missing_spdx" ] || { echo "Missing SPDX header: $missing_spdx" >&2; exit 1; }
# The README badges state checked facts. Keep the Python badge in step.
grep --quiet --fixed-strings "badge/python-$PYTHON_VERSION-" README.md \
  || { echo "The README Python badge does not show $PYTHON_VERSION." >&2; exit 1; }

step "Check the project history chart"
# The chart and table in docs/history must match HEAD. Regenerate them with
# python tools/history_chart.py and commit them with the change.
python tools/history_chart.py --check

step "Tests and coverage"
rm -rf reports
coverage erase
coverage run --append -m unittest discover -s tests
coverage run --append traffic_light.py --help >/dev/null
coverage run --append agent_status.py --help >/dev/null
coverage report --precision=2
coverage json -o - | python tools/check_coverage.py reports/coverage.json

step "Mutation tests"
# Hand-written mutants for the key behaviors must all be detected.
python tools/mutation_check.py
# mutmut mutates every statement. tools/mutation_score.py holds the minimum score.
python tools/mutation_score.py

step "Build the quality evidence site"
python tools/quality_site.py

step "Build and check the release archive"
rm -rf dist
# RELEASE_TAG makes this a release build. CI sets it for tag pushes.
python tools/build_release.py ${RELEASE_TAG:+"$RELEASE_TAG"}
(cd dist && sha256sum --check SHA256SUMS)

step "All checks passed"
