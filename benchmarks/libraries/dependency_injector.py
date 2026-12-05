from collections.abc import Callable
from dataclasses import fields
from functools import partial
from typing import Any, Final, cast

from dependency_injector import containers, providers
from suite.trees import Tree

from libraries.library import Library, Stop
from libraries.lifecycle import init_arguments, lifecycle, tree_of
from nuke_di import Client


def root_provider(tree: Tree) -> Any:
    container = containers.DynamicContainer()
    made: dict[str, Any] = {}
    for client_class in tree.clients:
        provider = providers.Singleton(client_class, **_wired(client_class, made))
        setattr(container, client_class.__name__, provider)
        made[client_class.__name__] = provider
    return made[tree.root.__name__]


def _wired(
    client_class: type[Client],
    made: dict[str, Any],
) -> dict[str, Any]:
    wired = {}
    for field in fields(cast(Any, client_class)):
        hint = field.type
        name = hint if isinstance(hint, str) else str(hint.__name__)
        wired[field.name] = made[name]
    return wired


def cold(tree: Tree) -> object:
    return root_provider(tree)()


def warm(tree: Tree) -> Callable[[], object]:
    root = root_provider(tree)
    root()
    return cast(Callable[[], object], root)


async def start(root: type[Client]) -> Stop:
    container = containers.DynamicContainer()
    made: dict[type[Client], Any] = {}
    for client_class in tree_of(root):
        resource = _resource(client_class, made)
        setattr(container, client_class.__name__, resource)
        made[client_class] = resource
    initialized = container.init_resources()
    if initialized is not None:
        await initialized
    return partial(_shutdown, container)


def _resource(client_class: type[Client], made: dict[type[Client], Any]) -> Any:
    hints = init_arguments(client_class)
    arguments = {name: made[hint] for name, hint in hints.items()}
    return providers.Resource(lifecycle(client_class), **arguments)


async def _shutdown(container: containers.DynamicContainer) -> None:
    stopped = container.shutdown_resources()
    if stopped is not None:
        await stopped


DEPENDENCY_INJECTOR: Final = Library("dependency-injector", "dependency-injector", cold, warm, start=start)
