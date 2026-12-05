import asyncio
from collections.abc import Callable, Coroutine
from typing import TYPE_CHECKING, Any, TypeAlias

from nuke_di._container.registry import ClientClass
from nuke_di.types import Client

if TYPE_CHECKING:
    from nuke_di.core import Dependencies

_ClientStep: TypeAlias = Callable[[ClientClass, Client], Coroutine[Any, Any, None]]


class LifecycleCancellation:
    def __init__(self) -> None:
        self.task = asyncio.current_task()
        self.prior_requests = 0 if self.task is None else self.task.cancelling()

    def group_is_cancelling(self) -> bool:
        return self.task is None or self.task.cancelling() > self.prior_requests

    async def absorb_startup_cancellation(self, error: BaseException) -> asyncio.CancelledError | None:
        task = self.task
        cancels = 0 if task is None else task.cancelling()
        cancellation: asyncio.CancelledError | None = None
        if isinstance(error, BaseExceptionGroup) and task is not None and cancels:
            try:
                await asyncio.sleep(0)
            except asyncio.CancelledError as exc:
                if task.cancelling() > cancels:
                    task.uncancel()
                    task.cancel(*exc.args)
                else:
                    cancellation = exc
        return cancellation

    def requeue(self, cancellation: asyncio.CancelledError | None) -> None:
        task = self.task
        if cancellation is not None and task is not None and self.group_is_cancelling():
            task.uncancel()
            task.cancel(*cancellation.args)


async def in_dependency_order(
    clients: dict[ClientClass, Client],
    waits_for: dict[ClientClass, list[ClientClass]],
    step: _ClientStep,
    prior_cancels: int,
) -> None:
    if prior_cancels:
        await asyncio.sleep(0)
    done = {key: asyncio.Event() for key in clients}

    async with asyncio.TaskGroup() as group:
        for key, client in clients.items():
            group.create_task(_step_when_ready(key, client, step, waits_for, done))


async def _step_when_ready(
    key: ClientClass,
    client: Client,
    step: _ClientStep,
    waits_for: dict[ClientClass, list[ClientClass]],
    done: dict[ClientClass, asyncio.Event],
) -> None:
    pending = waits_for[key]
    if pending:
        waits = (done[other].wait() for other in pending)
        await asyncio.gather(*waits)
    await step(key, client)
    done[key].set()


def dependencies_among(
    container: "Dependencies",
    clients: dict[ClientClass, Client],
) -> dict[ClientClass, list[ClientClass]]:
    registrations = container._clients
    selected = {}
    for key in clients:
        declared = registrations[key].dependencies or ()
        selected[key] = [other for other in declared if other in clients]
    return selected


async def connect_client(
    key: ClientClass,
    client: Client,
    seconds: float,
    connected: dict[ClientClass, Client],
) -> None:
    await within(seconds, client.connect())
    connected[key] = client
    task = asyncio.current_task()
    if task is not None and task.cancelling():
        await asyncio.sleep(0)


async def within(seconds: float, coro: Coroutine[Any, Any, None]) -> None:
    if seconds <= 0:
        coro.close()
        raise TimeoutError
    async with asyncio.timeout(seconds):
        await coro
