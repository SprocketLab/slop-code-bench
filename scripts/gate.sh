#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

usage() {
	printf '%s\n' 'Usage: scripts/gate.sh --prepare-only | --tier commit | --tier ci [--skip-audit]' >&2
	exit 2
}

offline=(uv run --offline --no-sync --no-python-downloads)
project_python() {
	"${offline[@]}" python -c 'import sys; print(sys.executable)'
}

if [[ "$#" == 1 && "$1" == --prepare-only ]]; then
	uv sync --locked --dev
	uv lock --check
	python=$(project_python)
	fixture_cache="$(dirname "$python")/../gate-cache"
	# These evaluator environments have their own exact dependency locks.
	# Prime their cache while online, without writing to the fixture projects.
	for fixture in inventory_cli_debug_problem word_stats; do
		UV_CACHE_DIR="$fixture_cache/uv" UV_PROJECT_ENVIRONMENT="$fixture_cache/$fixture" \
			uv sync --project "tests/evaluator_locks/$fixture" --frozen --no-install-project --python "$python"
	done
	exit
fi

static_checks() {
	local shell_sources=(scripts/*.sh .githooks/pre-commit)
	"${offline[@]}" ruff check src tests scripts
	"${offline[@]}" ruff format --check src tests scripts
	"${offline[@]}" ty check src/slop_code
	"${offline[@]}" lint-imports --no-cache
	"${offline[@]}" shellcheck "${shell_sources[@]}"
	"${offline[@]}" shfmt -d "${shell_sources[@]}"
}

# The CI supervisor invokes this worker so the static checks and tests share
# the same wall-clock budget and process group.
if [[ "$#" == 1 && "$1" == --ci-worker ]]; then
	static_checks
	"${offline[@]}" pytest -p no:cacheprovider --fail-on-skip -m 'not live' --cov --cov-branch --cov-report=term
	exit
fi

if [[ "$#" -lt 2 || "$1" != --tier ]]; then
	usage
fi
tier=$2
shift 2
case "$tier:$*" in
commit: | ci: | ci:--skip-audit) ;;
*) usage ;;
esac

if [[ "$tier" == commit ]]; then
	if ! git diff --quiet --ignore-submodules=none -- || [[ -n "$(git ls-files --others --exclude-standard)" ]]; then
		printf '%s\n' 'Stage all changes or move them out of the worktree before committing.' >&2
		exit 1
	fi
fi

if ! uv sync --locked --dev --check --offline --no-python-downloads; then
	printf '%s\n' 'Prepare the environment with scripts/gate.sh --prepare-only.' >&2
	exit 1
fi
python=$(project_python)
fixture_cache="$(dirname "$python")/../gate-cache"
if [[ ! -d "$fixture_cache/inventory_cli_debug_problem" || ! -d "$fixture_cache/word_stats" ]]; then
	printf '%s\n' 'Prepare the evaluator fixtures with scripts/gate.sh --prepare-only.' >&2
	exit 1
fi
pytest=("$python" -m pytest -p no:cacheprovider --fail-on-skip)

# Wait asynchronously so Bash can forward a signal delivered just to the gate.
run_timed() {
	PYTEST_ADDOPTS='' PYTEST_DISABLE_PLUGIN_AUTOLOAD='' \
		UV_OFFLINE=1 UV_NO_SYNC=1 UV_PYTHON="$python" UV_CACHE_DIR="$fixture_cache/uv" \
		"$python" scripts/run_with_timeout.py "$@" &
	local runner=$!
	trap 'kill -TERM "$runner" 2>/dev/null || true; wait "$runner" || true; exit 143' TERM
	trap 'kill -INT "$runner" 2>/dev/null || true; wait "$runner" || true; exit 130' INT
	local status=0
	wait "$runner" || status=$?
	trap - TERM INT
	return "$status"
}

if [[ "$tier" == commit ]]; then
	static_checks
	run_timed 120 "${pytest[@]}" -m 'not boundary and not live'
	# Shared fixtures, configuration, and application code can affect any
	# boundary test. Only documentation-only staged changes can skip T2.
	if ! git diff --cached --quiet -- . \
		':(exclude,glob)docs/**/*.md' ':(exclude,glob).agents/skills/**/*.md' \
		':(exclude,top,literal)AGENTS.md' ':(exclude,top,literal)CLAUDE.md' \
		':(exclude,top,literal)README.md'; then
		run_timed 300 "${pytest[@]}" -m 'boundary and not live'
	fi
else
	coverage_dir=$(mktemp -d /tmp/scb-gate-coverage.XXXXXX)
	trap 'rm -rf -- "$coverage_dir"' EXIT
	COVERAGE_FILE="$coverage_dir/coverage" run_timed 300 bash scripts/gate.sh --ci-worker
	if [[ "$#" == 0 && "${UV_OFFLINE:-0}" != 1 && "${CI_GATE_OFFLINE:-0}" != 1 ]]; then
		bash scripts/audit-dependencies.sh
	fi
fi
