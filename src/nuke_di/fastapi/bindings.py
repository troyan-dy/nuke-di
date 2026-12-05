"""
The clients of the routes: bound once per function, and found per request in the app the request came to.
"""

import weakref
from collections.abc import Callable, Iterable
from typing import Any, ClassVar, TypeAlias

from fastapi import Depends, params
from fastapi.routing import APIRoute
from starlette.requests import HTTPConnection

from nuke_di._integration import Binding, DependsFramework, bind
from nuke_di.core import Dependencies
from nuke_di.naming import sname

_APP_BINDINGS = "_nuke_di_app_bindings"
_Copies: TypeAlias = weakref.WeakKeyDictionary[Binding, weakref.WeakSet[Binding]]


class _AppBindings:
    """
    The clients one app serves, resolved in its own container.

    A function is bound once, whatever the container: FastAPI 0.137+ reads the signatures of included routes
    lazily, on the app's first request, so a signature rewritten again for another container would reach the
    routes of every app. Each app instead keeps its own `Binding` for every shared one, and `_copies` lets a
    request served through another or mounted app fall back when exactly one running app holds that binding.
    """

    _copies: ClassVar[_Copies] = weakref.WeakKeyDictionary()

    def __init__(self, container: Dependencies) -> None:
        self.container = container
        self.bindings: dict[Binding, Binding] = {}

    def for_app(self, shared: list[Binding]) -> list[Binding]:
        """
        The app's own `Binding` of each of `shared`, kept stable across restarts for its startup to resolve.
        """
        for binding in shared:
            if binding not in self.bindings:
                own = Binding(binding.client_class, self.container, _FASTAPI)
                self.bindings[binding] = own
                self._copies.setdefault(binding, weakref.WeakSet()).add(own)
        return [self.bindings[each] for each in shared]

    @classmethod
    def serving(cls, app: object, shared: Binding) -> Binding:
        """
        The `Binding` that fills `shared` in a request to `app`, or an unbound one that reports the missing state.
        """
        bindings: _AppBindings | None = getattr(app, _APP_BINDINGS, None)
        own = None if bindings is None else bindings.bindings.get(shared)
        if own is not None:
            return own
        copies = cls._copies.get(shared, ())
        filled = [copy for copy in copies if copy.instance is not None]
        if len(filled) == 1:
            return filled[0]
        if bindings is None:
            raise RuntimeError(_FASTAPI.not_connected.format(client=sname(shared.client_class)))
        return Binding(shared.client_class, bindings.container, _FASTAPI)


class _Getter:
    """
    Async FastAPI dependency callable that resolves the active app's binding inline from the `HTTPConnection`.
    """

    def __init__(self, binding: Binding) -> None:
        self.binding = binding

    async def __call__(self, connection: HTTPConnection) -> Any:
        return _AppBindings.serving(connection.app, self.binding).require()


_FASTAPI = DependsFramework(
    name="FastAPI",
    depends=params.Depends,
    make_depends=Depends,
    not_started=(
        "{client} was not started with the app: include the router of its route into the app "
        "or into a ClientRouter, not into a plain APIRouter"
    ),
    not_connected="{client} is not connected: start the app with its lifespan, e.g. `with TestClient(app)`",
    per_container=False,
    _getter=_Getter,
)


class _ContainerRoute(APIRoute):
    """
    Route class that fills client arguments from `container` before `APIRoute.__init__` reads signatures.
    """

    container: ClassVar[Dependencies]

    def __init__(self, path: str, endpoint: Callable[..., Any], **kwargs: Any) -> None:
        self.nuke_di_bindings = _bind_route(endpoint, kwargs, type(self))
        super().__init__(path, endpoint, **kwargs)


def _bind_route(
    endpoint: Callable[..., Any],
    kwargs: dict[str, Any],
    route_cls: type[_ContainerRoute],
) -> list[Binding]:
    """
    The clients of a route's endpoint and of the `dependencies=` it is declared with.
    """
    dependencies = _bind_dependencies(kwargs.get("dependencies") or (), route_cls)
    return [*_bind(endpoint, route_cls), *dependencies]


def _bind_dependencies(dependencies: Iterable[params.Depends], route_cls: type[_ContainerRoute]) -> list[Binding]:
    """
    The clients of `dependencies=`, given to a route, a router or `include_router()`.
    """
    return [binding for depends in dependencies for binding in _bind(depends.dependency, route_cls)]


def _bind(
    call: Callable[..., Any] | None,
    route_cls: type[_ContainerRoute],
) -> list[Binding]:
    return bind(call, route_cls.container, _FASTAPI)
