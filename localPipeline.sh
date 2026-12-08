#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Run every install, lint, test, coverage, mutation and release check.
# CI runs this same script. It stops at the first failure.
set -euo pipefail
cd "$(dirname "$0")"

PYTHON="${PYTHON:-python3}"
PYTHON_VERSION="$(cat .python-version)"
ACTIONLINT_VERSION=1.7.12
MARKDOWN=(README.md AGENTS.md PLAN.md docs)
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
fi
.venv/bin/python -m pip install --quiet --only-binary=:all: -r requirements-dev.txt
printf '%s\n' "$stamp" > .venv/.pipeline-stamp
export PATH="$PWD/.venv/bin:$PATH"

step "Lint and format checks"
ruff check "${PYTHON_SOURCES[@]}"
black --check "${PYTHON_SOURCES[@]}"
pymarkdown --config .pymarkdown.json scan "${MARKDOWN[@]}"
yamllint --strict .github .yamllint
git ls-files -z -- '*.sh' | xargs -0 shellcheck
udevadm verify udev/70-cleware-ampel.rules
# The README badges state checked facts. Keep the Python badge in step.
grep --quiet --fixed-strings "badge/python-$PYTHON_VERSION-" README.md \
  || { echo "The README Python badge does not show $PYTHON_VERSION." >&2; exit 1; }

step "Workflow checks"
case "$(uname -m)" in
  x86_64) actionlint_arch=amd64
    actionlint_sha256=8aca8db96f1b94770f1b0d72b6dddcb1ebb8123cb3712530b08cc387b349a3d8 ;;
  aarch64 | arm64) actionlint_arch=arm64
    actionlint_sha256=325e971b6ba9bfa504672e29be93c24981eeb1c07576d730e9f7c8805afff0c6 ;;
  *) echo "No pinned actionlint build for $(uname -m)." >&2; exit 1 ;;
esac
tools_dir=".cache/actionlint-$ACTIONLINT_VERSION-$actionlint_arch"
if [ ! -x "$tools_dir/actionlint" ]; then
  mkdir -p "$tools_dir"
  curl --fail --silent --show-error --location \
    "https://github.com/rhysd/actionlint/releases/download/v$ACTIONLINT_VERSION/actionlint_${ACTIONLINT_VERSION}_linux_$actionlint_arch.tar.gz" \
    --output "$tools_dir/actionlint.tar.gz"
  printf '%s  %s\n' "$actionlint_sha256" "$tools_dir/actionlint.tar.gz" | sha256sum --check --quiet
  tar -xzf "$tools_dir/actionlint.tar.gz" -C "$tools_dir" actionlint
fi
"$tools_dir/actionlint" .github/workflows/*.yml

step "Tests and coverage"
coverage erase
coverage run --append -m unittest discover -s tests
coverage run --append traffic_light.py --help >/dev/null
coverage run --append agent_status.py --help >/dev/null
coverage report --precision=2
coverage json -o - | python tools/check_coverage.py

step "Mutation tests"
python tools/mutation_check.py

step "Build and check the release archive"
rm -rf dist
python tools/build_release.py v0.0.0
(cd dist && sha256sum --check SHA256SUMS)

step "All checks passed"
