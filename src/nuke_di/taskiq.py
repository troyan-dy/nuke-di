import inspect
from collections.abc import Callable, Iterable
from contextlib import AsyncExitStack
from typing import Annotated, Any, Final, get_args, get_origin, get_type_hints

from taskiq import AsyncBroker, TaskiqDepends, TaskiqEvents, TaskiqState

from nuke_di._integration import Binding, DependsFramework, bind, client_of, running, unique
from nuke_di._integration.hints import _first_marker, _hint_class
from nuke_di.core import DI, Dependencies

__all__ = ("setup",)


_TASKIQ_DEPENDS_TYPE: type[Any] = type(TaskiqDepends())
_MARK_ATTR: Final = "__nuke_di__"
_TASK_ATTR: Final = "task"
_SHUTDOWN_ATTR: Final = "shutdown"

_TASKIQ = DependsFramework(
    name="taskiq",
    depends=_TASKIQ_DEPENDS_TYPE,
    make_depends=TaskiqDepends,
    not_started=(
        "{client} was not started with the worker: register its task on the broker, or import the module that "
        "declares it, before the worker starts"
    ),
    not_connected=(
        "{client} is not connected: the clients connect when the worker starts; run tasks with `taskiq worker`, "
        "or start an InMemoryBroker with `await broker.startup()` before kicking them"
    ),
    per_container=False,
)


def setup(broker: AsyncBroker, container: Dependencies = DI) -> None:
    if getattr(broker, _MARK_ATTR, False):
        raise TypeError("setup() was already called for this broker")
    tasks = broker.get_all_tasks()
    for task in tasks.values():
        _rewrite(task.original_func, container)
    receiver = getattr(broker, "receiver", None)
    if receiver is not None:
        receiver.known_tasks.difference_update(tasks)
    setattr(broker, _TASK_ATTR, _Task(broker.task, container))
    worker = _Worker(broker, container)
    broker.event_handlers[TaskiqEvents.WORKER_STARTUP].insert(0, worker.startup)
    setattr(broker, _SHUTDOWN_ATTR, worker)
    setattr(broker, _MARK_ATTR, True)


def _rewrite(func: Callable[..., Any], container: Dependencies) -> list[Binding]:
    _refuse_client_classes(func, set())
    return bind(func, container, _TASKIQ)


def _refuse_client_classes(call: Any, seen: set[int]) -> None:
    if id(call) in seen:
        return
    seen.add(id(call))
    try:
        hints, arguments = _read(call)
    except (NameError, TypeError, ValueError):
        return
    for argument in arguments:
        hint = hints.get(argument.name, argument.annotation)
        if inspect.isclass(call) and client_of(hint, _TASKIQ.depends) is not None:
            raise TypeError(
                f"{call.__qualname__} takes clients in __init__ and is a taskiq dependency: taskiq builds it from "
                f"its own __init__, which nuke-di does not rewrite; take it by type hint without TaskiqDepends() "
                f"if it is a client, or take its clients in a dependency function"
            )
        dependency = _dependency_of(argument, hint)
        if dependency is not None:
            _refuse_client_classes(dependency, seen)


def _read(call: Any) -> tuple[dict[str, Any], Iterable[inspect.Parameter]]:
    init = call.__init__ if inspect.isclass(call) else call
    hints = get_type_hints(init, include_extras=True)
    return hints, inspect.signature(init).parameters.values()


def _dependency_of(argument: inspect.Parameter, hint: Any) -> Any:
    if client_of(hint, _TASKIQ.depends) is not None:
        return None
    marker: Any = None
    if isinstance(argument.default, _TASKIQ.depends):
        marker = argument.default
    elif get_origin(hint) is Annotated:
        marker = _first_marker(reversed(get_args(hint)[1:]), _TASKIQ.depends)
    dependency = None if marker is None else (marker.dependency or _hint_class(hint))
    return dependency if inspect.isclass(dependency) or inspect.isfunction(dependency) else None


class _Task:
    def __init__(self, task: Callable[..., Any], container: Dependencies) -> None:
        self.original = task
        self.container = container

    def __call__(self, task_name: Any = None, **labels: Any) -> Any:
        if callable(task_name):
            _rewrite(task_name, self.container)
            return self.original(task_name, **labels)
        register = self.original(task_name, **labels)

        def decorator(func: Callable[..., Any]) -> Any:
            _rewrite(func, self.container)
            return register(func)

        return decorator


class _Worker:
    def __init__(self, broker: AsyncBroker, container: Dependencies) -> None:
        self.broker = broker
        self.container = container
        self.shutdown = broker.shutdown
        self.stack: AsyncExitStack | None = None

    async def __call__(self) -> None:
        try:
            await self._drain()
        except BaseException:
            await self._close_stack()
            raise
        await self._close_stack()

    async def startup(self, state: TaskiqState) -> None:
        stack = AsyncExitStack()
        await stack.enter_async_context(running(self.container, self._bindings()))
        self.stack = stack

    def _bindings(self) -> list[Binding]:
        tasks = self.broker.get_all_tasks().values()
        return unique(binding for task in tasks for binding in _rewrite(task.original_func, self.container))

    async def _drain(self) -> None:
        wait_all = getattr(self.broker, "wait_all", None)
        if self.stack is not None and wait_all is not None:
            await wait_all()
        await self.shutdown()

    async def _close_stack(self) -> None:
        stack = self.stack
        self.stack = None
        if stack is not None:
            await stack.aclose()
