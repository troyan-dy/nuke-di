import contextlib
import threading
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, Literal, TypeAlias, TypeVar, cast, overload

from nuke_di._container import (
    Connect,
    already_connected,
    disconnect_all,
    inject_function,
    not_a_client,
    resolve_locked,
    resolve_refused,
)
from nuke_di._container.registry import BindingLifetime, ClientClass, Registration
from nuke_di._container.replacements import (
    autospec,
    check_mockable,
    check_overridable,
    close_override,
    exit_override,
    register_replacement,
)
from nuke_di.naming import display_names
from nuke_di.options import DependenciesSettings
from nuke_di.types import Client, ClientT, isclient

ReturnT = TypeVar("ReturnT")

_Override: TypeAlias = tuple[ClientClass, Client]
_Lifecycle: TypeAlias = Literal["connecting", "connected", "disconnecting"]


@dataclass(eq=False, repr=False)
class Dependencies:  # noqa: WPS214
    settings: DependenciesSettings | None = None
    _clients: dict[ClientClass, Registration] = field(default_factory=dict, init=False)
    _state: _Lifecycle | None = field(default=None, init=False)
    _binding_lifetime: BindingLifetime = field(default_factory=BindingLifetime, init=False)
    _overrides: list[_Override] = field(default_factory=list, init=False)
    _resolving: list[type[Client]] = field(default_factory=list, init=False)
    _resolving_set: set[type[Client]] = field(default_factory=set, init=False)
    _injecting: Callable[..., Any] | None = field(default=None, init=False)
    _lock: threading.RLock = field(default_factory=threading.RLock, init=False)

    def __repr__(self) -> str:
        with self._lock:
            names = display_names(self._clients)
            resolved = self._lifecycle_clients()
            clients = ", ".join(names[key] for key in resolved)
            replacements = ", ".join(names[key] for key in names if key not in resolved)
            return f"Dependencies(connected={self.connected}, clients=[{clients}], replacements=[{replacements}])"

    def __copy__(self) -> "Dependencies":
        raise TypeError("Dependencies cannot be copied; create a fresh container")

    async def __aenter__(self) -> None:
        await self.connect()

    async def __aexit__(self, *args: Any) -> None:
        await self.disconnect()

    @property
    def clients(self) -> Mapping[ClientClass, Client]:
        with self._lock:
            return MappingProxyType({key: entry.client for key, entry in self._clients.items()})

    @property
    def connected(self) -> bool:
        return self._state is not None

    def flush(self) -> None:
        with self._lock:
            if self.connected:
                raise already_connected("flush()")

            self._reset()

    async def connect(self) -> None:
        await Connect(self).run()

    async def disconnect(self) -> None:
        await disconnect_all(self)

    def resolve(self, client_class: type[ClientT]) -> ClientT:
        state = self._state
        if state == "disconnecting":
            raise resolve_refused(client_class, state)

        try:
            entry = self._clients.get(client_class)
        except TypeError:
            entry = None
        if entry is not None:
            return cast(ClientT, entry.client)

        if state is not None:
            raise resolve_refused(client_class, state)
        if not isclient(client_class):
            raise not_a_client(client_class)

        with self._lock:
            return resolve_locked(self, client_class)

    def inject(self, func: Callable[..., ReturnT]) -> Callable[..., ReturnT]:
        with self._lock:
            return inject_function(self, func)

    @overload
    def mock(self, client_class: type[ClientT], new: None = None) -> Any: ...

    @overload
    def mock(self, client_class: type[ClientT], new: ClientT) -> ClientT: ...

    def mock(self, client_class: type[ClientT], new: ClientT | None = None) -> Any:
        if not isclient(client_class):
            raise not_a_client(client_class)
        with self._lock:
            current = check_mockable(self, client_class, new)
            if current is not None:
                return current

            replacement = autospec(client_class) if new is None else new
            register_replacement(self, client_class, replacement)
            return replacement

    @overload
    def override(self, client_class: type[ClientT], new: None = None) -> contextlib.AbstractContextManager[Any]: ...

    @overload
    def override(self, client_class: type[ClientT], new: ClientT) -> contextlib.AbstractContextManager[ClientT]: ...

    @contextlib.contextmanager
    def override(self, client_class: type[ClientT], new: ClientT | None = None) -> Iterator[Any]:
        with self._lock:
            name = check_overridable(self, client_class)
            replacement = self.mock(client_class, new)
            entry: _Override = (client_class, replacement)
            self._overrides.append(entry)
        try:
            yield replacement
        except BaseException:
            close_override(self, entry)
            raise

        exit_override(self, entry, name)

    def _reset(self) -> None:
        with self._lock:
            self._binding_lifetime.valid = False
            self._binding_lifetime = BindingLifetime()
            self._clients = {key: Registration(client, None) for key, client in self._overrides}
            self._state = None

    def _lifecycle_clients(self) -> dict[ClientClass, Client]:
        entries = self._clients.items()
        return {key: entry.client for key, entry in entries if entry.dependencies is not None}

    def _settings(self) -> DependenciesSettings:
        if self.settings is None:
            self.settings = DependenciesSettings()
        return self.settings


DI = Dependencies()
