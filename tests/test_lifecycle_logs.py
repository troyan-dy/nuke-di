import asyncio
import logging
import re
import sys
import sysconfig
from pathlib import Path
from types import FunctionType

import pytest

from nuke_di import Client, ConnectError, ConnectTimeoutError, Dependencies, DependenciesSettings
from nuke_di._container.order import BudgetTimeoutError
from tests.sequences import single


class Postgres(Client):
    async def connect(self) -> None:
        await asyncio.sleep(0.05)

    async def disconnect(self) -> None:
        await asyncio.sleep(0.02)


class Redis(Client): ...


class Payments(Client):
    def __init__(self, pg: Postgres) -> None:
        self.pg = pg


class Broken(Client):
    async def connect(self) -> None:
        await asyncio.sleep(0.01)
        raise RuntimeError("boom")


class Untouched(Client):
    touched = False

    async def connect(self) -> None:
        Untouched.touched = True

    async def disconnect(self) -> None:
        Untouched.touched = True


async def test_zero_timeout_expires_before_the_client_runs(caplog: pytest.LogCaptureFixture) -> None:
    Untouched.touched = False
    dep = Dependencies(settings=DependenciesSettings(connect_timeout=0))
    dep.resolve(Untouched)
    with pytest.raises(ConnectTimeoutError) as exc_info:
        await dep.connect()
    assert isinstance(exc_info.value.__cause__, TimeoutError)
    assert Untouched.touched is False
    assert "Untouched did not connect within 0s (CONNECT_TIMEOUT_SECONDS)" in caplog.text

    dep = Dependencies(settings=DependenciesSettings(disconnect_timeout=0))
    dep.resolve(Untouched)
    await dep.connect()
    Untouched.touched = False
    await dep.disconnect()
    assert Untouched.touched is False
    assert "Untouched did not disconnect within 0s (DISCONNECT_TIMEOUT_SECONDS)" in caplog.text


async def test_startup_summary(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG, logger="nuke_di")
    dep = Dependencies()
    dep.resolve(Payments)
    dep.resolve(Redis)

    async with dep:
        ...

    summaries = (record for record in caplog.records if record.getMessage().startswith("Connected 3 clients"))
    summary = single(summaries)
    postgres = single(
        record for record in caplog.records if record.getMessage().startswith("Connected client Postgres ")
    )
    duration = summary.__dict__["duration"]
    assert summary.levelno == logging.INFO
    assert summary.getMessage() == f"Connected 3 clients in {duration:.2f}s"
    assert 0 < postgres.__dict__["duration"] <= duration
    assert summary.name == "nuke_di"


async def test_startup_summary_singular(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="nuke_di")
    dep = Dependencies()
    dep.resolve(Redis)

    async with dep:
        ...

    assert "Connected 1 client in 0." in caplog.text


async def test_empty_container_logs_no_summary(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="nuke_di")
    dep = Dependencies()

    async with dep:
        ...

    assert "Connected" not in caplog.text


async def test_failed_connect_logs_no_summary(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="nuke_di")
    dep = Dependencies()
    dep.resolve(Broken)

    with pytest.raises(ConnectError):
        await dep.connect()

    assert "Connected" not in caplog.text


async def test_slow_client_warning(caplog: pytest.LogCaptureFixture) -> None:
    dep = Dependencies(settings=DependenciesSettings(connect_timeout=0.09))
    dep.resolve(Postgres)
    dep.resolve(Redis)

    async with dep:
        ...

    warning = single(record for record in caplog.records if record.levelno == logging.WARNING)
    assert warning.getMessage().startswith("Client Postgres took 0.0")
    assert warning.getMessage().endswith("s to connect, more than half of CONNECT_TIMEOUT_SECONDS (0.09s)")
    assert warning.__dict__["client"] == "Postgres"


async def test_records_carry_structured_fields(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG, logger="nuke_di")
    dep = Dependencies()
    dep.resolve(Payments)

    async with dep:
        ...

    connected = single(
        record for record in caplog.records if record.getMessage().startswith("Connected client Payments")
    )
    assert connected.__dict__["client"] == "Payments"
    assert not hasattr(connected, "layer")
    assert connected.__dict__["duration"] >= 0

    for record in caplog.records:
        named = re.search(r"client (\w+)", record.getMessage())
        if named is not None:
            assert record.__dict__["client"] == named[1], record.getMessage()


async def test_failure_records_carry_client(caplog: pytest.LogCaptureFixture) -> None:
    dep = Dependencies()
    dep.resolve(Broken)

    with pytest.raises(ConnectError):
        await dep.connect()

    error = single(record for record in caplog.records if record.levelno == logging.ERROR)
    assert error.__dict__["client"] == "Broken"


