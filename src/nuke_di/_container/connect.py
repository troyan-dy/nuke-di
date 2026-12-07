import asyncio
import logging
import time
from typing import TYPE_CHECKING

from nuke_di._container.disconnect import Disconnect
from nuke_di._container.messages import names
from nuke_di._container.order import (
    BudgetTimeoutError,
    LifecycleCancellation,
    connect_client,
    dependencies_among,
    in_dependency_order,
)
from nuke_di.errors import ConnectError, ConnectTimeoutError, InitializeDependencyError
from nuke_di.logs import CONTAINER_LOGGER, client_fields, fields
from nuke_di.naming import count
from nuke_di.types import Client

if TYPE_CHECKING:
    from nuke_di.core import Dependencies

logger = logging.getLogger(CONTAINER_LOGGER)


class _ClientStartupError(Exception):
    def __init__(self, error: BaseException) -> None:
        super().__init__(str(error))
        self.error = error


class Connect:
    def __init__(self, container: "Dependencies") -> None:
        self._container = container
        self._cancellation = LifecycleCancellation()
        self._timeout: float = 0
        self._connected: dict[type[Client], Client] = {}
        self._total = 0
        self._names: dict[type, str] = {}
        self._lifetime: object = None

    async def run(self) -> None:
        clients = self._snapshot()
        self._total = len(clients)
        prior_cancels = self._cancellation.prior_requests

        try:
            duration = await self._connect(clients, prior_cancels)
        except BaseException as exc:
            await self._rollback(exc)
            error = _startup_error(exc)
            if error is None:
                raise
        else:
            _finish_startup(self._container, self._lifetime, self._total, duration)
            return

        raise error

    async def client(self, key: type[Client], client: Client) -> None:
        name = self._names[key]
        debug = logger.isEnabledFor(logging.DEBUG)
        if debug:
            logger.debug(
                "Connecting client %s (%d/%d connected)",
                name,
                len(self._connected),
                self._total,
                extra=client_fields(name),
            )

        started = time.perf_counter()
        try:
            await connect_client(key, client, self._timeout, self._connected)
        except BudgetTimeoutError as exc:
            duration = time.perf_counter() - started
            raise _timeout_failure(name, duration, self._timeout, exc) from exc
        except BaseException as exc:
            failure = self._failure(name, time.perf_counter() - started, exc)
            if failure is None:
                raise
            raise failure from exc

        duration = time.perf_counter() - started
        if debug:
            logger.debug(
                "Connected client %s in %.3fs (%d/%d connected)",
                name,
                duration,
                len(self._connected),
                self._total,
                extra=client_fields(name, duration),
            )
        if duration > self._timeout / 2:
            logger.warning(
                "Client %s took %.2fs to connect, more than half of CONNECT_TIMEOUT_SECONDS (%gs)",
                name,
                duration,
                self._timeout,
                extra=client_fields(name, duration),
            )

    async def _connect(self, clients: dict[type[Client], Client], prior_cancels: int) -> float:
        started = time.perf_counter()
        dependencies = dependencies_among(self._container, clients)
        await in_dependency_order(clients, dependencies, self.client, prior_cancels)
        return time.perf_counter() - started

    async def _rollback(self, error: BaseException) -> None:
        deferred_cancellation = await self._cancellation.absorb_startup_cancellation(error)
        logger.debug("Connect failed, disconnecting %d connected clients", len(self._connected), extra=fields())
        await Disconnect(self._container, self._connected).run()
        self._cancellation.requeue(deferred_cancellation)

    def _snapshot(self) -> dict[type[Client], Client]:
        container = self._container
        with container._lock:
            if container.connected:
                raise already_connected("connect()")

            self._timeout = container._settings().connect_timeout
            self._names = names(container)
            clients = container._lifecycle_clients()
            self._lifetime = container._binding_lifetime
            container._state = "connecting"
            return clients

    def _failure(self, name: str, duration: float, exc: BaseException) -> Exception | None:
        if isinstance(exc, asyncio.CancelledError) and self._cancellation.group_is_cancelling():
            return None
        raised = f"{name}.connect() raised {described(exc)}"
        logger.exception("%s", raised, extra=client_fields(name, duration))
        if isinstance(exc, (SystemExit, KeyboardInterrupt, ConnectError, InitializeDependencyError)):
            return _ClientStartupError(exc)
        if isinstance(exc, (Exception, asyncio.CancelledError)):
            return ConnectError(raised)
        return None


def _finish_startup(container: "Dependencies", lifetime: object, total: int, duration: float) -> None:
    with container._lock:
        if container._binding_lifetime is lifetime:
            container._state = "connected"
            container._binding_lifetime.ready = True
    if total:
        quantity = count(total, "client")
        logger.info("Connected %s in %.2fs", quantity, duration, extra=fields(duration=duration))


def _timeout_failure(name: str, duration: float, timeout: float, exc: BudgetTimeoutError) -> ConnectTimeoutError:
    seconds = format(timeout, "g")
    location = exc.location()
    where = "" if location is None else f" (waiting at {location})"
    message = f"{name} did not connect within {seconds}s (CONNECT_TIMEOUT_SECONDS){where}"
    logger.exception("%s", message, extra=client_fields(name, duration))
    return ConnectTimeoutError(message)


def _startup_error(exc: BaseException) -> BaseException | None:
    if not isinstance(exc, BaseExceptionGroup):
        return None
    for failure in exc.exceptions:
        if isinstance(failure, _ClientStartupError):
            return failure.error
    first = exc.exceptions[0]
    if isinstance(exc, ExceptionGroup) and isinstance(first, ConnectError):
        return first
    return None


def already_connected(call: str) -> RuntimeError:
    return RuntimeError(f"{call}: already connected, call disconnect() first")


def described(exc: BaseException) -> str:
    message = str(exc)
    return f"{type(exc).__name__}: {message}" if message else type(exc).__name__
