import inspect
from collections.abc import Callable
from typing import TYPE_CHECKING, Any, Final, get_type_hints

from nuke_di._container.arguments import VARIADIC, Argument, argument_problem, init_arguments
from nuke_di._container.messages import hints_error, names, signature_error
from nuke_di.errors import InvalidSignatureError
from nuke_di.naming import sname
from nuke_di.types import Client, isclient

if TYPE_CHECKING:
    from nuke_di.core import Dependencies

_ARGUMENTS_ATTR: Final = "__nuke_di_arguments__"


def client_arguments(
    container: "Dependencies",
    client_class: type[Client],
) -> dict[str, type[Client]]:
    init = client_class.__init__
    if init is object.__init__:
        return {}

    entry: tuple[Callable[..., Any], dict[str, type[Client]]] | None = getattr(client_class, _ARGUMENTS_ATTR, None)
    if entry is not None and entry[0] is init:
        return entry[1]

    try:
        hints = get_type_hints(init)
    except NameError as exc:
        raise _init_hints_error(container, client_class, exc) from exc
    arguments = _read_arguments(container, client_class, init, hints)
    try:
        setattr(client_class, _ARGUMENTS_ATTR, (init, arguments))
    except AttributeError:
        return arguments
    return arguments


def injected_arguments(
    container: "Dependencies",
    func: Callable[..., Any],
) -> dict[str, type[Client]]:
    arguments, accepts_kwargs = _annotated_arguments(func)
    try:
        hints = _injected_hints(func, arguments, accepts_kwargs=accepts_kwargs)
    except NameError as exc:
        raise hints_error(container, sname(func), exc) from exc
    return _read_injected_arguments(func, arguments, hints)


def _injected_hints(
    func: Callable[..., Any],
    arguments: list[Argument],
    *,
    accepts_kwargs: bool,
) -> dict[str, Any]:
    hints = get_type_hints(func)
    if inspect.isclass(func):
        if accepts_kwargs:
            names = {argument.name for argument in arguments}
            extra = (name for name in hints if name not in names)
            arguments.extend(Argument(name, False, False) for name in extra)
        hints.update(get_type_hints(func.__init__))
    return hints


def _read_injected_arguments(
    func: Callable[..., Any],
    arguments: list[Argument],
    hints: dict[str, Any],
) -> dict[str, type[Client]]:
    clients: dict[str, type[Client]] = {}
    for argument in arguments:
        hint: Any = hints.get(argument.name)
        problem = argument_problem(argument, hint, caller_owned=True)
        if problem is not None:
            raise InvalidSignatureError(f'Argument "{argument.name}" of "{sname(func)}" {problem}')
        if isclient(hint):
            clients[argument.name] = hint
    return clients


def _annotated_arguments(func: Callable[..., Any]) -> tuple[list[Argument], bool]:
    arguments = []
    accepts_kwargs = False
    for parameter in inspect.signature(func).parameters.values():
        if parameter.kind in VARIADIC:
            accepts_kwargs = accepts_kwargs or parameter.kind is parameter.VAR_KEYWORD
            continue
        if parameter.annotation is inspect.Parameter.empty:
            raise InvalidSignatureError(f'Argument "{parameter.name}" of "{sname(func)}" has no type hint')
        arguments.append(Argument(parameter.name, parameter.kind is parameter.POSITIONAL_ONLY, False))
    return arguments, accepts_kwargs


def _read_arguments(
    container: "Dependencies",
    client_class: type[Client],
    init: Callable[..., Any],
    hints: dict[str, Any],
) -> dict[str, type[Client]]:
    clients: dict[str, type[Client]] = {}
    for argument in init_arguments(init):
        hint: Any = hints.get(argument.name)
        if isclient(hint) and not argument.positional_only:
            clients[argument.name] = hint
            continue
        problem = argument_problem(argument, hint)
        if problem is not None:
            raise signature_error(container, client_class, argument.name, problem)
    return clients


def _init_hints_error(
    container: "Dependencies",
    client_class: type[Client],
    exc: NameError,
) -> InvalidSignatureError:
    owner = names(container, client_class)[client_class]
    return hints_error(container, f"{owner}.__init__", exc)
