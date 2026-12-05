import functools
import inspect
from collections.abc import Mapping
from typing import Any, ForwardRef, TypeAlias, get_type_hints

from nuke_di._integration import client_of
from nuke_di.aiogram.framework import _SIGNATURE
from nuke_di.types import Client

_ClientArgument: TypeAlias = tuple[str, type[Client]]


def _client_arguments(call: Any) -> list[_ClientArgument]:
    target = inspect.unwrap(call)
    function = _function_of(target)
    if function is None:
        return []
    try:
        arguments = inspect.signature(target, **_SIGNATURE).parameters
    except (TypeError, ValueError):  # pragma: no cover
        return []
    return _clients_among(arguments, _hints(function, arguments))


def _function_of(target: Any) -> Any:
    function = inspect.unwrap(target.func) if isinstance(target, functools.partial) else target
    if inspect.ismethod(function):
        return function.__func__
    if inspect.isfunction(function):
        return function
    if inspect.isclass(function) or not callable(function):
        return None
    return type(function).__call__


def _clients_among(
    names: Mapping[str, Any],
    hints: dict[str, Any],
) -> list[_ClientArgument]:
    found = []
    for name in names:
        client = client_of(hints.get(name))
        if client is not None:
            found.append((name, client))
    return found


def _hints(function: Any, arguments: Mapping[str, inspect.Parameter]) -> dict[str, Any]:
    try:
        return get_type_hints(function, include_extras=True)
    except Exception:
        hints = {}
        for name, argument in arguments.items():
            hint = _hint(function, argument.annotation)
            if hint is not None:
                hints[name] = hint
        return hints


class _Annotation:
    def __init__(self, function: Any, annotation: str) -> None:
        self.__annotations__ = {"hint": annotation}
        self.__globals__ = getattr(function, "__globals__", {})


def _hint(function: Any, annotation: Any) -> Any:
    if isinstance(annotation, ForwardRef):
        annotation = annotation.__forward_arg__
    if not isinstance(annotation, str):
        return annotation
    try:
        return get_type_hints(_Annotation(function, annotation), include_extras=True)["hint"]
    except Exception:
        return None
