from typing import TYPE_CHECKING, Any

from nuke_di._container.messages import names, state_error
from nuke_di._container.registry import Registration
from nuke_di.types import Client

if TYPE_CHECKING:
    from nuke_di.core import Dependencies


def check_mockable(
    container: "Dependencies",
    client_class: type[Client],
    new: Client | None,
) -> Client | None:
    name = names(container, client_class)[client_class]
    if container.connected:
        raise state_error(f"mock({name})")
    if client_class in container._resolving_set:
        raise RuntimeError(f"{name} is currently being resolved, call mock() before resolve() or inject()")

    entry = container._clients.get(client_class)
    if entry is None:
        return None
    conflict = _conflict_reason(entry, name, new)
    if conflict is not None:
        raise RuntimeError(conflict)
    return entry.client


def _conflict_reason(entry: Registration, name: str, new: Client | None) -> str | None:
    if entry.dependencies is not None:
        return f"{name} is already resolved, call mock() before resolve() or inject()"
    if new is not None and new is not entry.client:
        return f"{name} already has a replacement"
    return None


def register_replacement(
    container: "Dependencies",
    client_class: type[Client],
    replacement: Client,
) -> None:
    container._clients[client_class] = Registration(replacement, None)


def autospec(client_class: type[Client]) -> Any:
    from unittest.mock import create_autospec

    return create_autospec(client_class, instance=True)
