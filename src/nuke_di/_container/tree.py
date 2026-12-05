"""
The cold resolution: a client and its dependencies built in one loop, for trees deeper than the recursion limit.
"""

import logging
from collections.abc import Iterator
from typing import TYPE_CHECKING, TypeAlias

from nuke_di._container.messages import init_error, path
from nuke_di._container.registry import Registration
from nuke_di._container.signatures import client_arguments
from nuke_di.errors import CircularDependencyError
from nuke_di.logs import CONTAINER_LOGGER, fields
from nuke_di.naming import qualname
from nuke_di.types import Client

if TYPE_CHECKING:
    from nuke_di.core import Dependencies

logger = logging.getLogger(CONTAINER_LOGGER)

_ClientArgument: TypeAlias = tuple[str, type[Client]]
Frame: TypeAlias = tuple[
    dict[str, type[Client]],
    dict[str, Client],
    Iterator[_ClientArgument],
    str,
]
NO_ARGUMENTS: Iterator[_ClientArgument] = iter(())


def resolve_tree(container: "Dependencies", client_class: type[Client]) -> Client:
    """
    Build `client_class` and its dependencies, each before its consumer, on an explicit stack of tuple frames.

    Each `Frame` holds `(arguments, init, pending, parent_key)` as a plain tuple for hot-loop speed while
    `container._resolving` holds every open frame's `client_class` outermost first (supplying cycle checks,
    error paths, and the resumed parent class via `resolving[-1]`). The inner loop reads `container._clients`
    directly so a flush inside `__init__` is respected, and pops `client_class` before calling `__init__` so
    reentrant resolution sees the consumer path.
    """
    resolving, resolving_set = container._resolving, container._resolving_set
    waiting: list[Frame] = []
    while True:
        if client_class in resolving_set:
            raise CircularDependencyError(f"Circular dependency: {path(container, client_class)}")
        if logger.isEnabledFor(logging.DEBUG):
            name = qualname(client_class)
            logger.debug('Resolving dependency "%s"', name, extra=fields(client=name))
        resolving.append(client_class)
        resolving_set.add(client_class)
        arguments = client_arguments(container, client_class)
        init: dict[str, Client] = {}
        pending = iter(arguments.items()) if arguments else NO_ARGUMENTS

        while True:
            for key, dependency in pending:
                entry = container._clients.get(dependency)
                if entry is None:
                    waiting.append((arguments, init, pending, key))
                    client_class = dependency
                    break
                init[key] = entry.client
            else:
                resolving.pop()
                resolving_set.remove(client_class)
                try:
                    inst = client_class(**init)
                except Exception as exc:
                    raise init_error(container, client_class, exc) from exc

                container._clients[client_class] = Registration(inst, tuple(arguments.values()))

                if waiting:
                    arguments, init, pending, parent_key = waiting.pop()
                    client_class = resolving[-1]
                    init[parent_key] = inst
                    continue
                return inst
            break
