# Recipes

← [Documentation](../../README.md#documentation)

`nuke-di` keeps its model small on purpose. Patterns that other DI libraries implement as
container features or framework adapters are short Python recipes here.

## Wrapping a third-party client

Create the object in `connect()`, close it in `disconnect()`, and expose the methods your
application calls ([ADR-0005](../adr/0005-third-party-objects-as-client-classes.md)):

```python
import httpx
from nuke_di import Client


class UsersApi(Client):
    def __init__(self) -> None:
        self._http: httpx.AsyncClient | None = None

    async def connect(self) -> None:
        self._http = httpx.AsyncClient(base_url="https://users.internal")

    async def disconnect(self) -> None:
        if self._http is not None:
            await self._http.aclose()
            self._http = None

    async def get_name(self, user_id: int) -> str:
        assert self._http is not None
        response = await self._http.get(f"/users/{user_id}")
        response.raise_for_status()
        return str(response.json()["name"])
```

## Configuration and multiple instances

Configuration is a `Client` too, typically a frozen dataclass reading environment variables when
resolved:

```python
import os
from dataclasses import dataclass, field

from nuke_di import Client


@dataclass(frozen=True)
class Settings(Client):
    database_url: str = field(default_factory=lambda: os.environ["DATABASE_URL"])
    replica_url: str = field(default_factory=lambda: os.environ["REPLICA_URL"])
```

For two instances of the same kind (primary and replica), subclass the client:

```python
class PrimaryDb(Client):
    def __init__(self, settings: Settings) -> None:
        self.url = settings.database_url


class ReplicaDb(PrimaryDb):
    def __init__(self, settings: Settings) -> None:
        self.url = settings.replica_url
```

## Per-request state

A client lives as long as its container ([ADR-0006](../adr/0006-clients-live-as-long-as-the-container.md)).
Open per-request or per-message objects (transactions, units of work) through a method on a
long-lived client:

```python
async def transfer(amount: int, db: Database) -> None:
    async with db.transaction() as tx:
        await tx.execute("...", amount)
```

## Executable scripts and CLI jobs

Keep argument parsing, signals, and exit codes in your own `main()`:

```python
# app/report.py
import argparse
import asyncio
from datetime import date

from nuke_di import Client, DI


class Reports(Client):
    async def publish(self, day: date) -> None:
        print(f"Report published for {day.isoformat()}")


async def publish_report(day: date, reports: Reports) -> None:
    await reports.publish(day)


async def run(day: date) -> None:
    injected = DI.inject(publish_report)
    async with DI:
        await injected(day)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("day", type=date.fromisoformat)
    args = parser.parse_args()
    asyncio.run(run(args.day))


if __name__ == "__main__":
    main()
```

## Servers with an explicit lifespan

Resolve clients before entering `async with deps:`, run the server with connected clients, and
finish serving before leaving the block:

```python
async def serve() -> None:
    deps = Dependencies()
    service = deps.resolve(OrderService)
    server = MyServer(service)
    async with deps:
        await server.serve()
```

## Framework recipes

Every framework below has its own built-in mechanism for lifespan and handler injection. Use
`async with deps:` around the framework lifespan and pass clients via the framework's native hook.

### Starlette and ASGI (`app.state`)

```python
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from nuke_di import Dependencies


def create_app(deps: Dependencies) -> Starlette:
    @asynccontextmanager
    async def lifespan(app: Starlette) -> AsyncIterator[None]:
        users = deps.resolve(UserService)
        async with deps:
            app.state.users = users
            try:
                yield
            finally:
                delattr(app.state, "users")

    async def get_user(request: Request) -> JSONResponse:
        users: UserService = request.app.state.users
        return JSONResponse(await users.greet(int(request.path_params["user_id"])))

    return Starlette(routes=[Route("/users/{user_id:int}", get_user)], lifespan=lifespan)
```

### Litestar (`Provide`)

```python
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import cast

from litestar import Litestar, get
from litestar.datastructures import State
from litestar.di import Provide
from litestar.params import Dependency

from nuke_di import DI


@asynccontextmanager
async def lifespan(app: Litestar) -> AsyncIterator[None]:
    users = DI.resolve(UserService)
    async with DI:
        app.state.users = users
        try:
            yield
        finally:
            delattr(app.state, "users")


def get_users(state: State) -> UserService:
    return cast(UserService, state.users)


@get("/users/{user_id:int}")
async def greet(user_id: int, users: UserService = Dependency(skip_validation=True)) -> str:
    return await users.greet(user_id)


app = Litestar([greet], dependencies={"users": Provide(get_users, sync_to_thread=False)}, lifespan=[lifespan])
```

### FastStream

```python
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from faststream import Depends, FastStream
from faststream.nats import NatsBroker

from nuke_di import DI

broker = NatsBroker()
_orders: OrderService | None = None


@asynccontextmanager
async def lifespan() -> AsyncIterator[None]:
    global _orders
    orders = DI.resolve(OrderService)
    async with DI:
        _orders = orders
        try:
            yield
        finally:
            _orders = None


def get_orders() -> OrderService:
    if _orders is None:
        raise RuntimeError("OrderService is not connected: enter the FastStream lifespan first")
    return _orders


@broker.subscriber("orders")
async def on_order(order_id: int, orders: Annotated[OrderService, Depends(get_orders)]) -> None:
    await orders.process(order_id)


app = FastStream(broker, lifespan=lifespan)
```

### aiogram (`workflow_data`)

```python
from aiogram import Bot, Dispatcher
from aiogram.filters import CommandStart
from aiogram.types import Message

from nuke_di import DI

dp = Dispatcher()


@dp.startup()
async def on_startup(dispatcher: Dispatcher) -> None:
    users = DI.resolve(UserService)
    await DI.connect()
    dispatcher.workflow_data["users"] = users


@dp.shutdown()
async def on_shutdown(dispatcher: Dispatcher) -> None:
    try:
        if DI.connected:
            await DI.disconnect()
    finally:
        dispatcher.workflow_data.pop("users", None)


@dp.message(CommandStart())
async def start(message: Message, users: UserService) -> None:
    assert message.from_user is not None
    await message.answer(await users.greet(message.from_user.id))
```

For polling-only bots, you can also resolve `users = DI.resolve(UserService)` and pass it directly to `await dp.start_polling(bot, users=users)` inside `async with DI:`.

### MCP SDK and FastMCP

For the official `mcp` SDK (`mcp>=2.0`), use `MCPServer` and `Context` from `mcp.server.mcpserver`:

```python
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from mcp.server.mcpserver import Context, MCPServer

from nuke_di import DI


@asynccontextmanager
async def lifespan(server: MCPServer) -> AsyncIterator[dict[str, UserService]]:
    users = DI.resolve(UserService)
    async with DI:
        yield {"users": users}


mcp = MCPServer("app", lifespan=lifespan)


@mcp.tool()
async def greet(user_id: int, ctx: Context) -> str:
    users: UserService = ctx.request_context.lifespan_context["users"]
    return await users.greet(user_id)
```

With the standalone `fastmcp` package, import `from fastmcp import Context, FastMCP`, annotate `lifespan(server: FastMCP)`, instantiate `FastMCP("app", lifespan=lifespan)`, and read `users: UserService = ctx.lifespan_context["users"]` inside tools.

### taskiq (`TaskiqEvents.WORKER_STARTUP`)

```python
from typing import Annotated, cast

from taskiq import InMemoryBroker, TaskiqDepends, TaskiqEvents, TaskiqState

from nuke_di import DI

broker = InMemoryBroker()


@broker.on_event(TaskiqEvents.WORKER_STARTUP)
async def startup(state: TaskiqState) -> None:
    users = DI.resolve(UserService)
    await DI.connect()
    state.users = users


@broker.on_event(TaskiqEvents.WORKER_SHUTDOWN)
async def shutdown(state: TaskiqState) -> None:
    try:
        if DI.connected:
            await DI.disconnect()
    finally:
        if hasattr(state, "users"):
            delattr(state, "users")


def get_users(state: Annotated[TaskiqState, TaskiqDepends()]) -> UserService:
    return cast(UserService, state.users)


@broker.task
async def send_greeting(user_id: int, users: Annotated[UserService, TaskiqDepends(get_users)]) -> str:
    return await users.greet(user_id)
```

`InMemoryBroker()` runs `kiq()` tasks in the background by default and its `shutdown()` does not wait for them; await `broker.wait_all()` before calling `await broker.shutdown()` (or pass `InMemoryBroker(await_inplace=True)` in tests).
