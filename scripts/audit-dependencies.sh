#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

exec uv audit --locked --python-version "$(cat .python-version)"
