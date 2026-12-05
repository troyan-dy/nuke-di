from collections.abc import Callable, Mapping
from types import MappingProxyType
from typing import Annotated, Any

from nuke_di._integration import DependsFramework, Framework
from nuke_di.core import Dependencies
from tests.integration_contract.clients import Broken, Greeter, ReplacementStore, Store
from tests.integration_contract.outcomes import _chain, _events, _expect, _failed_start, _send


async def _handler(framework: Framework, make_app: Any, run: Any) -> None:

    async def handler(greeter: Greeter) -> None:
        _events.append(greeter.greet())

    async with run(make_app(Dependencies(), handler), True) as send:
        await _send(send)
    _expect(_events, ["store: connected", "Hello, store!", "store: disconnected"])


async def _dependency(framework: Framework, make_app: Any, run: Any) -> None:
    assert isinstance(framework, DependsFramework)

    async def greeting(greeter: Greeter) -> str:
        return greeter.greet()

    async def handler(text: Annotated[str, framework.make_depends(greeting)]) -> None:
        _events.append(text)

    async with run(make_app(Dependencies(), handler), True) as send:
        await _send(send)
    _expect(_events, ["store: connected", "Hello, store!", "store: disconnected"])


async def _override(framework: Framework, make_app: Any, run: Any) -> None:

    async def handler(greeter: Greeter) -> None:
        _events.append(greeter.greet())

    container = Dependencies()
    app = make_app(container, handler)
    with container.override(Store, ReplacementStore()):
        async with run(app, True) as send:
            await _send(send)
    _expect(_events, ["Hello, replacement!"])


async def _not_connected(framework: Framework, make_app: Any, run: Any) -> None:

    async def handler(greeter: Greeter) -> None:
        _events.append(greeter.greet())  # pragma: no cover

    expected = framework.not_connected.format(client="Greeter")
    try:
        async with run(make_app(Dependencies(), handler), False) as send:
            await _send(send)
    except Exception as exc:
        if not any(expected in str(error) for error in _chain(exc)):
            raise AssertionError(f"expected an error with {expected!r}, got {exc!r}") from exc
    else:
        raise AssertionError(f"the handler ran without the lifespan; expected an error with {expected!r}")
    _expect(_events, [])


async def _failed_connect(framework: Framework, make_app: Any, run: Any) -> None:

    async def handler(broken: Broken) -> None:
        _events.append("handler")  # pragma: no cover

    container = Dependencies()
    expected = "Broken.connect() raised OSError"
    try:
        async with run(make_app(container, handler), True) as send:
            await _send(send)
    except Exception as exc:
        if not any(_failed_start(error) for error in _chain(exc)):
            raise AssertionError(f"expected a ConnectError with {expected!r} about Broken, got {exc!r}") from exc
    else:
        raise AssertionError(f"the app started; expected a ConnectError with {expected!r}")
    if container.connected or container.clients:
        raise AssertionError("the container was left connected or not flushed after the failed startup")
    _expect(_events, [])


CASE_NOTES: Mapping[Callable[..., Any], str] = MappingProxyType(
    {
        _handler: "a handler takes a client by type hint, connected for the time the app runs",
        _dependency: "a dependency of a handler takes a client by type hint",
        _override: "override() before startup replaces a client the handler gets through another client",
        _not_connected: "a handler called without the app's lifespan raises the framework's \"not connected\" error",
        _failed_connect: (
            "a failed connect() fails the app's startup with a ConnectError and leaves the container flushed"
        ),
    }
)
