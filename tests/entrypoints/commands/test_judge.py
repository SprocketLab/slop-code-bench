from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any, cast

import yaml

from slop_code.common import CHECKPOINT_RESULTS_FILENAME
from slop_code.common import CONFIG_FILENAME
from slop_code.common import SNAPSHOT_DIR_NAME
from slop_code.common import SUMMARY_FILENAME
from slop_code.entrypoints.commands import judge as judge_module

if TYPE_CHECKING:
    import pytest

PROBLEMS_DIR = Path(__file__).parents[2] / "agent_runner" / "resources"
PROBLEM_CHECKPOINTS = {
    "inventory_cli_debug_problem": 2,
    "tiny_settings_cli_debug_problem": 1,
}


def test_judging_one_problem_keeps_run_solve_rate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rows = []
    for problem, num_checkpoints in PROBLEM_CHECKPOINTS.items():
        for idx in range(1, num_checkpoints + 1):
            checkpoint = f"checkpoint_{idx}"
            snapshot_dir = tmp_path / problem / checkpoint / SNAPSHOT_DIR_NAME
            snapshot_dir.mkdir(parents=True)
            rows.append(
                {
                    "problem": problem,
                    "checkpoint": checkpoint,
                    "idx": idx,
                    "is_last": idx == num_checkpoints,
                    "strict_pass_rate": 1.0,
                    "isolated_pass_rate": 1.0,
                    "core_pass_rate": 1.0,
                }
            )
    (tmp_path / CHECKPOINT_RESULTS_FILENAME).write_text(
        "\n".join(json.dumps(row) for row in rows)
    )
    (tmp_path / CONFIG_FILENAME).write_text(
        yaml.safe_dump(
            {
                "model": {"name": "test-model"},
                "thinking": "none",
                "prompt_path": "test_prompt.jinja",
                "agent": {"type": "test-agent", "version": "v1"},
                "problems": list(PROBLEM_CHECKPOINTS),
            }
        )
    )
    (tmp_path / "environment.yaml").touch()
    rubric_path = tmp_path / "rubric.jsonl"
    rubric_path.touch()

    monkeypatch.setattr(
        judge_module.common,
        "resolve_problem_catalog_root",
        lambda _ctx: PROBLEMS_DIR,
    )
    monkeypatch.setattr(
        judge_module.config_loader, "resolve_environment", lambda _path: None
    )
    monkeypatch.setattr(
        judge_module, "llm_judge_snapshot_batch", lambda **_kwargs: {}
    )
    monkeypatch.setattr(
        judge_module, "create_problem_reports", lambda _dir, _problem: ([], [])
    )
    ctx = cast("Any", SimpleNamespace(obj=SimpleNamespace(verbosity=0)))

    judge_module.judge_evaluate(
        ctx,
        run_dir=tmp_path,
        rubric_path=rubric_path,
        model="test-model",
        problem_names=["tiny_settings_cli_debug_problem"],
    )

    summary = json.loads((tmp_path / SUMMARY_FILENAME).read_text())
    assert summary["checkpoints_solved"] == 3
    assert summary["expected_checkpoints"] == 3
    assert summary["pct_checkpoints_solved"] == 100.0
