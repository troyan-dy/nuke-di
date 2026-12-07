import os
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from typing import NamedTuple
from xml.parsers import expat

import pytest

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
NAMES = sorted(path.parent.name for path in EXAMPLES.glob("*/__init__.py"))
TIMEOUT = 60
CONFIGURATION = frozenset(
    (
        "DATABASE_URL",
        "DEBUG",
        "OUTBOX_POLL_SECONDS",
        "POOL_SIZE",
        "SERVICE_DB",
        "SQLITE_PATH",
        "CONNECT_TIMEOUT_SECONDS",
        "DISCONNECT_DEADLINE_SECONDS",
        "DISCONNECT_TIMEOUT_SECONDS",
    )
)


def environment(**extra: str) -> dict[str, str]:
    settings = os.environ.items()
    env = {name: setting for name, setting in settings if inherited(name)}
    env.update(PYTHONUNBUFFERED="1", **extra)
    return env


def inherited(name: str) -> bool:
    return not name.startswith("COV_CORE_") and name not in CONFIGURATION


def test_every_example_has_a_readme() -> None:
    assert NAMES
    for name in NAMES:
        assert (EXAMPLES / name / "README.md").is_file(), name


def test_every_example_is_listed() -> None:
    index = (EXAMPLES / "README.md").read_text(encoding="utf-8")

    assert [name for name in NAMES if f"]({name}/)" not in index] == []


def _testcase_classes(report: Path) -> list[str]:
    classes: list[str] = []

    def on_start(name: str, attrs: dict[str, str]) -> None:
        if name == "testcase":
            classes.append(attrs["classname"])

    parser = expat.ParserCreate()
    parser.StartElementHandler = on_start
    parser.Parse(report.read_bytes(), True)
    return classes


def test_example_tests_pass(tmp_path: Path) -> None:
    report = tmp_path / "examples.xml"
    completed = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", f"--junitxml={report}", *NAMES],
        cwd=EXAMPLES,
        env=environment(),
        capture_output=True,
        text=True,
        timeout=TIMEOUT * 2,
        check=False,
    )

    assert completed.returncode == 0, completed.stdout + completed.stderr
    tested = {name.split(".", 1)[0] for name in _testcase_classes(report)}
    assert set(NAMES) <= tested


class Program(NamedTuple):
    module: str
    args: tuple[str, ...] = ()
    env: dict[str, str] | None = None
    exit_code: int = 0
    output: tuple[str, ...] = ()


def run(
    module: str,
    *args: str,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    extra = env or {}
    return subprocess.run(
        [sys.executable, "-m", module, *args],
        cwd=EXAMPLES,
        env=environment(**extra),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        timeout=TIMEOUT,
        check=False,
    )


PROGRAMS = (
    Program("hello.main", output=("database: connected", "Hello, user-42!", "database: disconnected")),
    Program("plain_script.seed", env={"SQLITE_PATH": "{tmp}/seed.sqlite3"}, output=("seed: 5 customers in ",)),
    Program("settings.show", output=("show: one Settings for everyone: True",)),
    Program("settings.show", env={"POOL_SIZE": "0"}, exit_code=1, output=("POOL_SIZE must be at least 1, got 0",)),
    Program("dataclass_clients.main", output=("placed order 1",)),
    Program("startup_failures.connect_error", output=("connected: False",)),
    Program(
        "startup_failures.connect_timeout",
        env={"CONNECT_TIMEOUT_SECONDS": "1"},
        output=("ConnectTimeoutError: Search did not connect within 1s (CONNECT_TIMEOUT_SECONDS)",),
    ),
    Program(
        "startup_failures.job",
        exit_code=1,
        output=(
            "postgres: disconnected",
            "ConnectError: Kafka.connect() raised OSError: broker kafka-1:9092 is unreachable",
        ),
    ),
    Program(
        "startup_failures.resolution",
        output=("CircularDependencyError: Circular dependency: Orders -> Payments -> Orders",),
    ),
    Program(
        "startup_failures.broken_job",
        exit_code=1,
        output=('"url" of "Cache.__init__" is str, which is not a client (resolving checkout -> Checkout -> Cache)',),
    ),
    Program("testing.main", output=("registered user 4",)),
    Program("testing.jobs.reminders", output=("reminders: 2 users",)),
    Program(
        "service_layout.jobs.cleanup",
        env={"SERVICE_DB": "{tmp}/service.db"},
        output=("cleanup: deleted 0 sent outbox rows older than 7 days",),
    ),
)


def in_tmp(env: dict[str, str], tmp_path: Path) -> dict[str, str]:
    settings = env.items()
    return {name: setting.format(tmp=tmp_path) for name, setting in settings}


def command_line(program: Program) -> str:
    return " ".join([program.module, *program.args])


@pytest.mark.parametrize("program", PROGRAMS, ids=command_line)
def test_program(program: Program, tmp_path: Path) -> None:
    env = in_tmp(program.env, tmp_path) if program.env else {}
    completed = run(program.module, *program.args, env=env)

    assert completed.returncode == program.exit_code, completed.stdout
    for line in program.output:
        assert line in completed.stdout


class Running:
    def __init__(
        self,
        module: str,
        *args: str,
        env: dict[str, str] | None = None,
    ) -> None:
        extra = env or {}
        self.process = subprocess.Popen(
            [sys.executable, "-m", module, *args],
            cwd=EXAMPLES,
            env=environment(**extra),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        self.lines: list[str] = []
        self._reader = threading.Thread(target=self._read, daemon=True)
        self._reader.start()

    @property
    def output(self) -> str:
        return "".join(self.lines)

    def wait_for(self, text: str) -> None:
        deadline = time.monotonic() + TIMEOUT
        while text not in self.output:
            finished = not self._reader.is_alive()
            if text in self.output:
                return
            if finished or time.monotonic() > deadline:
                pytest.fail(f"{text!r} never appeared in:\n{self.output}")
            time.sleep(0.05)

    def stop(self, signum: signal.Signals = signal.SIGINT) -> int:
        self.process.send_signal(signum)
        exit_code = self.process.wait(timeout=TIMEOUT)
        self._reader.join(timeout=TIMEOUT)
        return exit_code

    def _read(self) -> None:
        assert self.process.stdout is not None
        for line in self.process.stdout:
            self.lines.append(line)


@contextmanager
def running(
    module: str,
    *args: str,
    env: dict[str, str] | None = None,
) -> Generator[Running, None, None]:
    program = Running(module, *args, env=env)
    try:
        yield program
    finally:
        if program.process.poll() is None:
            program.process.kill()
            program.process.wait()


@pytest.mark.skipif(sys.platform == "win32", reason="the example handles SIGTERM on POSIX")
def test_service_layout_worker(tmp_path: Path) -> None:
    with running("service_layout.workers.outbox", env={"SERVICE_DB": str(tmp_path / "service.db")}) as relay:
        relay.wait_for("outbox: relaying")
        assert relay.stop(signal.SIGTERM) == 0

    assert "outbox: stopped" in relay.output
