"""
Runnable code blocks from README.md and docs/guide/ executed in isolated subprocesses and checked against their
documented output and lifecycle outcomes.
"""

import os
import re
import shlex
import subprocess
import sys
from collections import Counter
from collections.abc import Callable, Iterable
from importlib.util import find_spec
from pathlib import Path
from typing import Final, NamedTuple

import pytest

from tests.test_docs import CodeBlock, code_blocks, document

TIMEOUT: Final = 30
PYTEST_INI: Final = "[pytest]\nasyncio_mode = auto\npythonpath = .\n"
QUICK_START_IMPORTS: Final = "from quick_start import Database, UserService, handler\n"
SCRUBBED_ENV: Final = frozenset(
    (
        "CONNECT_TIMEOUT_SECONDS",
        "COVERAGE_PROCESS_CONFIG",
        "COVERAGE_PROCESS_START",
        "DISCONNECT_DEADLINE_SECONDS",
        "DISCONNECT_TIMEOUT_SECONDS",
        "PYTEST_ADDOPTS",
        "PYTEST_PLUGINS",
        "PYTHONPATH",
        "PYTHONSAFEPATH",
    )
)
CONNECT_ORDER_EDGES: Final = (
    ("<sec>s  Kafka connected", "<sec>s  Consumer connected"),
    ("<sec>s  Redis connected", "<sec>s  Http connected"),
    ("<sec>s  Consumer connected", "INFO Connected 7 clients in <sec>s"),
    ("<sec>s  Postgres connected", "INFO Connected 7 clients in <sec>s"),
    ("<sec>s  Http connected", "INFO Connected 7 clients in <sec>s"),
)
FASTAPI_LIFESPAN_CHECK: Final = (
    "from fastapi.testclient import TestClient; "
    "from app.api import app\n"
    "with TestClient(app) as client:\n"
    "    assert client.get('/users/42').json() == 'Hello, user-42!'\n"
    "    assert client.get('/me', headers={'X-User-Id': '7'}).json() == 'user-7'\n"
)
IMPORT_CHECK: Final = (
    "import inspect, report; "
    "from nuke_di import DI; "
    "assert not DI.clients; "
    "assert inspect.iscoroutinefunction(report.main); "
    "print('import-ok')"
)


class ModuleBlock(NamedTuple):
    page: str | None
    marker: str
    relative: str


class ScriptCase(NamedTuple):
    case_id: str
    page: str | None
    marker: str
    normalize: Callable[[str], str] | None = None


def normalize_addresses(output: str) -> str:
    return re.sub(r"0x[0-9a-fA-F]+", "0x...", output)


def normalize_seconds(output: str) -> str:
    return re.sub(r"\d+\.\d+s", "<sec>s", output)


def collapse_traceback(output: str) -> str:
    return re.sub(
        r"(Traceback \(most recent call last\):\n)(?:.+\n)+?(?=[A-Z]\w*Error:)",
        r"\1  ...\n",
        output,
    )


def scrubbed_environment() -> dict[str, str]:
    env = {
        name: setting
        for name, setting in os.environ.items()
        if not name.startswith("COV_CORE_") and name not in SCRUBBED_ENV
    }
    env.update(PYTHONUNBUFFERED="1", PYTHONUTF8="1", PYTHON_COLORS="0")
    return env


def find_block(page: str | None, marker: str, language: str = "python") -> tuple[int, CodeBlock]:
    matches = [
        (index, block)
        for index, block in enumerate(code_blocks(document(page)))
        if block.language == language and marker in block.body
    ]
    assert len(matches) == 1, (page, language, marker, len(matches))
    return matches[0]


def console_output(block: CodeBlock) -> str:
    lines = block.body.splitlines()
    assert lines
    assert lines[0].startswith("$ "), lines[0]
    joined = "\n".join(lines[1:])
    return f"{joined}\n"


def assert_clean_stdout(completed: subprocess.CompletedProcess[str], expected: str) -> None:
    assert completed.returncode == 0, completed.stderr
    assert completed.stderr == ""
    assert completed.stdout == expected


def paired_output(page: str | None, marker: str) -> tuple[str, str]:
    index, block = find_block(page, marker)
    following = code_blocks(document(page))[index + 1]
    if following.language == "console":
        return block.body, console_output(following)
    assert following.language == "text", f"unexpected output block language {following.language!r}"
    return block.body, following.body


def write_module(root: Path, relative: str, source: str) -> Path:
    target = root / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(source, encoding="utf-8")
    current = target.parent
    while current != root:
        (current / "__init__.py").touch()
        current = current.parent
    return target


