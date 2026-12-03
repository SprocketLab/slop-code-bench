"""Shared test fixtures and isolation for the offline test tiers."""

from __future__ import annotations

import fcntl
import os
import shutil
import socket
import stat
import sys
import tempfile
from contextlib import closing
from contextvars import ContextVar
from functools import cached_property
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

if TYPE_CHECKING:
    from collections.abc import Iterator

# For these audit events, the indices locate the path and optional dir_fd.
_MUTATIONS = {
    "os.chflags": ((0, None),),
    "os.chmod": ((0, 2),),
    "os.chown": ((0, 3),),
    "os.link": ((0, 2), (1, 3)),
    "os.mkdir": ((0, 2),),
    "os.remove": ((0, 1),),
    "os.removexattr": ((0, None),),
    "os.rename": ((0, 2), (1, 3)),
    "os.rmdir": ((0, 1),),
    "os.setxattr": ((0, None),),
    "os.symlink": ((1, 2),),
    "os.truncate": ((0, None),),
    "os.utime": ((0, 3),),
}
_ENTRY_ONLY = {"os.mkdir", "os.remove", "os.rename", "os.rmdir", "os.symlink"}
_PROCESS_EVENTS = {
    "_posixsubprocess.fork_exec",
    "os.exec",
    "os.fork",
    "os.forkpty",
    "os.posix_spawn",
    "os.spawn",
    "os.startfile",
    "os.startfile/2",
    "os.system",
    "pty.spawn",
    "subprocess.Popen",
}
_USER_DIRS = {
    "HOME": "home",
    "XDG_CACHE_HOME": "cache",
    "XDG_CONFIG_HOME": "config",
    "XDG_DATA_HOME": "data",
    "XDG_STATE_HOME": "state",
    "XDG_RUNTIME_DIR": "runtime",
    "SCBENCH_HOME": "scbench",
}
_NETWORK_CONTROL = {
    "socket.connect",
    "socket.bind",
    "socket.sendto",
    "socket.sendmsg",
}
_WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND


class IsolationError(PermissionError):
    """A test attempted an operation outside its isolation boundary."""


def _fd_path(fd: int) -> Path:
    if sys.platform == "darwin":
        return Path(
            os.fsdecode(
                fcntl.fcntl(fd, fcntl.F_GETPATH, bytes(1024)).split(b"\0", 1)[0]
            )
        )
    return Path(f"/proc/self/fd/{fd}").readlink()


class Isolation:
    def __init__(
        self,
        original_dirs: set[Path],
        temporary_root: Path,
        original_docker_config: Path,
    ) -> None:
        self.original_dirs = original_dirs
        self.temporary_root = temporary_root
        self.original_docker_config = original_docker_config
        self.is_t1 = False
        self.violations: list[str] = []
        self.skipped_tests = 0

    @cached_property
    def live_docker_config(self) -> Path:
        config = self.temporary_root / "docker-live"
        config.mkdir(mode=0o700)
        source = self.original_docker_config
        if (source / "config.json").is_file():
            shutil.copyfile(source / "config.json", config / "config.json")
        if (source / "contexts").is_dir():
            shutil.copytree(source / "contexts", config / "contexts")
        return config

    def deny(self, message: str) -> None:
        self.violations.append(message)
        raise IsolationError(message)

    def protect_path(
        self,
        raw_path: Any,
        fd: int | None = None,
        *,
        follow_symlink: bool = True,
    ) -> None:
        try:
            if isinstance(raw_path, int):
                mode = os.fstat(raw_path).st_mode
                if not (stat.S_ISREG(mode) or stat.S_ISDIR(mode)):
                    return
                path = _fd_path(raw_path)
            else:
                path = Path(os.fsdecode(raw_path))
                if not path.is_absolute() and fd not in (None, -1):
                    path = _fd_path(fd) / path
            # Resolve the entry's parent as well as its target. Removing or
            # replacing a symlink mutates the entry even if its target is safe.
            entry = path.parent.resolve() / path.name
            candidates = (entry, path.resolve()) if follow_symlink else (entry,)
        except (OSError, RuntimeError, ValueError):
            self.deny("Could not resolve a filesystem mutation for isolation")
            return
        for candidate in candidates:
            if candidate.is_relative_to(self.temporary_root):
                continue
            if any(
                candidate.is_relative_to(root) for root in self.original_dirs
            ):
                self.deny(f"Write to original user directory: {candidate}")

    def audit(self, event: str, args: tuple[Any, ...]) -> None:
        if self.is_t1:
            if event in _PROCESS_EVENTS:
                self.deny(f"T1 process creation: {event}")
            if (
                event in _NETWORK_CONTROL
                or (
                    event == "socket.__new__"
                    and args[1] in (socket.AF_INET, socket.AF_INET6)
                )
                or event.startswith(
                    (
                        "socket.getaddrinfo",
                        "socket.gethost",
                        "socket.getnameinfo",
                    )
                )
            ):
                self.deny(f"T1 network access: {event}")
        if event == "open" and args[2] & _WRITE_FLAGS:
            self.protect_path(args[0], _open_dir_fd.get())
        for path_index, fd_index in _MUTATIONS.get(event, ()):
            self.protect_path(
                args[path_index],
                args[fd_index] if fd_index is not None else None,
                follow_symlink=event not in _ENTRY_ONLY,
            )


