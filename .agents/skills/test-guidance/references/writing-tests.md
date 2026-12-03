# Writing harness tests

Test the public entry point and assert on its observable result. Use `tmp_path` for small generated fixtures. A fake at the runtime, provider, or service boundary keeps pure control-flow checks in T1. If the process, shell serialization, or installed tool is the behavior under test, use T2.

Use an explicit fixture to set `SCBENCH_EVALUATOR_LOCKS_ROOT` when a test invokes the harness with a fixture problem. Evaluator inputs in production default to the harness-owned lock catalogue.
