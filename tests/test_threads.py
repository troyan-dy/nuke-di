import asyncio
import sys
import sysconfig
import threading
import time
from collections.abc import Callable
from typing import Any, Final

import pytest

from nuke_di import Client, Dependencies
from tests.sequences import repeated

THREADS = 8
SLEEP = 0.01
_IS_GIL_ENABLED: Final = "_is_gil_enabled"


class Slow(Client):
    instances = 0

    def __init__(self) -> None:
        time.sleep(SLEEP)
        type(self).instances += 1


class Shared(Client):
    def __init__(self, slow: Slow) -> None:
        self.slow = slow


class ConsumerA(Client):
    def __init__(self, shared: Shared) -> None:
        self.shared = shared


class ConsumerB(Client):
    def __init__(self, shared: Shared) -> None:
        self.shared = shared


class ConsumerC(Client):
    def __init__(self, shared: Shared) -> None:
        self.shared = shared


def run_threads(targets: list[Callable[[], Any]]) -> list[Any]:
    barrier = threading.Barrier(len(targets))
    outcomes: list[Any] = [None for _ in targets]

    def run(index: int, target: Callable[[], Any]) -> None:
        barrier.wait()
        try:
            outcomes[index] = target()
        except BaseException as exc:
            outcomes[index] = exc

    threads = [threading.Thread(target=run, args=numbered) for numbered in enumerate(targets)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return outcomes


@pytest.fixture(autouse=True)
def count_instances() -> None:
    Slow.instances = 0


def test_threads_resolving_one_singleton_share_the_instance() -> None:
    deps = Dependencies()

    outcomes = run_threads(repeated([lambda: deps.resolve(ConsumerA)], THREADS))

    assert all(outcome is outcomes[0] for outcome in outcomes)
    assert Slow.instances == 1
    assert deps.clients[Slow] is outcomes[0].shared.slow
    assert deps.clients[ConsumerA] is outcomes[0]
    assert len(deps.clients) == 3


def test_threads_resolving_different_trees_see_no_false_cycle() -> None:
    deps = Dependencies()

    targets = [
        lambda: deps.resolve(ConsumerA),
        lambda: deps.resolve(ConsumerB),
        lambda: deps.resolve(ConsumerC),
    ]
    outcomes = run_threads(repeated(targets, THREADS))

    assert not any(isinstance(outcome, Exception) for outcome in outcomes), outcomes
    shared = outcomes[0].shared
    assert all(outcome.shared is shared for outcome in outcomes)
    assert Slow.instances == 1


def test_threads_injecting_share_the_instance() -> None:
    deps = Dependencies()

    def handler_a(consumer: ConsumerA) -> ConsumerA:
        return consumer

    def handler_b(consumer: ConsumerB, other: ConsumerC) -> ConsumerB:
        return consumer

    targets = [
        lambda: deps.inject(handler_a)(),
        lambda: deps.inject(handler_b)(),
    ]
    outcomes = run_threads(repeated(targets, THREADS))

    assert not any(isinstance(outcome, Exception) for outcome in outcomes), outcomes
    shared = outcomes[0].shared
    assert all(outcome.shared is shared for outcome in outcomes)
    assert Slow.instances == 1


def test_client_resolving_on_its_own_reenters_the_lock() -> None:
    deps = Dependencies()

    class Reentrant(Client):
        def __init__(self) -> None:
            def handler(shared: Shared) -> Shared:
                return shared

            self.shared = deps.inject(handler)()
            self.slow = deps.resolve(Slow)

    targets = [lambda: deps.resolve(Reentrant), lambda: deps.resolve(ConsumerA)]
    outcomes = run_threads(repeated(targets, THREADS))

    assert not any(isinstance(outcome, Exception) for outcome in outcomes), outcomes
    reentrant = outcomes[0]
    assert isinstance(reentrant, Reentrant)
    assert reentrant.shared is outcomes[1].shared
    assert reentrant.slow is reentrant.shared.slow
    assert Slow.instances == 1


def test_override_block_does_not_hold_the_lock() -> None:
    deps = Dependencies()
    resolved: list[ConsumerA] = []

    with deps.override(Slow) as slow:
        thread = threading.Thread(target=lambda: resolved.append(deps.resolve(ConsumerA)))
        thread.start()
        thread.join(timeout=5)
        assert not thread.is_alive(), "resolve() blocked while the override block was open"

    assert resolved[0].shared.slow is slow
    assert Slow.instances == 0


def test_override_blocks_on_different_containers_are_independent() -> None:
    first = Dependencies()
    second = Dependencies()

    def use(deps: Dependencies) -> Slow:
        with deps.override(Slow) as slow:
            consumer = deps.resolve(ConsumerA)
            assert consumer.shared.slow is slow
            time.sleep(SLEEP)
            assert deps.resolve(ConsumerA) is consumer
            return slow

    targets = [lambda: use(first), lambda: use(second)]
    outcomes = run_threads(targets)

    assert not any(isinstance(outcome, Exception) for outcome in outcomes), outcomes
    assert (Slow.instances, first.clients, second.clients) == (0, {}, {})


def test_mock_from_threads_registers_one_replacement() -> None:
    deps = Dependencies()

    outcomes = run_threads(repeated([lambda: deps.mock(Slow)], THREADS))

    assert all(outcome is outcomes[0] for outcome in outcomes)
    assert deps.resolve(ConsumerA).shared.slow is outcomes[0]


def test_flush_from_a_thread_is_serialized_with_resolve() -> None:
    deps = Dependencies()

    outcomes = run_threads(
        [
            lambda: deps.resolve(ConsumerA),
            deps.flush,
            lambda: deps.resolve(ConsumerB),
        ],
    )

    assert not any(isinstance(outcome, Exception) for outcome in outcomes), outcomes
    clients = deps.clients
    for client in clients.values():
        if isinstance(client, ConsumerA | ConsumerB):
            assert client.shared is clients[Shared]
            assert client.shared.slow is clients[Slow]


async def test_connect_waits_for_a_resolve_in_flight() -> None:
    deps = Dependencies()
    started = threading.Event()

    class Waits(Client):
        def __init__(self, slow: Slow) -> None:
            started.set()
            time.sleep(SLEEP)
            self.slow = slow

    thread = threading.Thread(target=deps.resolve, args=(Waits,))
    thread.start()
    started.wait()
    await deps.connect()
    thread.join()

    assert list(deps.clients) == [Slow, Waits]
    await deps.disconnect()


def test_resolve_refused_when_connect_flips_the_flag_while_it_waits(monkeypatch: pytest.MonkeyPatch) -> None:
    deps = Dependencies()
    lock = deps._lock

    class FlipsOnAcquire:
        def __enter__(self) -> None:
            lock.__enter__()
            deps._state = "connecting"

        def __exit__(self, *args: Any) -> None:
            lock.__exit__(*args)

    monkeypatch.setattr(deps, "_lock", FlipsOnAcquire())

    with pytest.raises(RuntimeError, match="already connected"):
        deps.resolve(ConsumerA)
    assert not deps._clients


async def test_resolve_after_a_concurrent_connect_is_refused() -> None:
    deps = Dependencies()
    deps.resolve(ConsumerA)
    loop = asyncio.get_running_loop()

    await deps.connect()
    outcomes = await loop.run_in_executor(None, run_threads, [lambda: deps.resolve(ConsumerB)])

    assert isinstance(outcomes[0], RuntimeError)
    await deps.disconnect()


@pytest.mark.skipif(not sysconfig.get_config_var("Py_GIL_DISABLED"), reason="a build with the GIL")
def test_the_gil_is_off_on_a_free_threaded_build() -> None:
    is_gil_enabled: Callable[[], bool] = getattr(sys, _IS_GIL_ENABLED)
    assert not is_gil_enabled()