def lay_out_quick_start(root: Path) -> None:
    _, block = find_block(None, "DI.inject(handler)")
    library_source = block.body.replace("asyncio.run(main())\n", "")
    assert library_source != block.body
    write_module(root, "quick_start.py", library_source)


def run_python(
    cwd: Path,
    *args: str,
    merge_stderr: bool = False,
) -> subprocess.CompletedProcess[str]:
    stderr_stream = subprocess.STDOUT if merge_stderr else subprocess.PIPE
    return subprocess.run(  # noqa: S603
        [sys.executable, *args],
        cwd=cwd,
        env=scrubbed_environment(),
        stdout=subprocess.PIPE,
        stderr=stderr_stream,
        text=True,
        encoding="utf-8",
        timeout=TIMEOUT,
        check=False,
    )


def run_pytest(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    ini = cwd / "pytest.ini"
    if not ini.exists():
        ini.write_text(PYTEST_INI, encoding="utf-8")
    return run_python(cwd, "-m", "pytest", "--color=no", *args, merge_stderr=True)


SCRIPT_CASES: Final = (
    ScriptCase("readme-quick-start", None, "DI.inject(handler)"),
    ScriptCase("clients-singleton", "clients", "orders.settings is payments.settings"),
    ScriptCase("clients-dataclass", "clients", "isinstance(checkout, Client)", normalize_addresses),
    ScriptCase("clients-resolution-errors", "clients", "for root in (Checkout, Orders):"),
    ScriptCase("container-thread-safety", "container", "threading.Thread(target=deps.resolve"),
)


@pytest.mark.parametrize("case", SCRIPT_CASES, ids=lambda case: case.case_id)
def test_guide_script_matches_documented_output(case: ScriptCase, tmp_path: Path) -> None:
    source, expected = paired_output(case.page, case.marker)
    script = write_module(tmp_path, "example.py", source)

    completed = run_python(tmp_path, str(script))

    assert completed.returncode == 0, completed.stderr
    assert completed.stderr == ""
    actual = case.normalize(completed.stdout) if case.normalize else completed.stdout
    assert actual == expected


def assert_order(lines: list[str], edges: Iterable[tuple[str, str]]) -> None:
    for before, after in edges:
        assert lines.index(before) < lines.index(after), (before, after, lines)


def test_clients_connect_order(tmp_path: Path) -> None:
    source, expected = paired_output("clients", "# connect_order.py")
    completed = run_python(tmp_path, str(write_module(tmp_path, "connect_order.py", source)), merge_stderr=True)
    assert completed.returncode == 0, completed.stdout

    actual_lines = normalize_seconds(completed.stdout).splitlines()
    assert Counter(actual_lines) == Counter(normalize_seconds(expected).splitlines())
    assert_order(actual_lines, CONNECT_ORDER_EDGES)
    assert actual_lines[-1] == "-- application is running --"


def test_clients_connect_failure_rollback(tmp_path: Path) -> None:
    source, expected = paired_output("clients", "broker kafka-1:9092 is unreachable")
    script = write_module(tmp_path, "connect_failure.py", source)

    completed = run_python(tmp_path, str(script), merge_stderr=True)

    assert completed.returncode == 0, completed.stdout
    assert collapse_traceback(completed.stdout) == expected


def test_testing_guide_override(tmp_path: Path) -> None:
    lay_out_quick_start(tmp_path)
    source, _ = paired_output("testing", "# test_greet.py")
    write_module(tmp_path, "test_greet.py", QUICK_START_IMPORTS + source)

    completed = run_pytest(tmp_path, "-q", "-s", "-p", "no:nuke_di", "test_greet.py")

    assert completed.returncode == 0, completed.stdout
    for line in ("Hello, alice!", "after the block: {}", "Hello, bob!", "2 passed"):
        assert line in completed.stdout
    assert "database: connected" not in completed.stdout


def test_testing_guide_fixtures(tmp_path: Path) -> None:
    lay_out_quick_start(tmp_path)
    source, _ = paired_output("testing", "# test_users.py")
    write_module(tmp_path, "test_users.py", QUICK_START_IMPORTS + source)

    completed = run_pytest(tmp_path, "-q", "test_users.py")

    assert completed.returncode == 1, completed.stdout
    for line in (
        "ERROR at teardown of test_forgets_to_disconnect",
        'the test left the container of the "di" fixture connected',
        "database: connected",
        "3 passed, 1 error",
    ):
        assert line in completed.stdout


def test_readme_entrypoint_module(tmp_path: Path) -> None:
    source, expected = paired_output(None, "# report.py")
    write_module(tmp_path, "report.py", source)

    assert_clean_stdout(run_python(tmp_path, "-m", "report"), expected)
    assert_clean_stdout(run_python(tmp_path, "-c", IMPORT_CHECK), "import-ok\n")


def test_workers_entrypoint_and_wiring(tmp_path: Path) -> None:
    _, clients_block = find_block("workers-and-jobs", "# app/clients.py")
    _, report_block = find_block("workers-and-jobs", "# app/report.py")
    _, wiring_block = find_block("testing", "# test_wiring.py")
    write_module(tmp_path, "app/clients.py", clients_block.body)
    write_module(tmp_path, "app/report.py", report_block.body)
    write_module(tmp_path, "test_wiring.py", wiring_block.body)

    assert_clean_stdout(run_python(tmp_path, "-m", "app.report"), "Report published for today\n")

    wired = run_pytest(tmp_path, "-q", "-p", "no:nuke_di", "test_wiring.py")
    assert wired.returncode == 0, wired.stdout
    assert "1 passed" in wired.stdout


def lay_out_blocks(root: Path, specs: Iterable[ModuleBlock]) -> None:
    for spec in specs:
        _, block = find_block(spec.page, spec.marker)
        write_module(root, spec.relative, block.body)


def require_http_testclient(framework: str) -> None:
    pytest.importorskip(framework)
    if find_spec("httpx2") is None and find_spec("httpx") is None:
        pytest.skip("requires httpx2 or httpx")


def test_workers_explicit_main(tmp_path: Path) -> None:
    _, clients_block = find_block("workers-and-jobs", "# app/clients.py")
    _, cli_block = find_block("workers-and-jobs", "import argparse")
    write_module(tmp_path, "app/clients.py", clients_block.body)
    script = write_module(tmp_path, "run_report.py", cli_block.body)

    assert_clean_stdout(run_python(tmp_path, str(script), "2026-12-05"), "Report published for 2026-12-05\n")


def test_fastapi_guide(tmp_path: Path) -> None:
    require_http_testclient("fastapi")
    _, clients_block = find_block("fastapi", "# app/clients.py")
    _, api_block = find_block("fastapi", "# app/api.py")
    _, test_block = find_block("fastapi", "# tests/test_api.py")
    write_module(tmp_path, "app/clients.py", clients_block.body)
    write_module(tmp_path, "app/api.py", api_block.body)
    write_module(tmp_path, "tests/test_api.py", test_block.body)

    tested = run_pytest(tmp_path, "-q", "-s", "-p", "no:nuke_di", "tests/test_api.py")
    assert tested.returncode == 0, tested.stdout
    assert "1 passed" in tested.stdout
    assert "database: connected" not in tested.stdout
    assert "database: disconnected" not in tested.stdout

    assert_clean_stdout(
        run_python(tmp_path, "-c", FASTAPI_LIFESPAN_CHECK),
        "database: connected\ndatabase: disconnected\n",
    )


def test_asgi_starlette_guide(tmp_path: Path) -> None:
    require_http_testclient("starlette")
    lay_out_blocks(
        tmp_path,
        (
            ModuleBlock("fastapi", "# app/clients.py", "app/clients.py"),
            ModuleBlock("asgi", "# app/starlette_api.py", "app/starlette_api.py"),
            ModuleBlock("asgi", "# tests/test_starlette_api.py", "tests/test_starlette_api.py"),
        ),
    )

    tested = run_pytest(tmp_path, "-q", "-s", "-p", "no:nuke_di", "tests/test_starlette_api.py")
    assert tested.returncode == 0, tested.stdout
    assert "1 passed" in tested.stdout

    _, missing_lifespan = find_block("asgi", "TestClient(app).get('/users/1')", language="console")
    command_lines = missing_lifespan.body.splitlines()
    tokens = shlex.split(command_lines[0].removeprefix("$ "))
    assert tokens[:2] == ["python", "-c"]
    failed = run_python(tmp_path, "-c", tokens[2])
    assert failed.returncode != 0
    assert failed.stderr.splitlines()[-1] == command_lines[-1]


def test_taskiq_guide(tmp_path: Path) -> None:
    pytest.importorskip("taskiq")
    _, clients_block = find_block("fastapi", "# app/clients.py")
    _, tasks_block = find_block("taskiq", "broker = InMemoryBroker()")
    assert tasks_block.body.startswith("# app/tasks.py\n")
    main_source, expected = paired_output("taskiq", "# app/main.py")
    write_module(tmp_path, "app/clients.py", clients_block.body)
    write_module(tmp_path, "app/tasks.py", tasks_block.body)
    write_module(tmp_path, "app/main.py", main_source)

    assert_clean_stdout(run_python(tmp_path, "-m", "app.main"), expected)
