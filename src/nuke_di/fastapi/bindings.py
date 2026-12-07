import threading
import weakref
from collections.abc import Iterable
from typing import Annotated, Any, Final, cast, get_args, get_origin

from starlette.requests import HTTPConnection

from nuke_di.core import Dependencies
from nuke_di.naming import sname
from nuke_di.types import Client, isclient

_LOCK: Final = threading.Lock()
_APP_CONTAINER_ATTR: Final = "__nuke_di_container__"
_ROUTE_MARKER: Final = "__nuke_di_route__"
_NOT_STARTED: Final = (
    "{client} was not started with the app: include the router of its route into the app "
    "or into a ClientRouter, not into a plain APIRouter"
)
_NOT_CONNECTED: Final = "{client} is not connected: start the app with its lifespan, e.g. `with TestClient(app)`"


class Binding:
    def __init__(self, client_class: type[Client], container: Dependencies) -> None:
        self.client_class = client_class
        self.container = weakref.ref(container)
        self.instance: Client | None = None
        self.owner: Dependencies | None = None

    def retarget(self, container: Dependencies) -> None:
        with _LOCK:
            if self.owner is None:
                self.container = weakref.ref(container)

    def require(self, app: object = None, route: object = None) -> Client:
        expected = _expected_container(app, route)
        if expected is not None and self.owner is not expected:
            raise self._missing(expected)
        if self.instance is not None:
            return self.instance
        raise self._missing(self.container())

    async def get(self, connection: HTTPConnection) -> Client:
        return self.require(connection.app, connection.scope.get("route"))

    def _missing(self, container: Dependencies | None) -> RuntimeError:
        if container is not None and container._state == "connected":
            return RuntimeError(_NOT_STARTED.format(client=sname(self.client_class)))
        return RuntimeError(_NOT_CONNECTED.format(client=sname(self.client_class)))


def _expected_container(app: object, route: object) -> Dependencies | None:
    app_container: Dependencies | None = getattr(app, _APP_CONTAINER_ATTR, None)
    if app_container is not None:
        return app_container
    if getattr(route, _ROUTE_MARKER, False):
        return cast(Dependencies | None, getattr(route, "container", None))
    return None


def client_of(hint: Any) -> type[Client] | None:
    if isclient(hint):
        return cast(type[Client], hint)
    if get_origin(hint) is Annotated:
        inner = get_args(hint)[0]
        if isclient(inner):
            return cast(type[Client], inner)
    return None


def unique(bindings: Iterable[Binding]) -> list[Binding]:
    return list({id(binding): binding for binding in bindings}.values())
