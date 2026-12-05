from collections.abc import Callable
from typing import Any, Final, TypeAlias

from fastapi import APIRouter

from nuke_di._integration import Binding, unique
from nuke_di.fastapi.bindings import _bind_dependencies, _bind_route, _ContainerRoute

_Include: TypeAlias = tuple[APIRouter, list[Binding]]
_BINDINGS_ATTR: Final = "nuke_di_bindings"
_TRACKED_ATTR: Final = "nuke_di_tracked"


class _Tracked:
    def __init__(self, dependencies: list[Binding]) -> None:
        self.dependencies = dependencies
        self.includes: list[_Include] = []


class _WebSocketAdder:
    def __init__(self, router: APIRouter, add: Callable[..., None], route_cls: type[_ContainerRoute]) -> None:
        self.router = router
        self.add = add
        self.route_cls = route_cls

    def __call__(self, path: str, endpoint: Callable[..., Any], *args: Any, **kwargs: Any) -> None:
        bindings = _bind_route(endpoint, kwargs, self.route_cls)
        self.add(path, endpoint, *args, **kwargs)
        setattr(self.router.routes[-1], _BINDINGS_ATTR, bindings)


def _track(router: APIRouter, route_cls: type[_ContainerRoute]) -> None:
    bindings = _bind_dependencies(router.dependencies, route_cls)
    setattr(router, _TRACKED_ATTR, _Tracked(bindings))


def _include(
    owner: APIRouter,
    router: APIRouter,
    kwargs: dict[str, Any],
    route_cls: type[_ContainerRoute],
    name: str,
) -> None:
    other = router.route_class
    if issubclass(other, _ContainerRoute) and other.container is not route_cls.container:
        raise TypeError(f"the router fills clients from another container than {name}")
    bindings = _bind_dependencies(kwargs.get("dependencies") or (), route_cls)
    tracked: _Tracked = getattr(owner, _TRACKED_ATTR)
    tracked.includes.append((router, bindings))


def _include_router(
    owner: APIRouter,
    include_router: Callable[..., None],
    route_cls: type[_ContainerRoute],
    router: APIRouter,
    **kwargs: Any,
) -> None:
    _include(owner, router, kwargs, route_cls, "this app")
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
