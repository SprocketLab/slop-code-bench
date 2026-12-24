Review the current Python implementation and the supplied Ruff diagnostics.
Inspect the actual code. Keep the review short and return at most three
important, actionable findings, ordered by importance.

Focus on duplicated business logic, overly complex functions or deeply nested
branches, dead or unnecessary code, and meaningful lint diagnostics.
Skip cosmetic preferences and speculative abstractions. Use judgment about
whether each lint finding warrants a change. Review duplication and complexity
even if the linter reports no issues.

For each finding, name the file, function or line range, the concrete issue,
and a focused proposed fix that preserves behavior. Include an appropriate
check for the change. Do not edit files or access hidden SCB tests, reference
solutions, or external benchmark answers.

Set needs_changes to true when you have an actionable finding. Otherwise
return an empty findings list and needs_changes false. State any uncertainty
instead of inventing findings.

Checkpoint task:
{{ task }}

Latest implementation and local test results:
{{ implementation_summary }}

Lint report:
{{ lint_report }}
