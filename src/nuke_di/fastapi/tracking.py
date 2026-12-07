from collections.abc import Callable
from typing import Any, Final, TypeAlias

from fastapi import APIRouter

from nuke_di.core import Dependencies
from nuke_di.fastapi.bindings import Binding, unique
from nuke_di.fastapi.rewrite import bind_dependencies, bind_route

_Include: TypeAlias = tuple[APIRouter, list[Binding]]
_BINDINGS_ATTR: Final = "nuke_di_bindings"
_TRACKED_ATTR: Final = "nuke_di_tracked"


class _Tracked:
    def __init__(self, dependencies: list[Binding]) -> None:
        self.dependencies = dependencies
        self.includes: list[_Include] = []


class _WebSocketAdder:
    def __init__(self, router: APIRouter, add: Callable[..., None], container: Dependencies) -> None:
        self.router = router
        self.add = add
        self.container = container

    def __call__(self, path: str, endpoint: Callable[..., Any], *args: Any, **kwargs: Any) -> None:
        bindings = bind_route(endpoint, kwargs, self.container)
        self.add(path, endpoint, *args, **kwargs)
        setattr(self.router.routes[-1], _BINDINGS_ATTR, bindings)


def _track(router: APIRouter, container: Dependencies) -> None:
    bindings = bind_dependencies(router.dependencies, container)
    setattr(router, _TRACKED_ATTR, _Tracked(bindings))


def _include(
    owner: APIRouter,
    router: APIRouter,
    kwargs: dict[str, Any],
    container: Dependencies,
    name: str,
) -> None:
    other = router.route_class
    other_container = getattr(other, "container", None)
    if other_container is not None and other_container is not container:
        raise TypeError(f"the router fills clients from another container than {name}")
    bindings = bind_dependencies(kwargs.get("dependencies") or (), container)
    tracked: _Tracked = getattr(owner, _TRACKED_ATTR)
    tracked.includes.append((router, bindings))


def _include_router(
    owner: APIRouter,
    include_router: Callable[..., None],
    container: Dependencies,
    router: APIRouter,
    **kwargs: Any,
) -> None:
    _include(owner, router, kwargs, container, "this app")
    include_router(router, **kwargs)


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
