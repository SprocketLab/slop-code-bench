"""Exercise the real audit hooks in a nested pytest process."""

from __future__ import annotations

import os
import shutil
import signal
import subprocess
import sys
import time
from contextlib import suppress
from pathlib import Path

import pytest


@pytest.mark.boundary
def test_isolation_reports_caught_violations(tmp_path: Path) -> None:
    original = tmp_path / "original-home"
    original.mkdir()
    sentinel = original / "sentinel"
    sentinel.write_text("keep")
    outside = tmp_path / "outside"
    outside.write_text("target")
    link = original / "link"
    link.symlink_to(outside)
    shutil.copyfile(
        Path(__file__).with_name("conftest.py"), tmp_path / "conftest.py"
    )
    (tmp_path / "pytest.ini").write_text(
        "[pytest]\nmarkers =\n    boundary: offline boundary tests\n"
    )
    (tmp_path / "test_probe.py").write_text(
        """\
import os
import socket
import subprocess
import sys
from pathlib import Path

import pytest

ORIGINAL = Path("original-home").resolve()


def test_process():
    with pytest.raises(PermissionError):
        subprocess.run([sys.executable, "-c", "raise SystemExit(42)"])


def test_network():
    with pytest.raises(PermissionError):
        with socket.socket(socket.AF_INET):
            pass


@pytest.mark.boundary
def test_original_home_symlink():
    with pytest.raises(PermissionError):
        (ORIGINAL / "link").unlink()


@pytest.mark.boundary
def test_original_home_dir_fd():
    fd = os.open(ORIGINAL, os.O_RDONLY)
    try:
        with pytest.raises(PermissionError):
            os.unlink("sentinel", dir_fd=fd)
    finally:
        os.close(fd)


@pytest.mark.boundary
def test_original_home_open_dir_fd():
    fd = os.open(ORIGINAL, os.O_RDONLY)
    try:
        with pytest.raises(PermissionError):
            os.open("sentinel", os.O_WRONLY | os.O_TRUNC, dir_fd=fd)
    finally:
        os.close(fd)


def test_original_home_open():
    with pytest.raises(PermissionError):
        (ORIGINAL / "sentinel").write_text("blocked")


@pytest.mark.boundary
def test_permitted_boundaries():
    for name in ("HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "XDG_DATA_HOME",
                 "XDG_STATE_HOME", "XDG_RUNTIME_DIR", "SCBENCH_HOME"):
        root = Path(os.environ[name])
        assert root != ORIGINAL
        (root / "test-data").write_text("allowed")
    safe_link = Path.home() / "link"
    safe_link.symlink_to(ORIGINAL / "sentinel")
    safe_link.unlink()
    subprocess.run([sys.executable, "-c", "pass"], check=True)
    with socket.socket(socket.AF_INET) as server:
        server.bind(("127.0.0.1", 0))
"""
    )
    result = subprocess.run(  # noqa: S603 - fixed Python and pytest arguments
        [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "-q"],
        cwd=tmp_path,
        env={
            **os.environ,
            "HOME": str(original),
            "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
            "PYTEST_ADDOPTS": "",
        },
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )

    assert result.returncode == 1, result.stdout + result.stderr
    assert "6 failed, 1 passed" in result.stdout, result.stdout
    assert "T1 process creation: subprocess.Popen" in result.stdout
    assert "T1 network access: socket.__new__" in result.stdout
    assert "Write to original user directory" in result.stdout
    assert sentinel.read_text() == "keep"
    assert link.is_symlink()


@pytest.mark.boundary
def test_fail_on_skip_without_terminal_reporter(tmp_path: Path) -> None:
    shutil.copyfile(
        Path(__file__).with_name("conftest.py"), tmp_path / "conftest.py"
    )
    (tmp_path / "test_probe.py").write_text(
        "import pytest\n\ndef test_skip():\n    pytest.skip('probe')\n"
    )
    result = subprocess.run(  # noqa: S603 - fixed Python and pytest arguments
        [
            sys.executable,
            "-m",
            "pytest",
            "-p",
            "no:terminal",
            "-p",
            "no:cacheprovider",
            "--fail-on-skip",
        ],
        cwd=tmp_path,
        env={
            **os.environ,
            "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
            "PYTEST_ADDOPTS": "",
        },
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )

    assert result.returncode == 1, result.stdout + result.stderr


@pytest.mark.boundary
@pytest.mark.parametrize("terminate", [False, True], ids=["timeout", "sigterm"])
def test_watchdog_reaps_detached_grandchild(
    tmp_path: Path, *, terminate: bool
) -> None:
    ready = tmp_path / "grandchild.pid"
    grandchild_code = """\
import os
import signal
import sys
from pathlib import Path

signal.signal(signal.SIGTERM, signal.SIG_IGN)
ready = Path(sys.argv[1])
pid_file = ready.with_suffix(".tmp")
pid_file.write_text(str(os.getpid()))
pid_file.rename(ready)
signal.pause()
"""
    child_code = """\
import subprocess
import sys

subprocess.Popen(
    [sys.executable, "-c", sys.argv[1], sys.argv[2]], start_new_session=True
).wait()
"""
    watchdog = (
        Path(__file__).resolve().parents[1] / "scripts" / "run_with_timeout.py"
    )
    with subprocess.Popen(  # noqa: S603 - fixed Python and test arguments
        [
            sys.executable,
            str(watchdog),
            "30" if terminate else "3",
            sys.executable,
            "-c",
            child_code,
            grandchild_code,
            str(ready),
        ]
    ) as process:
        try:
            deadline = time.monotonic() + 10
            while not ready.exists() and process.poll() is None:
                assert time.monotonic() < deadline
                time.sleep(0.02)
            pid = int(ready.read_text())
            if terminate:
                process.terminate()

            assert process.wait(timeout=10) == (143 if terminate else 124)
            with pytest.raises(ProcessLookupError):
                os.kill(pid, 0)
        finally:
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=10)
            if ready.exists():
                with suppress(ProcessLookupError):
                    os.kill(int(ready.read_text()), signal.SIGKILL)