async def test_connect_timeout_reports_user_await_point(caplog: pytest.LogCaptureFixture) -> None:
    gate = asyncio.Event()

    async def wait_for_broker() -> None:
        await gate.wait()

    class SlowConnect(Client):
        async def connect(self) -> None:
            await wait_for_broker()

    dep = Dependencies(settings=DependenciesSettings(connect_timeout=0.02))
    dep.resolve(SlowConnect)

    with caplog.at_level(logging.ERROR, logger="nuke_di"), pytest.raises(ConnectTimeoutError) as exc_info:
        await dep.connect()

    expected = "test_lifecycle_logs.py:"
    assert expected in str(exc_info.value) and " in wait_for_broker)" in str(exc_info.value)
    assert " in wait_for_broker)" in caplog.text


async def test_disconnect_timeout_reports_user_await_point(caplog: pytest.LogCaptureFixture) -> None:
    gate = asyncio.Event()

    async def flush_pool() -> None:
        await gate.wait()

    class SlowDisconnect(Client):
        async def disconnect(self) -> None:
            await flush_pool()

    dep = Dependencies(settings=DependenciesSettings(disconnect_timeout=0.02, disconnect_deadline=1.0))
    dep.resolve(SlowDisconnect)
    await dep.connect()
    with caplog.at_level(logging.ERROR, logger="nuke_di"):
        await dep.disconnect()
    assert "DISCONNECT_TIMEOUT_SECONDS) (waiting at test_lifecycle_logs.py:" in caplog.text
    assert " in flush_pool)" in caplog.text


async def test_disconnect_deadline_reports_user_await_point(caplog: pytest.LogCaptureFixture) -> None:
    gate = asyncio.Event()

    async def flush_pool() -> None:
        await gate.wait()

    class SlowDisconnect(Client):
        async def disconnect(self) -> None:
            await flush_pool()

    dep = Dependencies(settings=DependenciesSettings(disconnect_timeout=1.0, disconnect_deadline=0.02))
    dep.resolve(SlowDisconnect)
    await dep.connect()
    with caplog.at_level(logging.ERROR, logger="nuke_di"):
        await dep.disconnect()
    assert "DISCONNECT_DEADLINE_SECONDS ran out (0.02s) (waiting at test_lifecycle_logs.py:" in caplog.text


async def test_zero_disconnect_deadline_reports_skipped_clients(caplog: pytest.LogCaptureFixture) -> None:
    class First(Client): ...

    class Second(Client):
        def __init__(self, first: First) -> None:
            self.first = first

    dep = Dependencies(settings=DependenciesSettings(disconnect_deadline=0))
    dep.resolve(Second)
    await dep.connect()
    with caplog.at_level(logging.ERROR, logger="nuke_di"):
        await dep.disconnect()
    expected = "Skipped disconnecting 2 clients after DISCONNECT_DEADLINE_SECONDS (0s): Second, First"
    assert expected in caplog.text


