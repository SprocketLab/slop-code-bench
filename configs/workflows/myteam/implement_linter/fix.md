Address the targeted review findings in the current workspace. Inspect the
referenced code and make focused improvements. Preserve the specification,
public entrypoints, output formats, errors, and earlier supported behavior.

Rerun the relevant local checks and the complete available local test suite
after the edits. Add focused regression checks for changed behavior where
needed. Fix or revert your edits that introduce regressions. Preserve test
expectations unless the specification demonstrates a test is incorrect, and
explain any such correction. Do not access hidden SCB tests or reference
solutions.

Report actual changes, the exact commands run, their results, and remaining
failures or untested behavior.

Checkpoint task:
{{ task }}

Review findings:
{{ review }}
