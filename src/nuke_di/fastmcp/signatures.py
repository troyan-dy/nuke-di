import functools
import inspect
import operator
import weakref
from collections.abc import Mapping
from typing import Any, get_type_hints

from fastmcp.dependencies import Dependency, Depends

from nuke_di._integration import Binding, Framework, client_of
from nuke_di.core import Dependencies
from nuke_di.naming import sname

_FASTMCP = Framework(
    name="FastMCP",
    not_started="{client} was not started with the server: add its tool, resource or prompt before the server starts",
    not_connected="{client} is not connected: run the server with its lifespan, e.g. `async with Client(server)`",
)

_DEPENDS_MARKER_TYPE: type[Any] = type(Depends(lambda: None))


def _bind(call: Any, container: Dependencies) -> list[Binding]:
    function = call.__func__ if inspect.ismethod(call) else call
    if not inspect.isfunction(function):
        _refuse(call)
        return []
    owner = function.__dict__.get("__nuke_di_owner__")
    if owner is not None and owner[1] is not _FASTMCP:
        raise TypeError(
            f"{sname(function)} takes clients in both {owner[1].name} and {_FASTMCP.name} handlers: nuke-di "
            f"rewrites its signature for one framework, so give each framework its own function"
        )
    if owner is not None:
        return function.__dict__["__nuke_di_bindings__"]  # type: ignore[no-any-return]
    try:
        hints = get_type_hints(function, include_extras=True)
    except NameError:
        return []
    return _rewrite(function, hints, container)


def _rewrite(function: Any, hints: dict[str, Any], container: Dependencies) -> list[Binding]:
    signature = inspect.signature(function)
    rewrite = _Rewrite(container, hints)
    for argument in signature.parameters.values():
        rewrite.add(argument)

    if not rewrite.clients:
        return rewrite.found
    if _read_by_fastmcp(function):
        raise TypeError(
            f"FastMCP read {sname(function)} before setup() and keeps the signature it read for good: call setup() "
            f"before the function is first added to any server, and start the process again"
        )
    function.__signature__ = signature.replace(parameters=rewrite.arguments())
    function.__nuke_di_owner__ = (weakref.ref(container), _FASTMCP)
    function.__nuke_di_bindings__ = rewrite.found
    return rewrite.found


class _Rewrite:
    def __init__(self, container: Dependencies, hints: dict[str, Any]) -> None:
        self.container = container
        self.hints = hints
        self.found: list[Binding] = []
        self.kept: list[inspect.Parameter] = []
        self.clients: list[inspect.Parameter] = []

    def add(self, argument: inspect.Parameter) -> None:
        if isinstance(argument.default, _DEPENDS_MARKER_TYPE):
            self.found.extend(_bind(argument.default.factory, self.container))
        client = client_of(self.hints.get(argument.name, argument.annotation))
        if client is None or isinstance(argument.default, Dependency):
            self.kept.append(argument)
            return
        binding = Binding(client, self.container, _FASTMCP)
        self.found.append(binding)
        marker = Depends(binding.get)
        self.clients.append(argument.replace(kind=argument.KEYWORD_ONLY, default=marker))

    def arguments(self) -> list[inspect.Parameter]:
        arguments = [*self.kept, *self.clients]
        return sorted(arguments, key=operator.attrgetter("kind"))


def _read_by_fastmcp(function: Any) -> bool:
    try:
        from uncalled_for.introspection import _parameter_cache
    except ImportError:  # pragma: no cover
        return False
    return function in _parameter_cache


def _refuse(call: Any) -> None:
    try:
        hints, names = _read(call)
    except (NameError, TypeError, ValueError):
        return
    for name in names:
        client = client_of(hints.get(name))
        if client is not None:
            shape = _shape(call)[1]
            raise TypeError(
                f'Argument "{name}" of {shape} is {sname(client)}: nuke-di fills the clients of a function or a bound '
                f"method in FastMCP, so declare a function instead"
            )


def _read(
    call: Any,
) -> tuple[dict[str, Any], Mapping[str, inspect.Parameter]]:
    hints = get_type_hints(_shape(call)[0], include_extras=True)
    return hints, inspect.signature(call).parameters


def _shape(call: Any) -> tuple[Any, str]:
    if isinstance(call, functools.partial):
        return call.func, f"a functools.partial of {sname(call.func)}"
    if inspect.isclass(call):
        return call.__init__, f"the class {sname(call)}"
    method = type(call).__call__ if callable(call) else None
    return method, f"the callable object {sname(type(call))}"
