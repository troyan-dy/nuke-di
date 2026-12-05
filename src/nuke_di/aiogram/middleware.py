from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import Dispatcher
from aiogram.dispatcher.middlewares.base import BaseMiddleware
from aiogram.types import TelegramObject

from nuke_di._integration import Binding
from nuke_di.aiogram.framework import _AIOGRAM, _RESERVED, Arguments
from nuke_di.aiogram.signatures import _client_arguments
from nuke_di.core import Dependencies
from nuke_di.naming import sname
from nuke_di.types import Client


class _Clients(BaseMiddleware):
    def __init__(self, dp: Dispatcher, container: Dependencies) -> None:
        self.dp = dp
        self.container = container
        self.found = _Found(container, _RESERVED)
        self.started = False

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],  # noqa: WPS110
    ) -> Any:
        callback = data["handler"].callback
        arguments = self._arguments_of(callback)
        if not arguments:
            return await handler(event, data)
        return await handler(event, self._fill(data, arguments, callback))

    def late(self, binding: Binding) -> Client:
        if self.started and self.container.connected:
            try:
                return self.container.resolve(binding.client_class)
            except RuntimeError:
                return binding.require()
        return binding.require()

    def shutdown_arguments(self, kwargs: dict[str, Any]) -> dict[str, Any]:
        taken = sorted(kwargs.keys() & self.found.lifecycle.keys())
        if taken:
            name = taken[0]
            client = self.found.lifecycle[name].client_class
            raise TypeError(
                f'"{name}" is passed to emit_shutdown(), but it is the client '
                f"{sname(client)} of a startup or shutdown handler: rename the "
                f"argument or the key"
            )
        return {**kwargs, **self.lifecycle()}

    def lifecycle(self) -> dict[str, Client]:
        return {name: binding.require() for name, binding in self.found.lifecycle.items()}

    def _arguments_of(self, callback: Any) -> Arguments:
        found = self.found
        entry = found.arguments.get(id(callback))
        if entry is None or entry[0] is not callback:
            entry = (callback, found.of(callback))
            found.arguments[id(callback)] = entry
        return entry[1]

    def _fill(
        self,
        update_data: dict[str, Any],
        arguments: Arguments,
        callback: Any,
    ) -> dict[str, Any]:
        filled = dict(update_data)
        for name, binding in arguments:
            if name in filled:
                raise TypeError(
                    f'"{name}" is in the data of the update already, and {sname(callback)} takes the client '
                    f"{sname(binding.client_class)} under that name: a filter, a middleware or feed_update() passed "
                    f"it; rename the argument or the key"
                )
            instance = binding.instance
            filled[name] = self.late(binding) if instance is None else instance
        return filled


class _Found:
    def __init__(self, container: Dependencies, reserved: frozenset[str]) -> None:
        self.container = container
        self.reserved = reserved
        self.bindings: dict[type[Client], Binding] = {}
        self.arguments: dict[int, tuple[Any, Arguments]] = {}
        self.lifecycle: dict[str, Binding] = {}

    def of(self, call: Any) -> Arguments:
        found = []
        for name, client in _client_arguments(call):
            if name in self.reserved:
                raise TypeError(
                    f'Argument "{name}" of {sname(call)} is {sname(client)}, but aiogram passes "{name}" to '
                    f"handlers itself: rename the argument"
                )
            binding = self.bindings.get(client)
            if binding is None:
                binding = Binding(client, self.container, _AIOGRAM)
                self.bindings[client] = binding
            found.append((name, binding))
        return tuple(found)

    def add_lifecycle(self, name: str, binding: Binding) -> None:
        known = self.lifecycle.setdefault(name, binding)
        if known is not binding:
            raise TypeError(
                f'Argument "{name}" of the startup and shutdown handlers is '
                f"{sname(known.client_class)} and {sname(binding.client_class)}: aiogram passes them "
                f"the same arguments by name, so give different clients different names"
            )