_isolation: Isolation | None = None
_open_dir_fd: ContextVar[int | None] = ContextVar("open_dir_fd", default=None)
_original_open = os.open


def _open_with_dir_fd(
    path: Any, flags: int, mode: int = 0o777, *, dir_fd: int | None = None
) -> int:
    token = _open_dir_fd.set(dir_fd)
    try:
        return _original_open(path, flags, mode, dir_fd=dir_fd)
    finally:
        _open_dir_fd.reset(token)


def _audit(event: str, args: tuple[Any, ...]) -> None:
    if _isolation is not None:
        _isolation.audit(event, args)


sys.addaudithook(_audit)


@pytest.hookimpl(wrapper=True, tryfirst=True)
def pytest_sessionstart(session: pytest.Session) -> Iterator[None]:
    global _isolation
    original_docker_config = Path(
        os.environ.get("DOCKER_CONFIG") or Path.home() / ".docker"
    ).resolve()
    original_dirs = {Path.home().resolve()}
    original_dirs.add(original_docker_config)
    original_dirs.update(
        Path(value).resolve()
        for name in _USER_DIRS
        if (value := os.environ.get(name))
    )
    temporary_data = tempfile.TemporaryDirectory(prefix="scb-pytest-")
    session.config.add_cleanup(temporary_data.cleanup)
    root = Path(temporary_data.name).resolve()
    patch = pytest.MonkeyPatch()
    session.config.add_cleanup(patch.undo)
    patch.setattr(sys, "dont_write_bytecode", True)
    patch.setattr(os, "open", _open_with_dir_fd)
    for name, dirname in _USER_DIRS.items():
        path = root / dirname
        path.mkdir(mode=0o700)
        patch.setenv(name, str(path))
    patch.setenv("LITELLM_LOCAL_MODEL_COST_MAP", "True")
    docker_config = root / "docker"
    docker_config.mkdir(mode=0o700)
    patch.setenv("DOCKER_CONFIG", str(docker_config))
    _isolation = Isolation(original_dirs, root, original_docker_config)
    return (yield)


@pytest.hookimpl(wrapper=True, tryfirst=True)
def pytest_runtest_protocol(
    item: pytest.Item, nextitem: pytest.Item | None
) -> Iterator[bool]:
    assert _isolation is not None
    live = item.get_closest_marker("live")
    _isolation.is_t1 = not (item.get_closest_marker("boundary") or live)
    try:
        with pytest.MonkeyPatch.context() as patch:
            if live:
                patch.setenv(
                    "DOCKER_CONFIG", str(_isolation.live_docker_config)
                )
            return (yield)
    finally:
        _isolation.is_t1 = False


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(
    item: pytest.Item, call: pytest.CallInfo[Any]
) -> Iterator[pytest.TestReport]:
    report = yield
    assert _isolation is not None
    if _isolation.violations:
        details = "\n".join(dict.fromkeys(_isolation.violations))
        _isolation.violations.clear()
        if not report.failed:
            report.outcome = "failed"
            report.longrepr = details
    return report


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--fail-on-skip",
        action="store_true",
        help="Fail if a selected test skips",
    )


def pytest_runtest_logreport(report: pytest.TestReport) -> None:
    assert _isolation is not None
    if report.skipped and not hasattr(report, "wasxfail"):
        _isolation.skipped_tests += 1


@pytest.hookimpl(tryfirst=True)
def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    global _isolation
    reporter = session.config.pluginmanager.get_plugin("terminalreporter")
    if _isolation is not None and _isolation.violations:
        if reporter is not None:
            for message in dict.fromkeys(_isolation.violations):
                reporter.write_line(message, red=True)
        session.exitstatus = pytest.ExitCode.TESTS_FAILED
    if (
        session.config.getoption("--fail-on-skip")
        and _isolation is not None
        and _isolation.skipped_tests
    ):
        if reporter is not None:
            reporter.write_line(
                "The gate requires zero skipped tests", red=True
            )
        session.exitstatus = pytest.ExitCode.TESTS_FAILED
    _isolation = None


@pytest.fixture(scope="session")
def skip_if_no_docker() -> None:
    """Require a working Docker daemon for selected live tests."""
    from docker.errors import DockerException
    from requests.exceptions import RequestException

    from slop_code.execution.docker_runtime import docker_client

    try:
        with closing(docker_client()) as client:
            client.ping()
    except (DockerException, RequestException) as exc:
        pytest.fail(
            f"Live tests require a reachable Docker daemon ({type(exc).__name__})"
        )


@pytest.fixture
def fixture_evaluator_locks(monkeypatch: pytest.MonkeyPatch) -> None:
    root = Path(__file__).parent / "evaluator_locks"
    monkeypatch.setenv("SCBENCH_EVALUATOR_LOCKS_ROOT", str(root))
