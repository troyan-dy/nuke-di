import asyncio
import contextlib
import logging
import re
from collections.abc import Iterator
from typing import Any

import pytest

from nuke_di import Client, ConnectError, Dependencies, DependenciesSettings
from tests.sequences import single
from tests.test_resolve import chain

WITHIN_DEADLINE = 0.5


class Probe:
    def __init__(self) -> None:
        self.events: list[str] = []
        self.running = 0
        self.peak = 0

    def reset(self) -> None:
        self.events = []
        self.running = 0
        self.peak = 0

    async def run(self, event: str) -> None:
        self.events.append(f"{event}:start")
        self.running += 1
        self.peak = max(self.peak, self.running)
        try:
            await asyncio.sleep(0.01)
        except BaseException:
            self.running -= 1
            raise
        self.running -= 1
        self.events.append(f"{event}:end")

    def before(self, first: str, second: str) -> bool:
        return self.events.index(f"{first}:end") < self.events.index(f"{second}:start")


probe = Probe()


@pytest.fixture(autouse=True)
def reset_probe() -> Iterator[None]:
    probe.reset()
    yield


class Tracked(Client):
    async def connect(self) -> None:
        await probe.run(f"connect:{type(self).__name__}")

    async def disconnect(self) -> None:
        await probe.run(f"disconnect:{type(self).__name__}")


class Postgres(Tracked): ...


class Redis(Tracked): ...


class Payments(Tracked):
    def __init__(self, pg: Postgres) -> None:
        self.pg = pg


class Checkout(Tracked):
    def __init__(self, pg: Postgres, payments: Payments) -> None:
        self.pg = pg
        self.payments = payments


async def test_independent_clients_connect_concurrently() -> None:
    dep = Dependencies()
    dep.resolve(Postgres)
    dep.resolve(Redis)

    async with dep:
        assert probe.peak == 2


async def test_dependency_connects_before_consumer() -> None:
    dep = Dependencies()
    dep.resolve(Checkout)

    async with dep:
        assert probe.before("connect:Postgres", "connect:Payments")
        assert probe.before("connect:Payments", "connect:Checkout")


async def test_consumer_disconnects_before_dependency() -> None:
    dep = Dependencies()
    dep.resolve(Checkout)

    async with dep:
        ...

    assert probe.before("disconnect:Checkout", "disconnect:Payments")
    assert probe.before("disconnect:Payments", "disconnect:Postgres")


async def test_independent_clients_disconnect_concurrently() -> None:
    dep = Dependencies()
    dep.resolve(Postgres)
    dep.resolve(Redis)

    async with dep:
        probe.peak = 0

    assert probe.peak == 2


class Mocked(Client): ...


class UsesMock(Tracked):
    def __init__(self, mocked: Mocked) -> None:
        self.mocked = mocked


async def test_consumer_of_a_mock_waits_for_nothing() -> None:
    dep = Dependencies()
    dep.mock(Mocked)
    dep.resolve(UsesMock)
    dep.resolve(Postgres)

    async with dep:
        assert probe.peak == 2


class Broken(Client):
    async def connect(self) -> None:
        raise RuntimeError("boom")


class Slow(Client):
    cancelled = False

    async def connect(self) -> None:
        try:
            await asyncio.sleep(10)
        except asyncio.CancelledError:
            Slow.cancelled = True
            raise


class AfterSlow(Tracked):
    def __init__(self, slow: Slow) -> None:
        self.slow = slow


async def test_failure_cancels_the_clients_still_connecting() -> None:
    dep = Dependencies()
    dep.resolve(Broken)
    dep.resolve(AfterSlow)

    with pytest.raises(ConnectError, match="Broken") as exc_info:
        await dep.connect()

    assert isinstance(exc_info.value.__cause__, RuntimeError)
    assert Slow.cancelled
    assert not probe.events


class Signals:
    def __init__(self) -> None:
        self.consumer_connected = asyncio.Event()
        self.kafka_disconnected = asyncio.Event()

    def reset(self) -> None:
        self.consumer_connected = asyncio.Event()
        self.kafka_disconnected = asyncio.Event()


signals = Signals()


@pytest.fixture(autouse=True)
def reset_signals() -> None:
    signals.reset()


