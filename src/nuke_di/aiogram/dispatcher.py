from contextlib import AsyncExitStack
from typing import Any, Final

from aiogram import Dispatcher

from nuke_di._integration import running
from nuke_di.aiogram.middleware import _Clients
from nuke_di.aiogram.scan import find
from nuke_di.core import DI, Dependencies

_EMIT_STARTUP: Final = "emit_startup"
_EMIT_SHUTDOWN: Final = "emit_shutdown"


def setup(dp: Dispatcher, container: Dependencies = DI) -> None:
    if not isinstance(dp, Dispatcher):
        raise TypeError(f"setup() takes the Dispatcher, not {dp!r}: the routers included into it are covered")
    if isinstance(getattr(dp.emit_startup, "__self__", None), _Lifecycle):
        raise TypeError("setup() was already called for this dispatcher")

    clients = _Clients(dp, container)
    for observer in dp.observers.values():
        observer.middleware.register(clients)

    lifecycle = _Lifecycle(dp, container, clients)
    setattr(dp, _EMIT_STARTUP, lifecycle.startup)
    setattr(dp, _EMIT_SHUTDOWN, lifecycle.shutdown)


class _Lifecycle:
    def __init__(self, dp: Dispatcher, container: Dependencies, clients: _Clients) -> None:
        self.dp = dp
        self.container = container
        self.clients = clients
        self.emit_startup = dp.emit_startup
        self.emit_shutdown = dp.emit_shutdown
        self.stack = AsyncExitStack()

    async def startup(self, *args: Any, **kwargs: Any) -> None:
        found = find(self.dp, self.container, kwargs)
        bindings = list(found.bindings.values())
        await self.stack.enter_async_context(running(self.container, bindings))
        self.clients.found = found
        self.clients.started = True
        try:
            await self.emit_startup(*args, **kwargs, **self.clients.lifecycle())
        except BaseException:
            await self.stop()
            raise

    async def shutdown(self, *args: Any, **kwargs: Any) -> None:
        if not self.clients.started:
            await self.emit_shutdown(*args, **kwargs)
            return
        try:
            await self.emit_shutdown(*args, **self.clients.shutdown_arguments(kwargs))
        except BaseException:
            await self.stop()
            raise
        await self.stop()

    async def stop(self) -> None:
        self.clients.started = False
        await self.stack.aclose()
