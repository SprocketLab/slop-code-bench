"""Offline checks for bounded review/fix rounds and real lint diagnostics."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import yaml

from slop_code.agent_runner.agents.myteam import MyTeamConfig
from slop_code.agent_runner.agents.myteam import scb_myteam
from slop_code.common.workflow import copy_workflow


@pytest.fixture
def workflow(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> SimpleNamespace:
    root = Path(__file__).resolve().parents[3]
    config = MyTeamConfig.model_validate(
        yaml.safe_load(
            (root / "configs/agents/myteam_implement_linter.yaml").read_text()
        )
    )
    bundle = tmp_path / "bundle"
    copy_workflow(root / config.workflow_dir, bundle)
    bridge = ModuleType("scb_myteam")
    bridge.load_request = Mock(
        return_value={
            "task": "Checkpoint specification",
            "artifacts_dir": str(tmp_path / "artifacts"),
        }
    )
    bridge.as_text = scb_myteam.as_text
    bridge.needs_changes = scb_myteam.needs_changes
    bridge.run_agent = Mock()
    workflows = ModuleType("myteam.workflows")
    workflows.report_workflow_result = Mock()
    monkeypatch.setitem(sys.modules, "scb_myteam", bridge)
    monkeypatch.setitem(sys.modules, "myteam.workflows", workflows)
    spec = importlib.util.spec_from_file_location(
        "implement_linter_workflow", bundle / config.workflow_entrypoint
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return SimpleNamespace(
        module=module,
        agent=bridge.run_agent,
        report=workflows.report_workflow_result,
        artifacts=tmp_path / "artifacts/implement_linter",
    )


@pytest.mark.parametrize("fixes", [0, 1, 3])
def test_review_loop_stops_or_fixes_every_requested_round(
    workflow: SimpleNamespace, monkeypatch: pytest.MonkeyPatch, fixes: int
) -> None:
    implementation = SimpleNamespace(
        output={"summary": "Implementation and local checks"},
        session_id="implementation-session",
    )
    responses = [implementation]
    for _ in range(fixes):
        responses.extend(
            [
                SimpleNamespace(
                    output={
                        "findings": ["Concrete issue"],
                        "needs_changes": True,
                    }
                ),
                implementation,
            ]
        )
    if fixes < 3:
        responses.append(
            SimpleNamespace(output={"findings": [], "needs_changes": "false"})
        )
    workflow.agent.side_effect = responses
    lint = Mock(return_value={"exit_code": 0, "diagnostics": ""})
    monkeypatch.setattr(workflow.module, "run_linter", lint)
    workflow.module.main()
    summary = json.loads(workflow.report.call_args.args[0])
    assert summary["stop_reason"] == (
        "review_limit" if fixes == 3 else "review_clean"
    )
    assert lint.call_count == fixes + 1
    assert sum("fix" in r for r in summary["reviews"]) == fixes
    for call in workflow.agent.call_args_list[2::2]:
        assert call.kwargs["session_id"] == "implementation-session"
    assert (
        json.loads((workflow.artifacts / "summary.json").read_text()) == summary
    )


def test_real_linter_reports_python_error(
    workflow: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    (workspace / "solution.py").write_text("print(undefined_name)\n")
    monkeypatch.chdir(workspace)
    # Exercise the same check flags using the installed Ruff for offline tests.
    monkeypatch.setattr(
        workflow.module,
        "LINTER_COMMAND",
        [sys.executable, "-m", "ruff", *workflow.module.LINTER_COMMAND[4:]],
    )
    workflow.artifacts.mkdir(parents=True)
    report = workflow.module.run_linter(workflow.artifacts, 0)
    assert report["exit_code"] == 1
    assert "F821" in report["diagnostics"]
    assert "undefined_name" in report["diagnostics"]
    assert (workflow.artifacts / "lint-0.txt").is_file()


def test_linter_tool_failure_is_not_a_clean_review(
    workflow: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    workflow.agent.return_value = SimpleNamespace(
        output={"summary": "Implemented"}, session_id="implementation-session"
    )
    monkeypatch.setattr(
        workflow.module.subprocess,
        "run",
        Mock(
            return_value=SimpleNamespace(
                returncode=2, stdout="", stderr="Ruff configuration failed"
            )
        ),
    )
    with pytest.raises(RuntimeError, match="Ruff failed"):
        workflow.module.main()
    workflow.agent.assert_called_once()
    workflow.report.assert_not_called()
    assert (
        "configuration failed"
        in (workflow.artifacts / "lint-0.txt").read_text()
    )


def test_malformed_review_fails_explicitly(
    workflow: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    workflow.agent.side_effect = [
        SimpleNamespace(output={"summary": "Implemented"}),
        SimpleNamespace(output=None),
    ]
    monkeypatch.setattr(
        workflow.module, "run_linter", Mock(return_value={"exit_code": 0})
    )
    with pytest.raises(ValueError, match="needs_changes"):
        workflow.module.main()
    workflow.report.assert_not_called()