class Database(Client):
    async def connect(self) -> None:
        await signals.consumer_connected.wait()


class Kafka(Client):
    async def disconnect(self) -> None:
        signals.kafka_disconnected.set()


class Repository(Client):
    def __init__(self, db: Database) -> None:
        self.db = db

    async def disconnect(self) -> None:
        await signals.kafka_disconnected.wait()


class Consumer(Client):
    def __init__(self, kafka: Kafka) -> None:
        self.kafka = kafka

    async def connect(self) -> None:
        signals.consumer_connected.set()


async def test_client_connects_without_waiting_for_an_unrelated_slow_one() -> None:
    dep = Dependencies()
    dep.resolve(Repository)
    dep.resolve(Consumer)

    async with asyncio.timeout(1):
        await dep.connect()
    await dep.disconnect()


async def test_client_disconnects_without_waiting_for_an_unrelated_slow_one() -> None:
    dep = Dependencies()
    dep.resolve(Repository)
    dep.resolve(Consumer)
    signals.consumer_connected.set()
    await dep.connect()

    async with asyncio.timeout(1):
        await dep.disconnect()


class SlowConsumer(Client):
    def __init__(self, kafka: Kafka) -> None:
        self.kafka = kafka
        self.cancelled = False

    async def connect(self) -> None:
        try:
            await asyncio.sleep(10)
        except asyncio.CancelledError:
            self.cancelled = True
            raise


class FailsLater(Client):
    async def connect(self) -> None:
        await asyncio.sleep(0.01)
        raise RuntimeError("boom")


async def test_failure_cancels_a_client_connecting_in_another_branch() -> None:
    dep = Dependencies()
    consumer = dep.resolve(SlowConsumer)
    dep.resolve(FailsLater)

    with pytest.raises(ConnectError, match="FailsLater"):
        await dep.connect()

    assert consumer.cancelled
    assert signals.kafka_disconnected.is_set()


class Blocked(Tracked):
    def __init__(self, broken: Broken) -> None:
        self.broken = broken


async def test_consumer_of_a_failed_client_never_starts() -> None:
    dep = Dependencies()
    dep.resolve(Blocked)

    with pytest.raises(ConnectError, match="Broken"):
        await dep.connect()

    assert "connect:Blocked:start" not in probe.events


class FailsToDisconnect(Tracked):
    def __init__(self, pg: Postgres) -> None:
        self.pg = pg

    async def disconnect(self) -> None:
        await probe.run("disconnect:FailsToDisconnect")
        raise RuntimeError("boom")


async def test_failed_disconnect_still_releases_its_dependencies() -> None:
    dep = Dependencies()
    dep.resolve(FailsToDisconnect)

    async with dep:
        ...

    assert probe.before("disconnect:FailsToDisconnect", "disconnect:Postgres")


async def test_long_chain_connects_and_disconnects(monkeypatch: pytest.MonkeyPatch) -> None:
    connected: list[Client] = []
    disconnected: list[Client] = []

    async def connect(client: Client) -> None:
        connected.append(client)

    async def disconnect(client: Client) -> None:
        disconnected.append(client)

    monkeypatch.setattr(Client, "connect", connect)
    monkeypatch.setattr(Client, "disconnect", disconnect)
    classes = chain(2000)
    dep = Dependencies()
    dep.resolve(classes[-1])

    async with dep:
        assert [type(client) for client in connected] == classes

    assert disconnected == list(reversed(connected))


async def test_progress_in_the_client_records(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG, logger="nuke_di")
    dep = Dependencies()
    dep.resolve(Checkout)

    async with dep:
        ...

    messages = [record.getMessage() for record in caplog.records if " client " in record.getMessage()]
    prefixes = [re.sub(r" in 0\.0.*", " in 0.0", message) for message in messages]
    assert prefixes == [
        "Connecting client Postgres (0/3 connected)",
        "Connected client Postgres in 0.0",
        "Connecting client Payments (1/3 connected)",
        "Connected client Payments in 0.0",
        "Connecting client Checkout (2/3 connected)",
        "Connected client Checkout in 0.0",
        "Disconnecting client Checkout (0/3 disconnected)",
        "Disconnected client Checkout in 0.0",
        "Disconnecting client Payments (1/3 disconnected)",
        "Disconnected client Payments in 0.0",
        "Disconnecting client Postgres (2/3 disconnected)",
        "Disconnected client Postgres in 0.0",
    ]
    assert messages[1].endswith("s (1/3 connected)")
    assert messages[5].endswith("s (3/3 connected)")
    assert messages[11].endswith("s (3/3 disconnected)")


