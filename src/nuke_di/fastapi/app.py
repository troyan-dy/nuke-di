from functools import partial
from typing import Final

from fastapi import FastAPI
from fastapi.routing import APIRoute

from nuke_di._integration import wrap_lifespan
from nuke_di.core import DI, Dependencies
from nuke_di.fastapi.bindings import _APP_BINDINGS, _AppBindings
from nuke_di.fastapi.routes import _route_class
from nuke_di.fastapi.tracking import _include_router, _router_bindings, _track, _WebSocketAdder
from nuke_di.naming import sname

_INCLUDE_ROUTER: Final = "include_router"
_ADD_WEBSOCKET: Final = "add_api_websocket_route"


def setup(app: FastAPI, container: Dependencies = DI) -> None:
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

    bindings = _AppBindings(route_cls.container)
    router.lifespan_context = wrap_lifespan(
        router.lifespan_context,
        route_cls.container,
        lambda: bindings.for_app(_router_bindings(router)),
    )
    setattr(app, _APP_BINDINGS, bindings)

    _track(router, route_cls)
    setattr(router, _INCLUDE_ROUTER, partial(_include_router, router, router.include_router, route_cls))
    setattr(router, _ADD_WEBSOCKET, _WebSocketAdder(router, router.add_api_websocket_route, route_cls))
