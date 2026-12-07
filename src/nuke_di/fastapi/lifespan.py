import weakref
from collections.abc import AsyncIterator, Callable
from contextlib import ExitStack, asynccontextmanager
from typing import TYPE_CHECKING, Any, Final

from nuke_di.core import Dependencies
from nuke_di.fastapi.bindings import _LOCK
from nuke_di.naming import sname

if TYPE_CHECKING:
    from nuke_di.fastapi.bindings import Binding

_STARTING: Final[set[Dependencies]] = set()


@asynccontextmanager
async def running(container: Dependencies, bindings: list["Binding"]) -> AsyncIterator[None]:
    _reserve(container, bindings)
    await _start(container, bindings)
    try:
        yield
    finally:
        await _stop(container, bindings)


def wrap_lifespan(
    original: Callable[..., Any],
    container: Dependencies,
    bindings: Callable[[], list["Binding"]],
) -> Callable[..., Any]:
    @asynccontextmanager
    async def wrapper(*args: Any, **kwargs: Any) -> AsyncIterator[Any]:
        async with running(container, bindings()), original(*args, **kwargs) as state:
            yield state

    return wrapper


def _reserve(container: Dependencies, bindings: list["Binding"]) -> None:
    with _LOCK:
        if container.connected or container in _STARTING:
            raise RuntimeError("nuke-di clients failed to start: the container is already connected")
        busy = next((binding for binding in bindings if binding.owner is not None), None)
        if busy is not None:
            raise RuntimeError(
                f"nuke-di clients failed to start: {sname(busy.client_class)} is filled for another app that is "
                f"running; apps that share a handler or dependency function run one at a time"
            )
        _STARTING.add(container)
        for binding in bindings:
            binding.owner = container


async def _start(container: Dependencies, bindings: list["Binding"]) -> None:
    try:
        await _connect(container, bindings)
    except BaseException as exc:
        with ExitStack() as stack:
            stack.callback(_release, container, bindings)
            container.flush()
        if isinstance(exc, SystemExit):
            raise RuntimeError(f"nuke-di clients failed to start: {exc}") from exc
        raise
    with _LOCK:
        _STARTING.discard(container)


async def _connect(container: Dependencies, bindings: list["Binding"]) -> None:
    resolved = [(binding, container.resolve(binding.client_class)) for binding in bindings]
    await container.connect()
    with _LOCK:
        for binding, instance in resolved:
            binding.instance = instance
            binding.container = weakref.ref(container)


async def _stop(container: Dependencies, bindings: list["Binding"]) -> None:
    with ExitStack() as stack:
        stack.callback(_release, container, bindings)
        with _LOCK:
            for binding in bindings:
                binding.instance = None
        await container.disconnect()


def _release(container: Dependencies, bindings: list["Binding"]) -> None:
    with _LOCK:
        _STARTING.discard(container)
        for binding in bindings:
            binding.instance = None
            binding.owner = None
