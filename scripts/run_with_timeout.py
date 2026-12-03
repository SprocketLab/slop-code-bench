"""Run a gate command in a separate process group with a wall-clock limit."""

from __future__ import annotations

import argparse
import ctypes
import os
import signal
import subprocess
import sys
import time
from collections import defaultdict
from contextlib import suppress
from types import FrameType


def _signal_group(pid: int, signum: signal.Signals) -> None:
    # macOS can report EPERM for groups whose last member is a zombie.
    with suppress(ProcessLookupError, PermissionError):
        os.killpg(pid, signum)


def _adopt_orphans() -> None:
    if sys.platform == "linux":
        # Become the reaper for orphaned descendants, even across sessions.
        pr_set_child_subreaper = 36
        libc = ctypes.CDLL(None, use_errno=True)
        if libc.prctl(pr_set_child_subreaper, 1, 0, 0, 0) == -1:
            error = ctypes.get_errno()
            raise OSError(error, os.strerror(error))


def _descendant_groups(root: int, groups: set[int]) -> set[int]:
    listing = subprocess.check_output(  # noqa: S603 - fixed ps argv
        ["/bin/ps", "-axo", "pid=,ppid=,pgid="], text=True
    )
    children: dict[int, list[int]] = defaultdict(list)
    process_groups: dict[int, int] = {}
    pending = [root]
    if sys.platform == "linux":
        pending.append(os.getpid())
    for line in listing.splitlines():
        pid, parent, group = map(int, line.split())
        children[parent].append(pid)
        process_groups[pid] = group
        if group in groups:
            pending.append(pid)

    found = set()
    seen = set()
    while pending:
        pid = pending.pop()
        if pid in seen:
            continue
        seen.add(pid)
        if pid in process_groups:
            found.add(process_groups[pid])
        pending.extend(children[pid])
    # Exclude ps, which shares the watchdog's process group.
    return found - {os.getpgrp()}


def _reap_orphans() -> None:
    if sys.platform == "linux":
        with suppress(ChildProcessError):
            while os.waitpid(-1, os.WNOHANG)[0]:
                pass


def _stop_tree(process: subprocess.Popen[bytes]) -> None:
    groups = {process.pid}
    signaled: set[int] = set()
    deadline = time.monotonic() + 1
    while time.monotonic() < deadline:
        process.poll()
        if process.returncode is not None:
            _reap_orphans()
        groups = _descendant_groups(process.pid, groups)
        if not groups:
            return
        for group in groups - signaled:
            _signal_group(group, signal.SIGTERM)
            signaled.add(group)
        time.sleep(0.05)

    groups.update(_descendant_groups(process.pid, groups))
    for group in groups:
        _signal_group(group, signal.SIGKILL)
    process.wait()
    deadline = time.monotonic() + 1
    while time.monotonic() < deadline:
        # Catch any final children adopted as their parents exited.
        _reap_orphans()
        groups = _descendant_groups(process.pid, groups)
        if not groups:
            break
        for group in groups:
            _signal_group(group, signal.SIGKILL)
        time.sleep(0.05)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("seconds", type=int)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if args.seconds <= 0 or not args.command:
        parser.error("provide a positive timeout and a command")

    received = 0

    def handle_signal(signum: int, frame: FrameType | None) -> None:
        nonlocal received
        received = signum

    signal.signal(signal.SIGTERM, handle_signal)
    signal.signal(signal.SIGINT, handle_signal)
    _adopt_orphans()
    deadline = time.monotonic() + args.seconds
    process = subprocess.Popen(  # noqa: S603 - run the caller's explicit argv
        args.command, start_new_session=True
    )
    try:
        while not received and (remaining := deadline - time.monotonic()) > 0:
            with suppress(subprocess.TimeoutExpired):
                status = process.wait(timeout=min(remaining, 0.2))
                return status if status >= 0 else 128 - status
        if received:
            return 128 + received
        print(f"Gate command exceeded {args.seconds}s", file=sys.stderr)
        return 124
    finally:
        _stop_tree(process)


if __name__ == "__main__":
    sys.exit(main())
