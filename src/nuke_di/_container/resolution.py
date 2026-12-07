import logging
from collections.abc import Callable
from functools import partial
from typing import TYPE_CHECKING, Any, TypeVar, cast

from nuke_di._container import binding, hints
from nuke_di._container.messages import state_error
from nuke_di._container.signatures import injected_arguments
from nuke_di._container.tree import resolve_tree
from nuke_di.logs import CONTAINER_LOGGER, fields
from nuke_di.naming import sname
from nuke_di.types import Client, ClientT, isclient

if TYPE_CHECKING:
    from nuke_di.core import Dependencies

logger = logging.getLogger(CONTAINER_LOGGER)

ReturnT = TypeVar("ReturnT")


def _cached_client(container: "Dependencies", client_class: type[Client]) -> Client | None:
    try:
        entry = container._clients.get(client_class)
    except TypeError:
        return None
    return None if entry is None else entry.client


def resolve_locked(container: "Dependencies", client_class: type[ClientT]) -> ClientT:
    state = container._state
    if state != "disconnecting":
        cached = _cached_client(container, client_class)
        if cached is not None:
            return cast(ClientT, cached)
    if state is not None:
        raise hints.resolve_refused(client_class, state)
    if not isclient(client_class):
        raise hints.not_a_client(client_class)

    opened = len(container._resolving)
    try:
        return cast(ClientT, resolve_tree(container, client_class))
    except BaseException:
        resolving = container._resolving
        while len(resolving) > opened:
            container._resolving_set.discard(resolving.pop())
        raise


def inject_function(container: "Dependencies", func: Callable[..., ReturnT]) -> Callable[..., ReturnT]:
    if container.connected:
        raise state_error(f"inject({sname(func)})")
    name = sname(func)
    logger.debug('Parsing signature of func "%s"', name, extra=fields())
    lifetime = container._binding_lifetime
    arguments = injected_arguments(container, func)

    resolved = _resolve_arguments(container, func, arguments)
    bound = partial(func, **resolved)
    return binding.guarded_binding(bound, lifetime) if resolved else bound


def _resolve_arguments(
    container: "Dependencies",
    func: Callable[..., Any],
    arguments: dict[str, type[Client]],
) -> dict[str, Client]:
    outer = container._injecting
    container._injecting = func
    signature: dict[str, Client] = {}
    try:
        for key, client_class in arguments.items():
            signature[key] = resolve_locked(container, client_class)
    except BaseException:
        container._injecting = outer
        raise
    container._injecting = outer

    return signature
