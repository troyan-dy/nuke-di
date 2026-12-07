import inspect
from collections.abc import Callable, Iterable
from typing import Annotated, Any, Final, TypeAlias, cast

from fastapi import Depends, params

from nuke_di.core import Dependencies
from nuke_di.fastapi.bindings import Binding, client_of
from nuke_di.fastapi.hints import find_depends, hint_class, read_hints, read_signature
from nuke_di.types import Client

_Bindings: TypeAlias = list[Binding]
_RouteArgs: TypeAlias = dict[str, Any]
_SIGNATURE_ATTR: Final = "__signature__"
_ORIGINAL_SIGNATURE_ATTR: Final = "__nuke_di_signature__"
_BINDINGS_ATTR: Final = "__nuke_di_bindings__"


def bind(call: Callable[..., Any] | None, container: Dependencies) -> _Bindings:
    if inspect.isclass(call):
        init: Callable[..., Any] = call.__init__
    elif inspect.isfunction(call):
        init = call
    else:
        return []

    existing: _Bindings | None = call.__dict__.get(_BINDINGS_ATTR)
    if existing is not None:
        _retarget(existing, container)
        return existing

    signature = call.__dict__.get(_ORIGINAL_SIGNATURE_ATTR) or read_signature(call)
    if signature is None:
        return []
    rewrite = _Rewrite(container, read_hints(init, signature))
    for argument in signature.parameters.values():
        rewrite.add(argument)

    rewrite.reachable.extend(rewrite.own)
    if rewrite.own:
        _install(call, signature, rewrite)
    return rewrite.reachable


def bind_route(endpoint: Callable[..., Any], route_args: _RouteArgs, container: Dependencies) -> _Bindings:
    dependencies = bind_dependencies(route_args.get("dependencies") or (), container)
    return [*bind(endpoint, container), *dependencies]


def _retarget(bindings: _Bindings, container: Dependencies) -> None:
    for binding in bindings:
        binding.retarget(container)


def bind_dependencies(dependencies: Iterable[params.Depends], container: Dependencies) -> _Bindings:
    return [binding for depends in dependencies for binding in bind(depends.dependency, container)]


class _Rewrite:
    def __init__(self, container: Dependencies, hints: dict[str, Any]) -> None:
        self.container = container
        self.hints = hints
        self.arguments: list[inspect.Parameter] = []
        self.own: _Bindings = []
        self.reachable: _Bindings = []

    def add(self, argument: inspect.Parameter) -> None:
        hint = self.hints.get(argument.name, argument.annotation)
        depends = find_depends(argument, hint)
        if depends is not None:
            self._add_dependency(argument, hint, depends)
            return
        client = client_of(hint)
        if client is None:
            self.arguments.append(argument.replace(annotation=hint))
            return
        self._add_client(argument, client)

    def _add_dependency(self, argument: inspect.Parameter, hint: Any, depends: params.Depends) -> None:
        dependency = depends.dependency or hint_class(hint)
        self.reachable.extend(bind(dependency, self.container))
        self.arguments.append(argument.replace(annotation=hint))

    def _add_client(self, argument: inspect.Parameter, client: type[Client]) -> None:
        binding = Binding(client, self.container)
        self.own.append(binding)
        annotated = cast(Any, Annotated)[client, Depends(binding.get)]
        self.arguments.append(argument.replace(annotation=annotated))


def _install(call: Callable[..., Any], signature: inspect.Signature, rewrite: _Rewrite) -> None:
    if inspect.isclass(call):
        return_annotation = signature.empty
    else:
        return_annotation = rewrite.hints.get("return", signature.return_annotation)
    rewritten = signature.replace(parameters=rewrite.arguments, return_annotation=return_annotation)
    if inspect.isclass(call):
        setattr(call, _SIGNATURE_ATTR, _ClassSignature(call, rewritten))
    else:
        setattr(call, _SIGNATURE_ATTR, rewritten)
    setattr(call, _ORIGINAL_SIGNATURE_ATTR, signature)
    setattr(call, _BINDINGS_ATTR, rewrite.reachable)


class _ClassSignature:
    def __init__(self, owner: type, signature: inspect.Signature) -> None:
        self.owner = owner
        self.signature = signature

    def __get__(self, instance: object, owner: type) -> inspect.Signature | None:
        return self.signature if instance is None and owner is self.owner else None
