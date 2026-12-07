# nuke-di

[![Release](https://img.shields.io/github/v/release/troyan-dy/nuke-di)](https://github.com/troyan-dy/nuke-di/releases/latest)
[![Python](https://img.shields.io/pypi/pyversions/nuke-di)](https://pypi.org/project/nuke-di/)
[![CI](https://github.com/troyan-dy/nuke-di/actions/workflows/ci.yml/badge.svg)](https://github.com/troyan-dy/nuke-di/actions/workflows/ci.yml)
[![Coverage](https://img.shields.io/badge/coverage-100%25-brightgreen)](https://github.com/troyan-dy/nuke-di/blob/master/docs/guide/development.md)
[![License](https://img.shields.io/pypi/l/nuke-di)](https://github.com/troyan-dy/nuke-di/blob/master/LICENSE)

Predictable, type-hint based dependency injection and async lifecycle management for Python.

Dependencies are plain subclasses of `Client` with type-hinted `__init__` parameters and async
`connect()` / `disconnect()` hooks. `nuke-di` builds the dependency tree once, connects every
client concurrently as soon as its own dependencies are ready, and disconnects them in reverse order.

It has no runtime dependencies and includes a first-party FastAPI integration plus short native
recipes for scripts, workers, and other async frameworks.

- [Installation](#installation) · [Quick start](#quick-start) · [Principles](#principles) · [FastAPI](#fastapi) · [Performance](#performance) · [Documentation](#documentation)

## Installation

```bash
pip install nuke-di
```

Requires Python 3.11+.

## Quick start

```python
import asyncio

from nuke_di import DI, Client


class Database(Client):
    async def connect(self) -> None:
        print("database: connected")

    async def disconnect(self) -> None:
        print("database: disconnected")

    async def fetch_user(self, user_id: int) -> str:
        return f"user-{user_id}"


class UserService(Client):
    def __init__(self, db: Database) -> None:
        self._db = db

    async def greet(self, user_id: int) -> str:
        name = await self._db.fetch_user(user_id)
        return f"Hello, {name}!"


async def handler(user_id: int, users: UserService) -> str:
    return await users.greet(user_id)


async def main() -> None:
    injected = DI.inject(handler)  # resolves UserService -> Database

    async with DI:  # connect() every client, disconnect() on exit
        print(await injected(42))


asyncio.run(main())
```

```text
database: connected
Hello, user-42!
database: disconnected
```

What happened:

1. `DI.inject(handler)` read the type hints of `handler`, found `UserService`, saw that it needs
   `Database` in `__init__`, and built both. `user_id: int` is not a `Client`, so the caller still
   passes it.
2. `async with DI` connected every client, dependencies first, and disconnected them in reverse
   order on exit. Calling `injected(42)` outside `async with DI` raises `RuntimeError` so
   unconnected clients never leak silently.
3. Every `Client` in a container is a singleton for the lifetime of that container.

## Principles

- **One dependency model.** A `Client` subclass with type-hinted `__init__` and async
  `connect()` / `disconnect()` is the entire registration API: no provider functions, no modules,
  no qualifiers, no scopes. Wrap third-party objects in a `Client` subclass.
- **Type hints are the wiring.** A client asks for its dependencies in `__init__`, a function in
  its signature. Nothing else names them.
- **Concurrent startup, ordered shutdown.** Each client connects as soon as its own dependencies
  have, concurrently with every other ready client. A failing `connect()` rolls back already
  connected clients; a failing `disconnect()` does not stop the others.
- **Fail fast and visibly.** Invalid signatures and cycles fail before any I/O starts. Timeouts
  report the deepest user await frame when available. There are no connect retries: restarting is
  the orchestrator's job.
- **Tests swap clients before wiring.** Create a fresh `Dependencies()` per test (or use the `di`
  pytest fixture) and call `deps.mock(Database, FakeDatabase())` before `resolve()` / `inject()`.
- **Pure Python.** Zero runtime dependencies in the core; `fastapi` is an optional extra.

**Not for you if:** you want per-request DI scopes (`Depends` / `dishka`), interface-to-implementation
binding (`bind(Protocol, Impl)`), or sync-only injection (`injector`).

![Six clients connecting by their own dependencies: Consumer and Http start once Kafka and Redis have connected, the startup takes 0.35s](https://raw.githubusercontent.com/troyan-dy/nuke-di/66f74f76407da320cfc97ef22b761d85e298eddd/docs/connect-now.svg)

## FastAPI

Path operations and FastAPI `Depends()` functions take clients directly by type hint:

```bash
pip install "nuke-di[fastapi]"
```

```python
# app/api.py
from typing import Annotated

from fastapi import Depends, FastAPI, Header

from app.clients import Database, UserService
from nuke_di import DI, Dependencies
from nuke_di.fastapi import setup


async def get_user(user_id: int, users: UserService) -> str:
    return await users.greet(user_id)


async def current_user(x_user_id: Annotated[int, Header()], db: Database) -> str:
    return await db.fetch_user(x_user_id)


async def me(user: Annotated[str, Depends(current_user)]) -> str:
    return user


def create_app(container: Dependencies = DI) -> FastAPI:
    app = FastAPI()
    setup(app, container)  # before routes: connects clients on startup, disconnects on shutdown
    app.add_api_route("/users/{user_id}", get_user)
    app.add_api_route("/me", me)
    return app


app = create_app()
```

Importing the module builds nothing, so each test passes a fresh container with `mock()`:

```python
# tests/test_api.py
from fastapi.testclient import TestClient

from app.api import create_app
from app.clients import Database
from nuke_di import Dependencies


class FakeDatabase(Database):
    async def fetch_user(self, user_id: int) -> str:
        return "alice"


def test_get_user() -> None:
    deps = Dependencies()
    deps.mock(Database, FakeDatabase())
    with TestClient(create_app(deps)) as client:
        assert client.get("/users/1").json() == "Hello, alice!"
        assert client.get("/me", headers={"X-User-Id": "7"}).json() == "alice"
```

Routers (`ClientRouter`), websockets, app lifespans, and Strawberry GraphQL are covered in
[FastAPI](https://github.com/troyan-dy/nuke-di/blob/master/docs/guide/fastapi.md). For Starlette,
Litestar, FastStream, aiogram, MCP, taskiq, and CLI scripts, see
[Recipes](https://github.com/troyan-dy/nuke-di/blob/master/docs/guide/recipes.md).

## Performance

`nuke-di` connects independent branches concurrently, so startup wall time matches the longest
dependency chain rather than the sum of all client connections:

```console
$ uv run --group compare python benchmarks/compare.py --only connect --summary
nuke-di 1.14.3 · CPython 3.11.7 · macOS-26.6.2-arm64-arm-64bit · commit 17c8815 · N = 10, 100, 1000 · 20 repeats
nuke-di 1.14.3 · dishka 1.10.1 · wireup 2.12.1 · dependency-injector 4.49.1 · injector 0.24.0

| Lower is better                          | nuke-di     | dishka         | wireup         | dependency-injector | injector |
|------------------------------------------|------------:|---------------:|---------------:|--------------------:|---------:|
| Startup: 8 clients, connect() of 1–60 ms | **70.8 ms** | 156 ms (2.2×)  | 157 ms (2.2×)  | **71.5 ms**         | —        |
| Shutdown: the same 8 clients             | **18.8 ms** | 30.9 ms (1.6×) | 30.5 ms (1.6×) | 26.0 ms (1.4×)      | —        |
| Startup: the product page, 21 clients    | **335 ms**  | 3.41 s (10.2×) | 3.41 s (10.2×) | **337 ms**          | —        |
| Shutdown: the product page               | **365 ms**  | 850 ms (2.3×)  | 850 ms (2.3×)  | 657 ms (1.8×)       | —        |
```

See [Benchmarks](https://github.com/troyan-dy/nuke-di/blob/master/docs/benchmarks.md) for cold/warm
resolution timings, methodology, and comparisons across Python 3.11–3.14.

## Documentation

- [Clients](https://github.com/troyan-dy/nuke-di/blob/master/docs/guide/clients.md): `Client`, the lifecycle, dataclass clients, connect order, supported annotation shapes, and timeout diagnostics
- [The container](https://github.com/troyan-dy/nuke-di/blob/master/docs/guide/container.md): `Dependencies` and `DI`, `resolve()`, `inject()`, `mock()`, `flush()`, and thread safety
- [Lifecycle guarantees](https://github.com/troyan-dy/nuke-di/blob/master/docs/guide/lifecycle.md): ordering, failures, cancellation, and regression tests
- [Recipes](https://github.com/troyan-dy/nuke-di/blob/master/docs/guide/recipes.md): third-party wrappers, configuration, per-request state, CLI scripts, Starlette, Litestar, FastStream, aiogram, MCP, and taskiq
- [FastAPI](https://github.com/troyan-dy/nuke-di/blob/master/docs/guide/fastapi.md): `setup()`, `ClientRouter`, websockets, app factories, and Strawberry GraphQL
- [Testing](https://github.com/troyan-dy/nuke-di/blob/master/docs/guide/testing.md): fresh containers, `mock()`, the `di` and `global_di` pytest fixtures, and wiring checks
- [Configuration](https://github.com/troyan-dy/nuke-di/blob/master/docs/guide/configuration.md): client timeouts and the disconnect deadline
- [Errors](https://github.com/troyan-dy/nuke-di/blob/master/docs/guide/errors.md): every exception and when it is raised
- [Coding agents](https://github.com/troyan-dy/nuke-di/blob/master/docs/guide/agents.md): the Agent Skill, `AGENTS.md` block, `llms.txt`, and Context7
- [Development](https://github.com/troyan-dy/nuke-di/blob/master/docs/guide/development.md): lint, 100% branch coverage, and releases
- [Examples](https://github.com/troyan-dy/nuke-di/blob/master/examples/README.md): runnable end-to-end applications with outputs and tests
- [Benchmarks](https://github.com/troyan-dy/nuke-di/blob/master/docs/benchmarks.md): cold/warm resolution, connect timing, and library comparisons

## License

[MIT](LICENSE)
