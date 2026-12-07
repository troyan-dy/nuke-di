---
name: nuke-di
description: Use when writing, changing, reviewing or testing Python code that uses nuke-di (import nuke_di) - Client classes, DI.resolve / DI.inject, nuke_di.fastapi, mock(), the di / global_di pytest fixtures, and native framework recipes. Gives the whole model and what not to write - no provider functions, interface binding, per-request scopes, overrides, or connect retries.
---

# nuke-di

nuke-di is a small dependency injection library for async Python. Its whole model fits on this
page, and it deliberately lacks features other DI libraries have. Write code in its shape, not in
the shape of dishka, dependency-injector, injector, wireup, or FastAPI `Depends`.

Full manual in one file: https://raw.githubusercontent.com/troyan-dy/nuke-di/master/llms-full.txt

## Canonical rules

- A dependency is a `nuke_di.Client` subclass whose `__init__` takes its dependencies as type-hinted arguments; the type hint is the only registration.
- Do I/O in `async def connect()` and release it in `async def disconnect()`; `__init__` only stores its arguments.
- Wrap a third-party object (an httpx client, a database pool) in a `Client` subclass that creates it in `connect()`; there are no provider or factory functions (ADR-0005).
- Depend on concrete `Client` subclasses: there is no `bind(Protocol, Impl)`, no qualifiers, and no multibinding; swap clients in tests with `mock()` (ADR-0008).
- A client lives as long as its container: there are no per-request or per-message scopes; open per-request state through a method on a client (ADR-0006).
- Build new clients (`resolve()`) and bind callables (`inject()`) before connecting. Call `inject()`-bound callables that capture clients only inside `async with container:` (while connected), and re-bind after a flush or disconnect.
- Never retry or wait in `connect()`: it fails fast and the orchestrator restarts the process (ADR-0009).
- The application or framework owns CLI arguments, signals, and task supervision. Use `nuke_di.fastapi` (`setup()`, `ClientRouter`, `ClientRoute`) for FastAPI, and native framework lifespans with `async with deps:` for scripts, Starlette, Litestar, FastStream, aiogram, MCP, and taskiq.
- Prefer a fresh `Dependencies()` per test (or the `di` / `global_di` pytest fixtures) and register `mock()` before anything is resolved; verify wiring with a test calling `Dependencies().inject(...)`.

## The model

- **A dependency is a class**: a subclass of `Client` whose `__init__` takes its own dependencies
  as type-hinted arguments. The type hint is the only registration; there is no container setup.
- **`__init__` only stores**; I/O goes into `async def connect()`, cleanup into
  `async def disconnect()`. Both are optional.
- **One instance per container**: a `Client` lives as long as its container. `DI` is the global
  container; `Dependencies()` is a fresh one.
- **Lifecycle**: build the tree (`deps.resolve(client_class)`, `deps.inject(func)`, or
  `nuke_di.fastapi.setup(app)`), then `async with deps:` connects every client, dependencies first,
  and disconnects them in reverse on exit. During startup and while connected, `resolve()` returns
  a client the container already holds. Build new clients before connecting.
- **A function takes clients by type hint** too: `deps.inject(handler)` binds every argument whose
  type hint is a client. The caller supplies other arguments. Optional and positional-only clients
  are rejected. Call a client-bound function only while connected, and bind again before the next
  start after a flush or disconnect.

```python
import asyncio

from nuke_di import DI, Client


class Settings(Client):
    database_url = "postgresql://localhost/app"


class Database(Client):
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._pool: Pool | None = None

    async def connect(self) -> None:
        self._pool = await create_pool(self._settings.database_url)

    async def disconnect(self) -> None:
        if self._pool is not None:
            await self._pool.close()

    async def fetch_user(self, user_id: int) -> str: ...


class UserService(Client):
    def __init__(self, db: Database) -> None:
        self._db = db

    async def greet(self, user_id: int) -> str:
        name = await self._db.fetch_user(user_id)
        return f"Hello, {name}!"


async def handler(user_id: int, users: UserService) -> str: ...


async def main() -> None:
    injected = DI.inject(handler)  # builds UserService -> Database -> Settings
    async with DI:  # connect() all, disconnect() all on exit
        await injected(42)


asyncio.run(main())
```

## Recipes

- **FastAPI**: `from nuke_di.fastapi import ClientRouter, setup`; call `setup(app, container)`
  right after `app = FastAPI()`, before declaring routes; use `ClientRouter(container=container)` for
  sub-routers. Put `create_app(container: Dependencies = DI)` behind a factory for isolated tests.
- **Other frameworks & scripts**: use native lifespans and state (`app.state`, `Provide`,
  `workflow_data`, `TaskiqDepends`, MCP lifespan context, explicit `asyncio.run(main())`) with
  `async with deps:`. See [Recipes](https://github.com/troyan-dy/nuke-di/blob/master/docs/guide/recipes.md).
- **Tests**: create a fresh `Dependencies()` (or use the `di` / `global_di` pytest fixtures), call
  `deps.mock(ClientClass, fake)` before `resolve()` / `inject()`, and enter `async with deps:`.
  See [Testing](https://github.com/troyan-dy/nuke-di/blob/master/docs/guide/testing.md).

```python
from nuke_di import Dependencies


async def test_greet(di: Dependencies) -> None:
    di.mock(Database).fetch_user.return_value = "alice"
    users = di.resolve(UserService)
    async with di:
        assert await users.greet(1) == "Hello, alice!"
```

## Do not write

Each of these was proposed and rejected; the container has no API for them and will not get one.

| Do not write | Write instead | Why |
|---|---|---|
| Provider or factory functions, `@provide`, generator providers, registering an instance or a lambda | A `Client` subclass that creates the object in `connect()` | [ADR-0005](https://github.com/troyan-dy/nuke-di/blob/master/docs/adr/0005-third-party-objects-as-client-classes.md) |
| `bind(Protocol, Impl)`, an `__init__` argument typed with a `Protocol` / ABC, qualifiers (`Annotated[Postgres, "replica"]`), `list[Plugin]` multibinding | Depend on the concrete client; a subclass per instance; `mock()` in tests | [ADR-0008](https://github.com/troyan-dy/nuke-di/blob/master/docs/adr/0008-clients-depend-on-concrete-clients.md) |
| Request / session / message scopes, a client per request | A long-lived `Client` with a method that opens the per-request object | [ADR-0006](https://github.com/troyan-dy/nuke-di/blob/master/docs/adr/0006-clients-live-as-long-as-the-container.md) |
| Retries, backoff or "wait until ready" loops in `connect()` | Let `connect()` raise; the orchestrator restarts the process | [ADR-0009](https://github.com/troyan-dy/nuke-di/blob/master/docs/adr/0009-connect-is-fail-fast.md) |
| I/O in `__init__`, or building a new client while connected | Store arguments in `__init__`, do I/O in `connect()`, and resolve new clients before startup | The container needs the full dependency tree at startup |
| FastAPI `Depends(get_db)` or `DI.inject` per route to reach a client | A route argument typed with the client, after `setup(app)` | The integration does it |
| `@entrypoint` or `DI.override()` | Explicit `asyncio.run(main())` and `Dependencies()` + `mock()` | Simpler, predictable startup and test isolation |
| Process options, signal handlers or task supervision in DI | Use the application or framework lifecycle | The container only manages clients |

## Check the result

```python
@pytest.mark.parametrize("handler", [sync_handler, process_job])
def test_wiring(handler: Callable[..., object]) -> None:
    Dependencies().inject(handler)
```

Every exception: https://github.com/troyan-dy/nuke-di/blob/master/docs/guide/errors.md
