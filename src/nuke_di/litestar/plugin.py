from collections.abc import AsyncIterator, Iterator
from contextlib import AsyncExitStack, asynccontextmanager

from litestar import Litestar, Router
from litestar.config.app import AppConfig
from litestar.di import Provide
from litestar.handlers import BaseRouteHandler
from litestar.plugins import InitPlugin
from litestar.routes import HTTPRoute

from nuke_di._integration import Binding, Framework, running
from nuke_di.core import DI, Dependencies
from nuke_di.litestar.handlers import _Clients

_LITESTAR = Framework(
    name="Litestar",
    not_started="{client} was not started with the app: register its handler when the app is created",
    not_connected="{client} is not connected: start the app with its lifespan, e.g. `with TestClient(app)`",
)


class ClientPlugin(InitPlugin):
    def __init__(self, container: Dependencies = DI) -> None:
        self.container = container

    def on_app_init(self, app_config: AppConfig) -> AppConfig:
        if any(isinstance(existing, _Lifespan) for existing in app_config.lifespan):
            raise TypeError("ClientPlugin was already added to this app")
        bindings = _bind_handlers(app_config, self.container)
        _provide(app_config, bindings)
        lifespan = _Lifespan(self.container, list(bindings.values()))
        app_config.lifespan.insert(0, lifespan)
        app_config.on_shutdown.append(lifespan.disconnect)
        return app_config


class _Lifespan:
    def __init__(self, container: Dependencies, bindings: list[Binding]) -> None:
        self.container = container
        self.bindings = bindings
        self.stack = AsyncExitStack()

    @asynccontextmanager
    async def __call__(self, app: Litestar) -> AsyncIterator[None]:
        await self.stack.enter_async_context(running(self.container, self.bindings))
        yield

    async def disconnect(self) -> None:
        await self.stack.aclose()


def _route_handlers(app_config: AppConfig) -> Iterator[BaseRouteHandler]:
    for route in Router(path="/", route_handlers=app_config.route_handlers).routes:
        if isinstance(route, HTTPRoute):
            yield from route.route_handlers
        else:
            yield route.route_handler


def _bind_handlers(app_config: AppConfig, container: Dependencies) -> dict[str, Binding]:
    clients = _Clients(app_config.dependencies)
    for handler in _route_handlers(app_config):
        clients.add_handler(handler)
    found = clients.found.items()
    return {name: Binding(client_class, container, _LITESTAR) for name, client_class in found}


def _provide(app_config: AppConfig, bindings: dict[str, Binding]) -> None:
    provided = {name: Provide(binding.get) for name, binding in bindings.items()}
    app_config.dependencies = {**provided, **app_config.dependencies}
