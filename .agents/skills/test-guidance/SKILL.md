---
name: test-guidance
description: Write, tier, debug, or maintain tests for the slop-code-bench harness and its offline proof gate.
---

Use the existing pytest tiers for harness tests:

- T1 is unmarked. Exercise the Python API with in-process inputs and temporary data.
- T2 uses `@pytest.mark.boundary` for real local processes, Git, loopback, and filesystem integration.
- T3 uses `@pytest.mark.live` for Docker and external services. Docker tests explicitly request `skip_if_no_docker`, which fails when the daemon is missing.

Read the reference that fits the change:

- [Writing tests](references/writing-tests.md) for choosing assertions and fixtures.
- [Boundary tests](references/boundary-tests.md) for real local processes, sockets, and Docker.
- [Flaky tests](references/flaky-tests.md) for reproducing timing and isolation failures.
- [Suite maintenance](references/suite-maintenance.md) for gate operation and timing.
- [Golden files](references/golden-files.md) for reviewing expected scoring output.

Read [AGENTS.md](../../../AGENTS.md) before using fixture or snapshot inputs. Use the [run-tests skill](../run-tests/SKILL.md) when evaluating a benchmark problem through the harness.
