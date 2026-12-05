"""
What an integration fills: the client arguments of a function, each bound to the instance resolved on startup,
and what the users of a framework are told when one is missing.
"""

import weakref
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Annotated, Any, cast, get_args, get_origin

from nuke_di.core import Dependencies
from nuke_di.naming import sname
from nuke_di.types import Client, isclient


@dataclass(frozen=True, eq=False)
class Framework:
    """
    What the users of one framework are told when a client is missing; `{client}` is its class name.
    """

    name: str
    not_started: str
    not_connected: str


@dataclass(frozen=True, eq=False)
class DependsFramework(Framework):
    """
    A framework that injects through `Depends(...)` markers in signatures.

    Set `per_container=False` when the framework caches rewritten signatures across apps and containers.
    Supply `_getter` when the marker must resolve the active app per request (as in `nuke_di.fastapi`).
    """

    depends: type
    make_depends: Callable[[Callable[..., Any]], Any]
    per_container: bool = True
    _getter: Callable[["Binding"], Callable[..., Any]] | None = None


class Binding:
    """
    A client argument of one function, filled with the instance resolved on startup.

    Holds a weak reference to its container so `require()` can distinguish "not started" (container connected)
    from "not connected" without keeping containers alive.
    """

    def __init__(self, client_class: type[Client], container: Dependencies, framework: Framework) -> None:
        self.client_class = client_class
        self.container = weakref.ref(container)
        self.framework = framework
        self.instance: Client | None = None

    def require(self) -> Client:
        """
        The instance resolved on startup; without one, the framework's "not started" or "not connected" error.
        """
        if self.instance is not None:
            return self.instance

        container = self.container()
        if container is not None and container.connected:
            raise RuntimeError(self.framework.not_started.format(client=sname(self.client_class)))
        raise RuntimeError(self.framework.not_connected.format(client=sname(self.client_class)))

    async def get(self) -> Client:
        """
        `require()` as the framework calls it: with no arguments and `async`, so inline rather than in a threadpool.
        """
        return self.require()


def unique(bindings: Iterable[Binding]) -> list[Binding]:
    """
    `bindings` without repeats, in order: one function is often reachable from several handlers.
    """
    return list({id(binding): binding for binding in bindings}.values())


def client_of(hint: Any, *markers: type) -> type[Client] | None:
    """
    The client a type hint asks for: `Client`, or `Annotated[Client, ...]` without any of `markers`.
    """
    if isclient(hint):
        return cast(type[Client], hint)
    if get_origin(hint) is not Annotated:
        return None
    inner, *metadata = get_args(hint)
    if not isclient(inner):
        return None
    marked = any(isinstance(extra, markers) for extra in metadata)
    return None if marked else cast(type[Client], inner)
