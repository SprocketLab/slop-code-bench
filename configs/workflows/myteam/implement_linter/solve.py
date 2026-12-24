"""
type: workflow
description: Implement, then loop targeted lint/review and fixes per checkpoint.
usage: no arguments; checkpoint inputs are supplied by the benchmark adapter
"""

from __future__ import annotations

import json
import shlex
import subprocess
from pathlib import Path
from typing import Any

from myteam.workflows import report_workflow_result
from scb_myteam import as_text
from scb_myteam import load_request
from scb_myteam import needs_changes
from scb_myteam import run_agent

REVIEW_ROUNDS = 3
PROMPTS = Path(__file__).parent
LINTER_COMMAND = [
    "uvx",
    "--from",
    "ruff==0.14.1",
    "ruff",
    "check",
    "--isolated",
    "--no-cache",
    "--select",
    "E9,F,C90,SIM",
    "--config",
    "lint.mccabe.max-complexity=10",
    "--output-format",
    "concise",
    ".",
]


def run_linter(artifacts: Path, index: int) -> dict[str, Any]:
    """Run Ruff and save its complete output outside the scored workspace."""
    result = subprocess.run(  # noqa: S603 - fixed Ruff command above.
        LINTER_COMMAND,
        capture_output=True,
        text=True,
        check=False,
        timeout=180,
    )
    diagnostics = result.stdout + result.stderr
    (artifacts / f"lint-{index}.txt").write_text(diagnostics, encoding="utf-8")
    # Ruff returns 1 for findings and 2 for invocation or configuration errors.
    if result.returncode not in (0, 1):
        raise RuntimeError(
            f"Ruff failed with exit code {result.returncode}; "
            f"see lint-{index}.txt in agent artifacts."
        )
    return {
        "command": shlex.join(LINTER_COMMAND),
        "exit_code": result.returncode,
        "diagnostics": diagnostics[:12000],
        "truncated": len(diagnostics) > 12000,
    }


def main() -> None:
    request = load_request()
    task = request["task"]
    artifacts = Path(request["artifacts_dir"]) / "implement_linter"
    artifacts.mkdir(parents=True, exist_ok=True)
    print("[implement_linter] Implementation started.", flush=True)
    implementation = run_agent(
        prompt=(PROMPTS / "implement.md").read_text(encoding="utf-8"),
        input={"task": task},
        output={"summary": "Describe changes, test commands, and results."},
    )
    lint = run_linter(artifacts, 0)
    history = []
    stop_reason = "review_limit"
    for index in range(1, REVIEW_ROUNDS + 1):
        print(
            f"[implement_linter] Targeted review {index}/{REVIEW_ROUNDS}.",
            flush=True,
        )
        review = run_agent(
            prompt=(PROMPTS / "review.md").read_text(encoding="utf-8"),
            input={
                "task": task,
                "implementation_summary": as_text(implementation.output),
                "lint_report": as_text(lint),
            },
            output={
                "findings": (
                    "At most three findings with file, function/lines, "
                    "issue, proposed fix, and validation; empty if none."
                ),
                "needs_changes": "Boolean: whether fixes are needed.",
            },
        )
        if (
            not isinstance(review.output, dict)
            or "needs_changes" not in review.output
        ):
            raise ValueError("Reviewer must return a needs_changes flag.")
        (artifacts / f"review-{index}.json").write_text(
            as_text(review.output), encoding="utf-8"
        )
        history.append({"round": index, "review": review.output})
        if not needs_changes(review.output):
            stop_reason = "review_clean"
            break
        print(
            f"[implement_linter] Fixing review {index} and rerunning tests.",
            flush=True,
        )
        implementation = run_agent(
            prompt=(PROMPTS / "fix.md").read_text(encoding="utf-8"),
            input={"task": task, "review": as_text(review.output)},
            output={"summary": "Describe fixes and actual test results."},
            session_id=implementation.session_id,
        )
        history[-1]["fix"] = implementation.output
        lint = run_linter(artifacts, index)
    summary = {
        "implementation": implementation.output,
        "reviews": history,
        "final_lint": lint,
        "stop_reason": stop_reason,
    }
    serialized = json.dumps(summary, indent=2, ensure_ascii=False)
    (artifacts / "summary.json").write_text(serialized, encoding="utf-8")
    print(f"[implement_linter] Finished: {stop_reason}.", flush=True)
    report_workflow_result(serialized)


if __name__ == "__main__":
    main()
