import weakref
from collections.abc import Iterable
from typing import Annotated, Any, Final, cast, get_args, get_origin

from fastapi import params

from nuke_di.core import Dependencies
from nuke_di.naming import sname
from nuke_di.types import Client, isclient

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

    def require(self) -> Client:
        if self.instance is not None:
            return self.instance

        container = self.container()
        if container is not None and container.connected:
            raise RuntimeError(_NOT_STARTED.format(client=sname(self.client_class)))
        raise RuntimeError(_NOT_CONNECTED.format(client=sname(self.client_class)))

    async def get(self) -> Client:
        return self.require()


def client_of(hint: Any) -> type[Client] | None:
    if isclient(hint):
        return cast(type[Client], hint)
    if get_origin(hint) is not Annotated:
        return None
    inner, *metadata = get_args(hint)
    if not isclient(inner):
        return None
    marked = any(isinstance(extra, params.Depends) for extra in metadata)
    return None if marked else cast(type[Client], inner)


def unique(bindings: Iterable[Binding]) -> list[Binding]:
    return list({id(binding): binding for binding in bindings}.values())
