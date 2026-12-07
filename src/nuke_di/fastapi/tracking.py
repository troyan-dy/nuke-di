from collections.abc import Callable
from typing import Any, Final, TypeAlias

from fastapi import APIRouter

from nuke_di.core import Dependencies
from nuke_di.fastapi.bindings import _ROUTE_MARKER, Binding, unique
from nuke_di.fastapi.rewrite import bind_dependencies, bind_route

_Include: TypeAlias = tuple[APIRouter, list[Binding]]
_BINDINGS_ATTR: Final = "nuke_di_bindings"
_CONTAINER_ATTR: Final = "container"
_TRACKED_ATTR: Final = "nuke_di_tracked"


class _Tracked:
    def __init__(self, dependencies: list[Binding]) -> None:
        self.dependencies = dependencies
        self.includes: list[_Include] = []

    def record(self, router: APIRouter, bindings: list[Binding]) -> None:
        self.includes.append((router, bindings))


class _WebSocketAdder:
    def __init__(self, router: APIRouter, add: Callable[..., None], container: Dependencies) -> None:
        self.router = router
        self.add = add
        self.container = container

    def __call__(self, path: str, endpoint: Callable[..., Any], *args: Any, **kwargs: Any) -> None:
        bindings = bind_route(endpoint, kwargs, self.container)
        self.add(path, endpoint, *args, **kwargs)
        route = self.router.routes[-1]
        setattr(route, _BINDINGS_ATTR, bindings)
        setattr(route, _ROUTE_MARKER, True)
        setattr(route, _CONTAINER_ATTR, self.container)


def _track(router: APIRouter, container: Dependencies) -> None:
    bindings = bind_dependencies(router.dependencies, container)
    setattr(router, _TRACKED_ATTR, _Tracked(bindings))


def _prepare_include(
    router: APIRouter,
    kwargs: dict[str, Any],
    container: Dependencies,
    name: str,
) -> list[Binding]:
    other = router.route_class
    if getattr(other, _ROUTE_MARKER, False) and getattr(other, "container", None) is not container:
        raise TypeError(f"the router fills clients from another container than {name}")
    return bind_dependencies(kwargs.get("dependencies") or (), container)


def _include_router(
    owner: APIRouter,
    include_router: Callable[..., None],
    container: Dependencies,
    router: APIRouter,
    **kwargs: Any,
) -> None:
    bindings = _prepare_include(router, kwargs, container, "this app")
    include_router(router, **kwargs)
    tracked: _Tracked = getattr(owner, _TRACKED_ATTR)
    tracked.record(router, bindings)


def _router_bindings(router: APIRouter) -> list[Binding]:
    found: list[Binding] = []
    _collect(router, found)
    return unique(found)


def _collect(router: APIRouter, found: list[Binding]) -> None:
    for route in router.routes:
        found.extend(getattr(route, _BINDINGS_ATTR, ()))
    tracked: _Tracked | None = getattr(router, _TRACKED_ATTR, None)
    if tracked is None:
        return
    found.extend(tracked.dependencies)
    for included, bindings in tracked.includes:
        found.extend(bindings)
        _collect(included, found)