async def test_timeout_without_user_frame_or_transformed_cancellation(
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    gate = asyncio.Event()

    class StdlibHung(Client):
        async def connect(self) -> None: ...

    dep = Dependencies(settings=DependenciesSettings(connect_timeout=0.02))
    client = dep.resolve(StdlibHung)
    monkeypatch.setattr(client, "connect", gate.wait)

    with pytest.raises(ConnectTimeoutError) as exc_info:
        await dep.connect()
    assert str(exc_info.value) == "StdlibHung did not connect within 0.02s (CONNECT_TIMEOUT_SECONDS)"

    class SuppressesCancelContext(Client):
        async def connect(self) -> None:
            try:
                await gate.wait()
            except asyncio.CancelledError:
                raise TimeoutError("replaced") from None

    dep = Dependencies(settings=DependenciesSettings(connect_timeout=0.02))
    dep.resolve(SuppressesCancelContext)
    with caplog.at_level(logging.ERROR, logger="nuke_di"), pytest.raises(ConnectTimeoutError) as suppressed:
        await dep.connect()
    assert "(waiting at test_lifecycle_logs.py:" in str(suppressed.value)
    assert " in connect)" in str(suppressed.value)


async def test_timeout_location_keeps_site_packages_frames() -> None:
    purelib = sysconfig.get_path("purelib")
    assert purelib is not None

    async def wait_template(self: Client) -> None:
        await asyncio.Event().wait()

    installed_path = str(Path(purelib) / "orders" / "pool.py")
    wait_here = FunctionType(wait_template.__code__.replace(co_filename=installed_path), {"asyncio": asyncio})
    installed_client = type("InstalledClient", (Client,), {"connect": wait_here})
    dep = Dependencies(settings=DependenciesSettings(connect_timeout=0.02))
    dep.resolve(installed_client)
    with pytest.raises(ConnectTimeoutError, match=r"\(waiting at pool\.py:\d+ in wait_template\)"):
        await dep.connect()


async def test_driver_timeout_is_reported_as_client_error_not_budget_timeout() -> None:
    gate = asyncio.Event()

    class DirectTimeout(Client):
        async def connect(self) -> None:
            raise TimeoutError("driver")

    class WaitForTimeout(Client):
        async def connect(self) -> None:
            await asyncio.wait_for(gate.wait(), timeout=0.01)

    for client_cls in (DirectTimeout, WaitForTimeout):
        dep = Dependencies(settings=DependenciesSettings(connect_timeout=1.0))
        dep.resolve(client_cls)
        with pytest.raises(ConnectError, match="raised TimeoutError") as excinfo:
            await dep.connect()
        assert not isinstance(excinfo.value, ConnectTimeoutError)
        assert isinstance(excinfo.value.__cause__, TimeoutError)


async def test_driver_timeout_in_disconnect_logs_exception_instead_of_limit(
    caplog: pytest.LogCaptureFixture,
) -> None:
    class BrokenPool(Client):
        async def disconnect(self) -> None:
            raise TimeoutError("pool busy")

    dep = Dependencies(settings=DependenciesSettings(disconnect_timeout=1.0))
    dep.resolve(BrokenPool)
    await dep.connect()
    with caplog.at_level(logging.ERROR, logger="nuke_di"):
        await dep.disconnect()
    assert "BrokenPool.disconnect() raised TimeoutError: pool busy" in caplog.text
    assert "DISCONNECT_TIMEOUT_SECONDS" not in caplog.text


async def test_timeout_location_ignores_unrelated_context() -> None:
    def broken_helper() -> int:
        return int("x")

    def raise_after_value_error() -> None:
        try:
            broken_helper()
        except ValueError:
            raise TimeoutError("driver") from None

    class ValueErrorBeforeTimeout(Client):
        async def connect(self) -> None:
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                raise_after_value_error()

    dep = Dependencies(settings=DependenciesSettings(connect_timeout=0.02))
    dep.resolve(ValueErrorBeforeTimeout)
    with pytest.raises(ConnectTimeoutError) as excinfo:
        await dep.connect()
    assert " in broken_helper)" not in str(excinfo.value)
    assert "(waiting at test_lifecycle_logs.py:" in str(excinfo.value)
    assert " in raise_after_value_error)" in str(excinfo.value)


@pytest.mark.parametrize("bad_name", ["<frozen example>", ""])
async def test_timeout_location_skips_frozen_frames_and_empty_traceback(bad_name: str) -> None:
    async def bad_wait() -> None:
        await asyncio.Event().wait()

    wait_bad = FunctionType(bad_wait.__code__.replace(co_filename=bad_name), {"asyncio": asyncio})

    class BadFrameClient(Client):
        async def connect(self) -> None:
            await wait_bad()

    dep = Dependencies(settings=DependenciesSettings(connect_timeout=0.02))
    dep.resolve(BadFrameClient)
    with pytest.raises(ConnectTimeoutError) as excinfo:
        await dep.connect()
    assert "<frozen example>" not in str(excinfo.value) and " in connect)" in str(excinfo.value)
    assert BudgetTimeoutError().location() is None


async def test_timeout_location_keeps_base_interpreter_site_packages() -> None:
    base_purelib = sysconfig.get_path("purelib", vars={"base": sys.base_prefix, "platbase": sys.base_exec_prefix})
    assert base_purelib is not None

    async def wait_template(self: Client) -> None:
        await asyncio.Event().wait()

    installed_path = str(Path(base_purelib) / "orders" / "base_pool.py")
    wait_here = FunctionType(wait_template.__code__.replace(co_filename=installed_path), {"asyncio": asyncio})
    dep = Dependencies(settings=DependenciesSettings(connect_timeout=0.02))
    dep.resolve(type("BaseInstalledClient", (Client,), {"connect": wait_here}))
    with pytest.raises(ConnectTimeoutError, match=r"\(waiting at base_pool\.py:\d+ in wait_template\)"):
        await dep.connect()


async def test_disconnect_survives_path_resolve_errors(
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    disconnected: list[str] = []

    class Sibling(Client):
        async def disconnect(self) -> None:
            disconnected.append("sibling")

    class SlowDisconnect(Client):
        async def disconnect(self) -> None:
            await asyncio.Event().wait()

    dep = Dependencies(settings=DependenciesSettings(disconnect_timeout=0.02, disconnect_deadline=1.0))
    dep.resolve(Sibling)
    dep.resolve(SlowDisconnect)
    await dep.connect()

    def failing_resolve(self: Path, strict: bool = False) -> Path:
        raise OSError("unreadable path")

    monkeypatch.setattr(Path, "resolve", failing_resolve)
    with caplog.at_level(logging.ERROR, logger="nuke_di"):
        await dep.disconnect()
    assert disconnected == ["sibling"]
    assert "SlowDisconnect did not disconnect within 0.02s (DISCONNECT_TIMEOUT_SECONDS)" in caplog.text
    assert "(waiting at " not in caplog.text
