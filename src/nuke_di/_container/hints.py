"""
Type hints as the container's messages write them, and the errors that name one.
"""

import inspect
from types import NoneType, UnionType
from typing import Any, Final, Union, get_args, get_origin

from nuke_di._container.messages import state_error
from nuke_di.errors import InvalidSignatureError
from nuke_di.naming import qualname
from nuke_di.types import Client, isclient

_UNION_ORIGINS: Final = frozenset((Union, UnionType))


def type_name(hint: Any) -> str:
    """
    A type hint as written in code: `int`, `list[int]`, `Database | int`, without module prefixes.

    Identity checks handle unhashable hints (such as `resolve({})`) and lists format `Callable` parameter lists.
    """
    if hint is NoneType:
        return "None"
    if hint is Ellipsis:
        return "..."
    if isinstance(hint, list):
        listed = ", ".join(map(type_name, hint))
        return f"[{listed}]"
    return _parameterized_name(hint)


def _parameterized_name(hint: Any) -> str:
    origin = get_origin(hint)
    if origin in _UNION_ORIGINS:
        return " | ".join(map(type_name, get_args(hint)))
    if origin is not None:
        arguments = ", ".join(map(type_name, get_args(hint))) or "()"
        return f"{type_name(origin)}[{arguments}]"
    if inspect.isclass(hint):
        return qualname(hint)
    return repr(hint).replace("typing.", "")


def optional_client(hint: Any) -> type[Client] | None:
    if get_origin(hint) not in _UNION_ORIGINS:
        return None
    members = get_args(hint)
    clients = [member for member in members if isclient(member)]
    return clients[0] if NoneType in members and clients else None


def not_a_client(client_class: Any) -> InvalidSignatureError:
    return InvalidSignatureError(f"{type_name(client_class)} is not a client: subclass Client")


def resolve_refused(client_class: Any, state: str | None) -> RuntimeError:
    """Build a refusal error for `resolve(client_class)` even when `client_class` is not a class."""
    call = f"resolve({type_name(client_class)})"
    if state == "disconnecting":
        return RuntimeError(f"{call}: the container is disconnecting")
    return state_error(call)
