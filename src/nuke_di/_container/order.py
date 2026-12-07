import asyncio
import sysconfig
import traceback
from collections.abc import Callable, Coroutine
from pathlib import Path
from typing import TYPE_CHECKING, Any, TypeAlias

from nuke_di._container.registry import ClientClass
from nuke_di.types import Client

if TYPE_CHECKING:
    from nuke_di.core import Dependencies

_ClientStep: TypeAlias = Callable[[ClientClass, Client], Coroutine[Any, Any, None]]
_PACKAGE_ROOT = Path(__file__).resolve().parents[1]
_PATHS = sysconfig.get_paths()
_STDLIB = Path(_PATHS["stdlib"]).resolve()
_PLATSTDLIB = Path(_PATHS["platstdlib"]).resolve()
_SKIP_ROOTS = (_PACKAGE_ROOT, _STDLIB, _PLATSTDLIB)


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


class _OrderGate:
    def __init__(
        self,
        clients: dict[ClientClass, Client],
        waits_for: dict[ClientClass, list[ClientClass]],
    ) -> None:
        self.remaining: dict[ClientClass, int] = {}
        self.dependents: dict[ClientClass, list[ClientClass]] = {key: [] for key in clients}
        self.ready: dict[ClientClass, asyncio.Event] = {}
        for key in clients:
            blockers = set(waits_for[key])
            self.remaining[key] = len(blockers)
            if blockers:
                self.ready[key] = asyncio.Event()
                self._link_blockers(key, blockers)

    def release(self, key: ClientClass) -> None:
        for consumer in self.dependents[key]:
            left = self.remaining[consumer] - 1
            self.remaining[consumer] = left
            if left == 0:
                self.ready[consumer].set()

    async def run(self, key: ClientClass, client: Client, step: _ClientStep) -> None:
        if self.remaining[key]:
            await self.ready[key].wait()
        await step(key, client)
        self.release(key)

    def _link_blockers(self, key: ClientClass, blockers: set[ClientClass]) -> None:
        for blocker in blockers:
            self.dependents[blocker].append(key)


async def in_dependency_order(
    clients: dict[ClientClass, Client],
    waits_for: dict[ClientClass, list[ClientClass]],
    step: _ClientStep,
    prior_cancels: int,
) -> None:
    if prior_cancels:
        await asyncio.sleep(0)
    gate = _OrderGate(clients, waits_for)

    async with asyncio.TaskGroup() as group:
        for key, client in clients.items():
            group.create_task(gate.run(key, client, step))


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


def timeout_location(exc: TimeoutError) -> str | None:
    cause = exc.__context__
    if not isinstance(cause, BaseException) or cause.__traceback__ is None:
        return None
    frames = []
    for frame in traceback.extract_tb(cause.__traceback__):
        resolved = Path(frame.filename).resolve()
        if not any(resolved.is_relative_to(root) for root in _SKIP_ROOTS):
            frames.append(frame)
    if not frames:
        return None
    deepest = frames[-1]
    return f"{Path(deepest.filename).name}:{deepest.lineno} in {deepest.name}"
