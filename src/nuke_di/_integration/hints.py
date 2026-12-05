import inspect
import types
from collections.abc import Callable, Iterable
from contextlib import suppress
from importlib import import_module
from importlib.util import find_spec
from typing import Annotated, Any, get_args, get_origin, get_type_hints

_FORWARDREF_KWARGS: dict[str, Any] = (
    {"annotation_format": import_module("annotationlib").Format.FORWARDREF} if find_spec("annotationlib") else {}
)


def _signature(call: Callable[..., Any]) -> inspect.Signature | None:
    with suppress(NameError):
        return inspect.signature(call)
    try:
        return inspect.signature(call, **_FORWARDREF_KWARGS)
    except NameError:
        return None


def _hints(init: Callable[..., Any], signature: inspect.Signature) -> dict[str, Any]:
    with suppress(NameError):
        return get_type_hints(init, include_extras=True)

    annotations = {argument.name: argument.annotation for argument in signature.parameters.values()}
    annotations["return"] = signature.return_annotation
    hints: dict[str, Any] = {}
    for name, annotation in annotations.items():
        if annotation is not inspect.Parameter.empty:
            hints.update(_probe_hint(init, name, annotation))
    return hints


def _probe_hint(
    init: Callable[..., Any],
    name: str,
    annotation: Any,
) -> dict[str, Any]:
    namespace = getattr(inspect.unwrap(init), "__globals__", {})
    probe = types.FunctionType(_probe.__code__, namespace)
    probe.__annotations__ = {name: annotation}
    try:
        return get_type_hints(probe, include_extras=True)
    except NameError:
        return {name: annotation}


def _probe() -> None:  # pragma: no cover
    ...


def _hint_class(hint: Any) -> Any:
    return get_args(hint)[0] if get_origin(hint) is Annotated else hint


def _depends(argument: inspect.Parameter, hint: Any, marker: type) -> Any:
    if isinstance(argument.default, marker):
        return argument.default
    if get_origin(hint) is Annotated:
        return _first_marker(get_args(hint)[1:], marker)
    return None


def _first_marker(extras: Iterable[Any], marker: type) -> Any:
    return next((extra for extra in extras if isinstance(extra, marker)), None)
