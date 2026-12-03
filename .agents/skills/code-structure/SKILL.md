---
name: code-structure
description: Locate and change slop-code-bench harness modules, check import direction, and run the repository proof gate.
---

- Start with [AGENTS.md](../../../AGENTS.md) for the snapshot exclusions and engineering rules.
- `src/slop_code/entrypoints` owns the CLI, run configuration, and benchmark orchestration. `agent_runner` runs agents, `evaluation` collects and scores checkpoint test outcomes, and `execution` owns workspaces and local and Docker runtimes.
- `metrics` computes quality and scoring evidence. `dashboard` and `visualization` are sibling presentation packages. `common`, `problem_catalog.py`, and `protocol_loader.py` hold shared schemas, catalogue access, and protocol loading.
- The import contracts in `pyproject.toml` enforce the evaluation → execution dependency direction and independence of the presentation packages. Check a proposed dependency with `uv run --offline --no-sync lint-imports --no-cache`.
- Run `bash scripts/gate.sh --prepare-only` to populate a clean development environment. Verify the full offline suite with `CI_GATE_OFFLINE=1 UV_OFFLINE=1 bash scripts/gate.sh --tier ci --skip-audit`. The commit hook checks the staged tree and runs T1 and affected T2 tests.
- Keep experiment snapshots outside lint, type, coverage, and import analysis. The proof gate scopes Python analysis to maintained paths and enforces the Ruff exclusions even for explicitly passed files.