class CancelsItself(Client):
    async def connect(self) -> None:
        raise asyncio.CancelledError


class AfterCancelled(Tracked):
    def __init__(self, dependency: CancelsItself) -> None:
        self.dependency = dependency


async def test_client_cancelling_its_own_connect_fails_the_connect() -> None:
    dep = Dependencies()
    dep.resolve(AfterCancelled)

    async with asyncio.timeout(1):
        with pytest.raises(ConnectError, match=r"^CancelsItself\.connect\(\) raised CancelledError$"):
            await dep.connect()

    assert not probe.events


class HangsOnDisconnect(Tracked):
    def __init__(self, pg: Postgres) -> None:
        self.pg = pg

    async def disconnect(self) -> None:
        await probe.run("disconnect:HangsOnDisconnect")
        await asyncio.sleep(10)


async def test_timed_out_disconnect_still_releases_its_dependencies() -> None:
    dep = Dependencies(settings=DependenciesSettings(disconnect_timeout=0.05))
    dep.resolve(HangsOnDisconnect)
    await dep.connect()

    async with asyncio.timeout(1):
        await dep.disconnect()

    assert probe.before("disconnect:HangsOnDisconnect", "disconnect:Postgres")


class HangingBottom(Tracked):
    async def disconnect(self) -> None:
        await probe.run("disconnect:HangingBottom")
        await asyncio.sleep(10)


class HangingMiddle(Tracked):
    def __init__(self, bottom: HangingBottom) -> None:
        self.bottom = bottom

    async def disconnect(self) -> None:
        await probe.run("disconnect:HangingMiddle")
        await asyncio.sleep(10)


class HangingTop(Tracked):
    def __init__(self, middle: HangingMiddle) -> None:
        self.middle = middle

    async def disconnect(self) -> None:
        await probe.run("disconnect:HangingTop")
        await asyncio.sleep(10)


async def test_deadline_bounds_a_chain_of_hung_disconnects(caplog: pytest.LogCaptureFixture) -> None:
    dep = Dependencies(settings=DependenciesSettings(disconnect_timeout=0.2, disconnect_deadline=0.3))
    dep.resolve(HangingTop)
    await dep.connect()

    loop = asyncio.get_running_loop()
    started = loop.time()
    with caplog.at_level(logging.ERROR, logger="nuke_di"):
        await dep.disconnect()

    assert loop.time() - started < WITHIN_DEADLINE
    assert "disconnect:HangingBottom:start" not in probe.events
    errors = [
        "HangingTop did not disconnect within 0.2s (DISCONNECT_TIMEOUT_SECONDS)",
        "HangingMiddle did not disconnect before DISCONNECT_DEADLINE_SECONDS ran out (0.3s)",
        "Skipped disconnecting 1 client after DISCONNECT_DEADLINE_SECONDS (0.3s): HangingBottom",
    ]
    missing = [error for error in errors if error not in caplog.text]
    assert not missing


async def test_zero_deadline_skips_every_client(caplog: pytest.LogCaptureFixture) -> None:
    dep = Dependencies(settings=DependenciesSettings(disconnect_deadline=0))
    dep.resolve(Checkout)
    await dep.connect()

    with caplog.at_level(logging.ERROR, logger="nuke_di"):
        await dep.disconnect()

    assert not any(event.startswith("disconnect:") for event in probe.events)
    record = single(record for record in caplog.records if "Skipped" in record.getMessage())
    assert (record.levelno, record.getMessage()) == (
        logging.ERROR,
        "Skipped disconnecting 3 clients after DISCONNECT_DEADLINE_SECONDS (0s): Checkout, Payments, Postgres",
    )
    assert dep.connected is False

    await dep.connect()
    await dep.disconnect()


class HangsAlone(Tracked):
    async def disconnect(self) -> None:
        await probe.run(f"disconnect:{type(self).__name__}")
        await asyncio.sleep(10)


