Implement the current checkpoint in the existing workspace. Preserve earlier
supported behavior unless the new specification explicitly changes it.

Run existing local tests before editing and record the baseline. Implement
the new requirements and run relevant tests. Add focused local tests for
changed behavior as needed. Record the exact test commands and their results
so the fix agent can rerun them.

Use Python for the implementation. Favor clear names, cohesive functions,
and straightforward control flow.

Use the provided specification and workspace. Do not access hidden SCB
tests, reference solutions, or external benchmark answers.

Checkpoint task:
{{ task }}
