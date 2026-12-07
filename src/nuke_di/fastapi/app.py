from functools import partial
from typing import Final

from fastapi import FastAPI
from fastapi.routing import APIRoute

from nuke_di.core import DI, Dependencies
from nuke_di.fastapi.bindings import _APP_CONTAINER_ATTR
from nuke_di.fastapi.lifespan import wrap_lifespan
from nuke_di.fastapi.routes import _route_class
from nuke_di.fastapi.tracking import _include_router, _router_bindings, _track, _WebSocketAdder
from nuke_di.naming import sname

_INCLUDE_ROUTER: Final = "include_router"
_ADD_WEBSOCKET: Final = "add_api_websocket_route"


def setup(app: FastAPI, container: Dependencies = DI) -> None:
    if hasattr(app, _APP_CONTAINER_ATTR):
        raise TypeError("setup() was already called for this app")
    route_cls = _route_class(container)
    router = app.router
    current = router.route_class
    if not issubclass(current, route_cls):
        if current is not APIRoute:
            raise TypeError(
                f"app.router.route_class is {sname(current)}, which does not fill clients from this container, "
                f"and setup() would replace it: derive it from ClientRoute for DI"
            )
        router.route_class = route_cls

    router.lifespan_context = wrap_lifespan(
        router.lifespan_context,
        route_cls.container,
        lambda: _router_bindings(router),
    )

    _track(router, route_cls.container)
    setattr(router, _INCLUDE_ROUTER, partial(_include_router, router, router.include_router, route_cls.container))
    setattr(router, _ADD_WEBSOCKET, _WebSocketAdder(router, router.add_api_websocket_route, route_cls.container))
    setattr(app, _APP_CONTAINER_ATTR, route_cls.container)