async def test_deadline_bounds_the_rollback_of_a_failed_connect() -> None:
    dep = Dependencies(settings=DependenciesSettings(disconnect_timeout=10, disconnect_deadline=0.05))
    dep.resolve(HangsAlone)
    dep.resolve(FailsLater)

    loop = asyncio.get_running_loop()
    started = loop.time()
    with pytest.raises(ConnectError, match="FailsLater"):
        await dep.connect()

    assert loop.time() - started < WITHIN_DEADLINE
    assert "disconnect:HangsAlone:start" in probe.events


async def test_deadline_shorter_than_the_timeout_names_the_deadline(caplog: pytest.LogCaptureFixture) -> None:
    dep = Dependencies(settings=DependenciesSettings(disconnect_timeout=10, disconnect_deadline=0.05))
    dep.resolve(HangsOnDisconnect)
    await dep.connect()

    with caplog.at_level(logging.ERROR, logger="nuke_di"):
        async with asyncio.timeout(1):
            await dep.disconnect()

    assert "HangsOnDisconnect did not disconnect before DISCONNECT_DEADLINE_SECONDS ran out (0.05s)" in caplog.text
    assert "DISCONNECT_TIMEOUT_SECONDS" not in caplog.text


async def test_deadline_not_reached_changes_nothing(caplog: pytest.LogCaptureFixture) -> None:
    dep = Dependencies(settings=DependenciesSettings(disconnect_deadline=1))
    dep.resolve(Checkout)
    await dep.connect()

    with caplog.at_level(logging.DEBUG, logger="nuke_di"):
        await dep.disconnect()

    assert probe.before("disconnect:Checkout", "disconnect:Payments")
    assert probe.before("disconnect:Payments", "disconnect:Postgres")
    assert "DISCONNECT_DEADLINE_SECONDS" not in caplog.text


async def test_infinite_deadline_leaves_the_timeout_alone(caplog: pytest.LogCaptureFixture) -> None:
    dep = Dependencies(settings=DependenciesSettings(disconnect_timeout=0.05, disconnect_deadline=float("inf")))
    dep.resolve(HangsOnDisconnect)
    await dep.connect()

    with caplog.at_level(logging.ERROR, logger="nuke_di"):
        async with asyncio.timeout(1):
            await dep.disconnect()

    assert "HangsOnDisconnect did not disconnect within 0.05s (DISCONNECT_TIMEOUT_SECONDS)" in caplog.text
    assert "DISCONNECT_DEADLINE_SECONDS" not in caplog.text


async def test_deadline_longer_than_the_chain_of_timeouts_cuts_nothing(caplog: pytest.LogCaptureFixture) -> None:
    dep = Dependencies(settings=DependenciesSettings(disconnect_timeout=0.05, disconnect_deadline=1))
    dep.resolve(HangingTop)
    await dep.connect()

    with caplog.at_level(logging.ERROR, logger="nuke_di"):
        async with asyncio.timeout(1):
            await dep.disconnect()

    assert probe.before("disconnect:HangingTop", "disconnect:HangingMiddle")
    assert probe.before("disconnect:HangingMiddle", "disconnect:HangingBottom")
    assert "DISCONNECT_DEADLINE_SECONDS" not in caplog.text


async def test_cancellation_before_the_deadline_still_propagates(caplog: pytest.LogCaptureFixture) -> None:
    dep = Dependencies(settings=DependenciesSettings(disconnect_timeout=10, disconnect_deadline=5))
    dep.resolve(HangsOnDisconnect)
    await dep.connect()

    with caplog.at_level(logging.ERROR, logger="nuke_di"):
        task = asyncio.create_task(dep.disconnect())
        await asyncio.sleep(0.01)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    assert "disconnect:HangsOnDisconnect:start" in probe.events
    assert "disconnect:Postgres:start" not in probe.events
    assert "DISCONNECT_DEADLINE_SECONDS" not in caplog.text
    assert dep.connected is False


class OutlivesItsTimeout(Tracked):
    async def disconnect(self) -> None:
        await probe.run("disconnect:OutlivesItsTimeout")
        try:
            await asyncio.sleep(10)
        except asyncio.CancelledError:
            await asyncio.sleep(10)


