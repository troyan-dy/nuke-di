import inspect
import types
from collections.abc import Callable
from contextlib import suppress
from importlib import import_module
from importlib.util import find_spec
from typing import Annotated, Any, TypeAlias, get_args, get_origin, get_type_hints

from fastapi import params

_HintMap: TypeAlias = dict[str, Any]

_FORWARDREF_KWARGS: dict[str, Any] = (
    {"annotation_format": import_module("annotationlib").Format.FORWARDREF} if find_spec("annotationlib") else {}
)


def read_signature(call: Callable[..., Any]) -> inspect.Signature | None:
    with suppress(NameError):
        return inspect.signature(call)
    try:
        return inspect.signature(call, **_FORWARDREF_KWARGS)
    except NameError:
        return None


def read_hints(init: Callable[..., Any], signature: inspect.Signature) -> _HintMap:
    with suppress(NameError):
        return get_type_hints(init, include_extras=True)

    annotations = {argument.name: argument.annotation for argument in signature.parameters.values()}
    annotations["return"] = signature.return_annotation
    hints: _HintMap = {}
    for name, annotation in annotations.items():
        if annotation is not inspect.Parameter.empty:
            hints.update(_probe_hint(init, name, annotation))
    return hints


def _probe_hint(init: Callable[..., Any], name: str, annotation: Any) -> _HintMap:
    namespace = getattr(inspect.unwrap(init), "__globals__", {})
    probe = types.FunctionType(_probe_hint.__code__, namespace)
    probe.__annotations__ = {name: annotation}
    try:
        return get_type_hints(probe, include_extras=True)
    except NameError:
        return {name: annotation}


def hint_class(hint: Any) -> Any:
    return get_args(hint)[0] if get_origin(hint) is Annotated else hint


def find_depends(argument: inspect.Parameter, hint: Any) -> params.Depends | None:
    if isinstance(argument.default, params.Depends):
        return argument.default
    if get_origin(hint) is Annotated:
        return _last_depends(get_args(hint)[1:])
    return None


def _last_depends(extras: tuple[Any, ...]) -> params.Depends | None:
    for extra in reversed(extras):
        if isinstance(extra, params.Depends):
            return extra
    return None
