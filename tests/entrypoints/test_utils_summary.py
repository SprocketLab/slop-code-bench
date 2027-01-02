from __future__ import annotations

import json
from pathlib import Path

import pytest
from rich.console import Console

from slop_code.common import SUMMARY_FILENAME
from slop_code.entrypoints.utils import count_expected_checkpoints
from slop_code.entrypoints.utils import display_and_save_summary


def test_display_and_save_summary_uses_new_composite_formulas(tmp_path):
    results_file = tmp_path / "checkpoint_results.jsonl"
    rows = [
        {
            "problem": "prob1",
            "idx": 1,
            "strict_pass_rate": 1.0,
            "isolated_pass_rate": 1.0,
            "verbosity": 0.6,
            "erosion": 0.6,
        },
        {
            "problem": "prob1",
            "idx": 2,
            "strict_pass_rate": 1.0,
            "isolated_pass_rate": 1.0,
            "verbosity": 0.3,
            "erosion": 0.4,
        },
    ]
    results_file.write_text("\n".join(json.dumps(r) for r in rows) + "\n")

    config = {
        "model": {"name": "test-model"},
        "thinking": "none",
        "prompt_path": "test_prompt.jinja",
        "agent": {"type": "test-agent", "version": "v1"},
    }
    console = Console(record=True)

    summary = display_and_save_summary(
        results_file, tmp_path, config, console, expected_checkpoints=2
    )

    assert summary is not None
    expected_first = 0.6
    expected_second = 0.3
    assert summary.verbosity.mean == pytest.approx(
        (expected_first + expected_second) / 2
    )
    assert summary.erosion.mean == pytest.approx(0.5)
    assert summary.erosion.count == 2

    saved = json.loads((tmp_path / SUMMARY_FILENAME).read_text())
    assert saved["verbosity"]["mean"] == summary.verbosity.mean
    assert saved["erosion"]["mean"] == summary.erosion.mean

    rendered = console.export_text()
    assert "Mean verbosity score" in rendered
    assert "Mean erosion score" in rendered


# This problem has two checkpoints.
PROBLEMS_DIR = Path(__file__).parents[1] / "agent_runner" / "resources"
PROBLEM = "inventory_cli_debug_problem"


@pytest.mark.parametrize(
    ("one_shot", "expected"),
    [
        ({}, 2),
        ({"one_shot": {"enabled": False}}, 2),
        ({"one_shot": {"enabled": True, "prefix": ""}}, 1),
    ],
)
def test_count_expected_checkpoints_one_shot(one_shot, expected):
    config = {"problems": [PROBLEM], **one_shot}

    assert count_expected_checkpoints(config, PROBLEMS_DIR) == expected


def test_solved_one_shot_run_reports_full_solve_rate(tmp_path):
    results_file = tmp_path / "checkpoint_results.jsonl"
    row = {
        "problem": PROBLEM,
        "checkpoint": "checkpoint_2",
        "idx": 2,
        "is_last": True,
        "strict_pass_rate": 1.0,
        "isolated_pass_rate": 1.0,
        "core_pass_rate": 1.0,
    }
    results_file.write_text(json.dumps(row) + "\n")
    config = {
        "model": {"name": "test-model"},
        "thinking": "none",
        "prompt_path": "test_prompt.jinja",
        "agent": {"type": "test-agent", "version": "v1"},
        "problems": [PROBLEM],
        "one_shot": {"enabled": True},
    }

    summary = display_and_save_summary(
        results_file,
        tmp_path,
        config,
        Console(record=True),
        count_expected_checkpoints(config, PROBLEMS_DIR),
    )

    assert summary is not None
    assert summary.pct_problems_solved == 100.0
    assert summary.pct_checkpoints_solved == 100.0