async def test_cancellation_after_the_deadline_still_reports_the_skipped_clients(
    caplog: pytest.LogCaptureFixture,
) -> None:
    dep = Dependencies(settings=DependenciesSettings(disconnect_timeout=10, disconnect_deadline=0.05))
    dep.resolve(OutlivesItsTimeout)
    dep.resolve(HangingMiddle)
    await dep.connect()

    with caplog.at_level(logging.ERROR, logger="nuke_di"):
        task = asyncio.create_task(dep.disconnect())
        await asyncio.sleep(0.2)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    assert "Skipped disconnecting 1 client after DISCONNECT_DEADLINE_SECONDS (0.05s): HangingBottom" in caplog.text
    assert dep.connected is False


class SlowToStop(Tracked):
    def __init__(self, pg: Postgres) -> None:
        self.pg = pg

    async def disconnect(self) -> None:
        await probe.run("disconnect:SlowToStop")
        await asyncio.sleep(0.05)
        probe.events.append("disconnect:SlowToStop:done")


class QuickToStop(Tracked):
    def __init__(self, pg: Postgres) -> None:
        self.pg = pg


async def test_dependency_disconnects_after_every_consumer() -> None:
    dep = Dependencies()
    dep.resolve(QuickToStop)
    dep.resolve(SlowToStop)

    async with dep:
        ...

    assert probe.events.index("disconnect:SlowToStop:done") < probe.events.index("disconnect:Postgres:start")
    assert probe.before("disconnect:QuickToStop", "disconnect:Postgres")


class SlowToStart(Client):
    async def connect(self) -> None:
        await asyncio.sleep(0.05)
        probe.events.append("connect:SlowToStart:done")


class NeedsBoth(Tracked):
    def __init__(self, pg: Postgres, slow: SlowToStart) -> None:
        self.slow = slow
        self.pg = pg


async def test_client_connects_after_every_dependency() -> None:
    dep = Dependencies()
    dep.resolve(NeedsBoth)

    async with dep:
        assert probe.events.index("connect:SlowToStart:done") < probe.events.index("connect:NeedsBoth:start")
        assert probe.before("connect:Postgres", "connect:NeedsBoth")


class Waits(Tracked):
    def __init__(self, slow: Slow) -> None:
        self.slow = slow


async def test_cancelled_connect_cancels_the_clients_waiting_for_dependencies() -> None:
    dep = Dependencies()
    dep.resolve(Waits)
    dep.resolve(Postgres)

    task = asyncio.create_task(dep.connect())
    await asyncio.sleep(0.05)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    assert dep.connected is False
    assert "connect:Waits:start" not in probe.events


@contextlib.contextmanager
def _counted_tasks() -> Iterator[list[int]]:
    loop = asyncio.get_running_loop()
    created: list[int] = []
    original_factory = loop.get_task_factory()

    def count_tasks(
        running_loop: asyncio.AbstractEventLoop,
        coro: Any,
        **kwargs: Any,
    ) -> asyncio.Task[Any]:
        created.append(1)
        return asyncio.Task(coro, loop=running_loop, **kwargs)

    loop.set_task_factory(count_tasks)
    try:
        yield created
    finally:
        loop.set_task_factory(original_factory)


async def test_connect_spawns_one_task_per_client_and_deduplicates_edges() -> None:
    log: list[str] = []

    class Leaf(Client):
        async def connect(self) -> None:
            log.append("connect:Leaf")

        async def disconnect(self) -> None:
            log.append("disconnect:Leaf")

    class Twin(Client):
        def __init__(self, first: Leaf, second: Leaf) -> None:
            self.first = first
            self.second = second

        async def connect(self) -> None:
            log.append("connect:Twin")

        async def disconnect(self) -> None:
            log.append("disconnect:Twin")

    class Failing(Client):
        async def connect(self) -> None:
            raise RuntimeError("boom")

    dep = Dependencies()
    dep.resolve(Twin)
    dep.resolve(Failing)

    with _counted_tasks() as created, pytest.raises(ConnectError, match="Failing"):
        await dep.connect()

    assert log == ["connect:Leaf", "connect:Twin", "disconnect:Twin", "disconnect:Leaf"]
    assert len(created) == 5
