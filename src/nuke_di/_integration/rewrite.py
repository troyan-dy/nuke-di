import inspect
import weakref
from collections.abc import Callable
from typing import Annotated, Any, Final, cast

from nuke_di._integration.binding import Binding, DependsFramework, client_of
from nuke_di._integration.hints import _depends, _hint_class, _hints, _signature
from nuke_di.core import Dependencies
from nuke_di.naming import sname
from nuke_di.types import Client

_SIGNATURE_ATTR: Final = "__signature__"
_OWNER_ATTR: Final = "__nuke_di_owner__"
_ORIGINAL_SIGNATURE_ATTR: Final = "__nuke_di_signature__"
_BINDINGS_ATTR: Final = "__nuke_di_bindings__"


def bind(
    call: Callable[..., Any] | None,
    container: Dependencies,
    framework: DependsFramework,
) -> list[Binding]:
    if inspect.isclass(call):
        init: Callable[..., Any] = call.__init__
    elif inspect.isfunction(call):
        init = call
    else:
        return []

    bound = _bound(call, container, framework)
    if bound is not None:
        return bound

    signature = call.__dict__.get(_ORIGINAL_SIGNATURE_ATTR) or _signature(call)
    if signature is None:
        return []
    rewrite = _Rewrite(container, framework, _hints(init, signature))
    for argument in signature.parameters.values():
        rewrite.add(argument)

    rewrite.reachable.extend(rewrite.own)
    if rewrite.own:
        _install(call, signature, rewrite)
    return rewrite.reachable


def _bound(
    call: Callable[..., Any],
    container: Dependencies,
    framework: DependsFramework,
) -> list[Binding] | None:
    marks = call.__dict__
    owner = marks.get(_OWNER_ATTR)
    if owner is None:
        return None
    if owner[1] is not framework:
        raise TypeError(
            f"{sname(call)} takes clients in both {owner[1].name} and {framework.name} handlers: nuke-di rewrites "
            f"its signature for one framework, so give each framework its own function"
        )
    if owner[0]() is container or not framework.per_container:
        return cast(list[Binding], marks[_BINDINGS_ATTR])
    return None


class _Rewrite:
    def __init__(self, container: Dependencies, framework: DependsFramework, hints: dict[str, Any]) -> None:
        self.container = container
        self.framework = framework
        self.hints = hints
        self.arguments: list[inspect.Parameter] = []
        self.own: list[Binding] = []
        self.reachable: list[Binding] = []

    def add(self, argument: inspect.Parameter) -> None:
        hint = self.hints.get(argument.name, argument.annotation)
        client = client_of(hint, self.framework.depends)
        if client is None:
            self._add_dependency(argument, hint)
        else:
            self._add_client(argument, client)

    def _add_dependency(self, argument: inspect.Parameter, hint: Any) -> None:
        depends = _depends(argument, hint, self.framework.depends)
        if depends is not None:
            dependency = depends.dependency or _hint_class(hint)
            self.reachable.extend(bind(dependency, self.container, self.framework))
        self.arguments.append(argument.replace(annotation=hint))

    def _add_client(self, argument: inspect.Parameter, client: type[Client]) -> None:
        binding = Binding(client, self.container, self.framework)
        self.own.append(binding)
        make_getter = self.framework._getter
        getter = binding.get if make_getter is None else make_getter(binding)
        marker = self.framework.make_depends(getter)
        self.arguments.append(argument.replace(annotation=Annotated[client, marker]))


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
    setattr(call, _OWNER_ATTR, (weakref.ref(rewrite.container), rewrite.framework))
    setattr(call, _ORIGINAL_SIGNATURE_ATTR, signature)
    setattr(call, _BINDINGS_ATTR, rewrite.reachable)


class _ClassSignature:
    def __init__(self, owner: type, signature: inspect.Signature) -> None:
        self.owner = owner
        self.signature = signature

    def __get__(self, instance: object, owner: type) -> inspect.Signature | None:
        return self.signature if instance is None and owner is self.owner else None
