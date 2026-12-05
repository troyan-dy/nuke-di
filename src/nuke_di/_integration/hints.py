"""
The signature and the type hints of a function as an integration reads them, and the markers in them.
"""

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
    """
    The signature of `call`. On Python 3.14+, falls back to `Format.FORWARDREF` so unevaluable annotations stay
    as `ForwardRef`s; returns `None` when the signature still cannot be read so the framework reports it.
    """
    with suppress(NameError):
        return inspect.signature(call)
    try:
        return inspect.signature(call, **_FORWARDREF_KWARGS)
    except NameError:
        return None


def _hints(init: Callable[..., Any], signature: inspect.Signature) -> dict[str, Any]:
    """
    The type hints of `init`, each evaluated on its own: one that names what cannot be evaluated, e.g. a name
    imported under TYPE_CHECKING, is left as written, and the others still show their clients and markers.
    """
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
    """
    Evaluate `annotation` alone on a temporary function in `init`'s globals, or return it as written.
    """
    namespace = getattr(inspect.unwrap(init), "__globals__", {})
    probe = types.FunctionType(_probe.__code__, namespace)
    probe.__annotations__ = {name: annotation}
    try:
        return get_type_hints(probe, include_extras=True)
    except NameError:
        return {name: annotation}


def _probe() -> None:  # pragma: no cover
    """
    The code of the function `_hints()` evaluates each type hint on: it is never called.
    """


def _hint_class(hint: Any) -> Any:
    """
    The class an `Annotated[Class, ...]` hint names.
    """
    return get_args(hint)[0] if get_origin(hint) is Annotated else hint


def _depends(argument: inspect.Parameter, hint: Any, marker: type) -> Any:
    if isinstance(argument.default, marker):
        return argument.default
    if get_origin(hint) is Annotated:
        return _first_marker(get_args(hint)[1:], marker)
    return None


def _first_marker(extras: Iterable[Any], marker: type) -> Any:
    """
    The first instance of `marker` among `extras`, the metadata of an `Annotated[...]` hint, or `None`.
    """
    return next((extra for extra in extras if isinstance(extra, marker)), None)
