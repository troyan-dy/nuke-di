from collections.abc import Callable
from typing import Any, ClassVar

from fastapi import APIRouter
from fastapi.routing import APIRoute

from nuke_di.core import DI, Dependencies
from nuke_di.fastapi.bindings import _ROUTE_MARKER
from nuke_di.fastapi.rewrite import bind_route
from nuke_di.fastapi.tracking import _TRACKED_ATTR, _prepare_include, _track, _WebSocketAdder
from nuke_di.naming import sname

_ROUTE_CLASS = "_nuke_di_route_class"


class ContainerRoute(APIRoute):
    container: ClassVar[Dependencies]

    def __init__(self, path: str, endpoint: Callable[..., Any], **kwargs: Any) -> None:
        self.nuke_di_bindings = bind_route(endpoint, kwargs, self.container)
        super().__init__(path, endpoint, **kwargs)


setattr(ContainerRoute, _ROUTE_MARKER, True)


class ClientRoute(ContainerRoute):
    container = DI


DI.__dict__[_ROUTE_CLASS] = ClientRoute


def _route_class(container: Dependencies) -> type[ContainerRoute]:
    with container._lock:
        route_cls: type[ContainerRoute] | None = container.__dict__.get(_ROUTE_CLASS)
        if route_cls is None or route_cls.container is not container:
            route_cls = type("ContainerRoute", (ContainerRoute,), {"container": container})
            container.__dict__[_ROUTE_CLASS] = route_cls
        return route_cls


class ClientRouter(APIRouter):
    def __init__(self, *, container: Dependencies = DI, **kwargs: Any) -> None:
        route_cls = _route_class(container)
        route_class = kwargs.setdefault("route_class", route_cls)
        if not issubclass(route_class, route_cls):
            raise TypeError(
                f"route_class={sname(route_class)} does not fill clients from the container of this router: "
                f"leave it out, or derive it from ClientRoute for DI"
            )
        super().__init__(**kwargs)
        self._route_cls = route_cls
        _track(self, route_cls.container)

    def include_router(self, router: APIRouter, **kwargs: Any) -> None:
        bindings = _prepare_include(router, kwargs, self._route_cls.container, "this router")
        super().include_router(router, **kwargs)
        getattr(self, _TRACKED_ATTR).record(router, bindings)

    def add_api_websocket_route(self, path: str, endpoint: Callable[..., Any], *args: Any, **kwargs: Any) -> None:
        add = _WebSocketAdder(self, super().add_api_websocket_route, self._route_cls.container)
        add(path, endpoint, *args, **kwargs)
