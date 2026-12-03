"""Run a gate command in a separate process group with a wall-clock limit."""

from __future__ import annotations

import argparse
import os
import signal
import subprocess
import sys
import time
from contextlib import suppress
from types import FrameType


def _signal_group(pid: int, signum: signal.Signals) -> None:
    with suppress(ProcessLookupError):
        os.killpg(pid, signum)


def _stop_group(process: subprocess.Popen[bytes]) -> None:
    _signal_group(process.pid, signal.SIGTERM)
    deadline = time.monotonic() + 1
    while time.monotonic() < deadline:
        process.poll()
        try:
            os.killpg(process.pid, 0)
        except ProcessLookupError:
            break
        time.sleep(0.05)
    _signal_group(process.pid, signal.SIGKILL)
    process.wait()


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
        _stop_group(process)


if __name__ == "__main__":
    sys.exit(main())
