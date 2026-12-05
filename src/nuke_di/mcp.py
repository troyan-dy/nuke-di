import functools
import inspect
from collections.abc import Callable
from types import TracebackType
from typing import Annotated, Any, Final, get_args, get_origin, get_type_hints

from mcp.server.mcpserver import MCPServer, Resolve
from mcp.server.mcpserver.exceptions import InvalidSignature

from nuke_di._integration import Binding, DependsFramework, client_of, unique, wrap_lifespan
from nuke_di._integration.hints import _first_marker
from nuke_di.core import DI, Dependencies
from nuke_di.naming import sname

__all__ = ("setup",)

_MCP = DependsFramework(
    name="MCP",
    depends=Resolve,
    make_depends=Resolve,
    not_started="{client} was not started with the server: add its tool before the server starts",
    not_connected="{client} is not connected: run the server with its lifespan, e.g. `async with Client(server)`",
)

_SavedAnnotation = tuple[Any, str, Any]
_ADD_TOOL: Final = "add_tool"


def setup(server: MCPServer, container: Dependencies = DI) -> None:
    bindings: list[Binding] = []
    lowlevel = server._lowlevel_server
    lowlevel.lifespan = wrap_lifespan(lowlevel.lifespan, container, lambda: unique(bindings))
    setattr(server, _ADD_TOOL, _AddTool(server.add_tool, container, bindings))


class _AddTool:
    def __init__(self, add_tool: Callable[..., Any], container: Dependencies, bindings: list[Binding]) -> None:
        self.add_tool = add_tool
        self.container = container
        self.bindings = bindings

    def __call__(self, fn: Callable[..., Any], *args: Any, **kwargs: Any) -> None:
        with _Annotator(self.container) as annotator:
            annotator.annotate(fn)
            try:
                self.add_tool(fn, *args, **kwargs)
            except InvalidSignature as exc:
                _refuse_input_required(fn, annotator.found, exc)
                raise
            self.bindings.extend(annotator.found)


def _refuse_input_required(fn: Callable[..., Any], found: list[Binding], exc: InvalidSignature) -> None:
    if found and "InputRequiredResult" in str(exc):
        raise TypeError(
            f"{sname(fn)} takes clients and returns an InputRequiredResult: nuke-di fills clients "
            f"through the SDK's Resolve(...), which the SDK does not combine with an InputRequiredResult "
            f"of the tool itself; such a tool takes no clients"
        ) from exc


class _Annotator:
    def __init__(self, container: Dependencies) -> None:
        self.container = container
        self.found: list[Binding] = []
        self.saved: list[_SavedAnnotation] = []
        self.seen: set[int] = set()

    def __enter__(self) -> "_Annotator":
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        for function, name, annotation in reversed(self.saved):
            function.__annotations__[name] = annotation

    def annotate(self, call: Callable[..., Any]) -> None:
        function = _annotated_function(call)
        if function is None or id(function) in self.seen:
            return
        self.seen.add(id(function))
        try:
            hints = get_type_hints(function, include_extras=True)
        except NameError:
            return
        for name in inspect.signature(call).parameters:
            self._annotate_argument(function, name, hints.get(name))

    def _annotate_argument(self, function: Any, name: str, hint: Any) -> None:
        resolver = _resolver(hint)
        if resolver is not None:
            self.annotate(resolver)
            return
        client = client_of(hint)
        if client is not None:
            binding = Binding(client, self.container, _MCP)
            self.found.append(binding)
            annotations = function.__annotations__
            self.saved.append((function, name, annotations[name]))
            annotations[name] = Annotated[hint, Resolve(binding.get)]


def _annotated_function(call: Callable[..., Any]) -> Any:
    if inspect.ismethod(call):
        return call.__func__
    if inspect.isfunction(call):
        return call
    if isinstance(call, functools.partial):
        _refuse_partial(call)
        return None
    call_method = type(call).__call__
    return call_method if inspect.isfunction(call_method) else None


def _refuse_partial(call: functools.partial[Any]) -> None:
    try:
        hints = get_type_hints(call.func, include_extras=True)
    except NameError:
        return
    for name in inspect.signature(call).parameters:
        client = client_of(hints.get(name))
        if client is not None:
            raise TypeError(
                f'Argument "{name}" of a functools.partial of {sname(call.func)} is {sname(client)}: nuke-di fills '
                f"the clients of a function, a bound method or a callable object, so declare a function instead"
            )


def _resolver(hint: Any) -> Callable[..., Any] | None:
    if get_origin(hint) is not Annotated:
        return None
    marker = _first_marker(get_args(hint)[1:], Resolve)
    return None if marker is None else marker.fn
