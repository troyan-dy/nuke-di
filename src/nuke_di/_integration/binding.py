import weakref
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Annotated, Any, cast, get_args, get_origin

from nuke_di.core import Dependencies
from nuke_di.naming import sname
from nuke_di.types import Client, isclient


@dataclass(frozen=True, eq=False)
class Framework:
    name: str
    not_started: str
    not_connected: str


@dataclass(frozen=True, eq=False)
class DependsFramework(Framework):
    depends: type
    make_depends: Callable[[Callable[..., Any]], Any]
    per_container: bool = True
    _getter: Callable[["Binding"], Callable[..., Any]] | None = None


class Binding:
    def __init__(self, client_class: type[Client], container: Dependencies, framework: Framework) -> None:
        self.client_class = client_class
        self.container = weakref.ref(container)
        self.framework = framework
        self.instance: Client | None = None

    def require(self) -> Client:
        if self.instance is not None:
            return self.instance

        container = self.container()
        if container is not None and container.connected:
            raise RuntimeError(self.framework.not_started.format(client=sname(self.client_class)))
        raise RuntimeError(self.framework.not_connected.format(client=sname(self.client_class)))

    async def get(self) -> Client:
        return self.require()


def unique(bindings: Iterable[Binding]) -> list[Binding]:
    return list({id(binding): binding for binding in bindings}.values())


def client_of(hint: Any, *markers: type) -> type[Client] | None:
    if isclient(hint):
        return cast(type[Client], hint)
    if get_origin(hint) is not Annotated:
        return None
    inner, *metadata = get_args(hint)
    if not isclient(inner):
        return None
    marked = any(isinstance(extra, markers) for extra in metadata)
    return None if marked else cast(type[Client], inner)
