# Repository Guidelines

## Documentation Boundary

- Keep engineering practices and operational instructions in this file.
- Put project overview, repository structure, architecture, workflows, and
descriptions of how the system works in `README.md` or the relevant guide
under `docs/`.
- Do not duplicate this file in tool-specific instruction files; those files
should point to `AGENTS.md`.

## Build, Test, and Development Commands

```bash
bash scripts/gate.sh --prepare-only
bash scripts/install-hooks.sh
CI_GATE_OFFLINE=1 UV_OFFLINE=1 bash scripts/gate.sh --tier ci --skip-audit
uv run slop-code --help
uv run slop-code run ...
uv run slop-code eval experiments/<run-dir>
uv run slop-code tools run-case -s experiments/<snapshot> -p <problem> -c <n> -e configs/environments/docker-python3.12-uv.yaml

uv run pytest -q
uv run pytest tests/path/to/test_file.py
uv run ruff check --fix .
```

Use [code-structure](.agents/skills/code-structure/SKILL.md) for module
placement and import contracts and [test-guidance](.agents/skills/test-guidance/SKILL.md)
for test tiers and fixtures.

## Experiment Snapshot Integrity

- **NEVER** modify experiment snapshots during implementation, remediation,
formatting, linting, type-checking, security hardening, or test repair. They
include intentional challenges and issues to support the benchmark
experiment.
- **NEVER** modify checkpoint problem content unless the user explicitly
authorizes that modification in the current conversation. This includes
checkpoint prompts, problem configuration, tests, fixtures, solutions,
reference solutions, and problem-specific supporting assets, whether stored
in this repository, a separate problem repository, or a copied snapshot.
- A request to change the benchmark harness, evaluation, scoring, remediation,
or quality tooling does not implicitly authorize checkpoint problem changes.
- Treat the problem catalogue (`scb-problems`, or any `SCBENCH_PROBLEMS_PATH`)
as read-only upstream content. Hidden tests that assert behaviour the spec does
not state are intentional difficulty, not defects. When a reference solution
fails its own tests in this harness, fix the harness (environment, locks,
plugins, timeouts); report genuine problem defects upstream instead of editing
them.
- Evaluator dependency locks are harness-owned under
`src/slop_code/evaluation/evaluator_locks/<problem>/`; create them with
`scripts/lock_evaluator.py`, never inside a problem directory.
- Experiment snapshots include `tests/agent_runner/resources/**`,
`tests/mining/fixtures/**`, `tests/evaluation/fixtures/**`,
`examples/**/submission/**`, `examples/**/submissions/**`,
`scratch/attempts/**`, `scripts/attempts/**`, `problems/**/solution/**`, and
`problems/**/tests/data/**`.
- **ALWAYS** exclude experiment snapshots from applicable automated quality
gates. If tooling modifies one, restore it byte-for-byte rather than repair
its intentional defects.

## Benchmark Assessment

- **ALWAYS** assess and headline benchmark performance using the strict `all-cases` criterion: a checkpoint is solved only when every evaluated test passes.
- **NEVER** present average test-case pass rate, a permissive policy result, or completed checkpoint count as checkpoints solved.
- `continue_after_test_failure: true` MAY be used only for longitudinal experiments. When used, report both the strict checkpoints-solved result and secondary test-case pass rates.
- **ALWAYS** describe longitudinal runs as full cumulative evaluation with non-blocking checkpoint continuation; never describe them as non-strict assessment.

## Coding Style and Naming Conventions

- Use Python 3.12+, 4-space indentation, and a maximum line length of 80.
- Use `from __future__ import annotations`, `pathlib.Path`, and type
annotations for all functions.
- Use Pydantic models for configuration and
`structlog.get_logger(__name__)` for logging.
- Keep imports on separate lines. Use `snake_case` for modules and `CapWords`
for classes.

## Testing Guidelines

- Use pytest. Test files under `tests/` use `*_test.py` or `test_*.py`.
- Add tests for new behavior and edge cases.
- **NEVER** run a benchmark problem's tests directly with pytest. **ALWAYS**
use `uv run slop-code --quiet eval-snapshot` or
`uv run slop-code --quiet tools run-case`.
- Validate evaluator, harness, or process changes against the `mocked_http`
reference solutions for checkpoints 1–8 only. **NEVER** run the full problem
catalogue to validate a change.

## Commit and Pull Request Guidelines

- Use concise Conventional Commit summaries.
- For problem contributions, follow
`docs/contributing-problems/checklist.md`.
- For other pull requests, include a clear description, link relevant issues,
note verification performed, and add screenshots for dashboard or UI
changes.

## Security

- Never commit, print, or log API keys, tokens, passwords, or other secrets.
- Verify environment variables by presence only. If a value must be displayed,
  mask it to the first and last four characters.

