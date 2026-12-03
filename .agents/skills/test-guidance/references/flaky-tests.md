# Flaky tests

Reproduce a failure by its pytest node ID and include setup and teardown in the investigation. Compare a run in isolation with one following adjacent tests. Check leaked environment changes, sockets, subprocesses, threads, and assumptions about timing or local services.

Use an explicit ready signal and a bounded wait for a child or server. For a regression involving a timeout, assert what the timeout must terminate and use a generous bound on the assertion itself.
