#!/usr/bin/env bash
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"

git_dir=$(git rev-parse --absolute-git-dir)
common_dir=$(git rev-parse --path-format=absolute --git-common-dir)
if [[ "$git_dir" != "$common_dir" ]]; then
	git config --local extensions.worktreeConfig true
	git config --worktree core.hooksPath .githooks
else
	git config --local core.hooksPath .githooks
fi

if [[ -f "$common_dir/hooks/pre-commit" ]]; then
	printf '%s\n' 'Found a legacy pre-commit hook in the shared Git directory. This checkout now uses .githooks/pre-commit.'
fi
git config --show-origin --get core.hooksPath
