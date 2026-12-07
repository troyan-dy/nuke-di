from __future__ import annotations

import gc
import inspect
import sys
import threading
import weakref
from collections.abc import AsyncIterator, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, asynccontextmanager
from importlib import util as importlib_util
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any, TypeAlias, cast

import pytest
from fastapi import APIRouter, Depends, FastAPI, Header, Request, WebSocket
from fastapi import routing as fastapi_routing
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from pydantic import BaseModel, ConfigDict, TypeAdapter

from nuke_di import DI, Client, ConnectError, Dependencies
from nuke_di.fastapi import ClientRoute, ClientRouter, setup
from nuke_di.fastapi.lifespan import running
from nuke_di.fastapi.rewrite import bind
from tests.sequences import repeated

if TYPE_CHECKING:
    from decimal import Decimal

events: list[str] = []

LAZY_INCLUDES = hasattr(fastapi_routing, "_IncludedRouter")
MERGES_LIFESPANS = hasattr(fastapi_routing, "_merge_lifespan_context")


@pytest.fixture(autouse=True)
def clear_events() -> Iterator[None]:
    events.clear()
    yield
    DI.flush()


class Database(Client):
    async def connect(self) -> None:
        events.append("database: connected")

    async def disconnect(self) -> None:
        events.append("database: disconnected")

    async def fetch_user(self, user_id: int) -> str:
        return f"user-{user_id}"


class UserService(Client):
    def __init__(self, db: Database) -> None:
        self.db = db

    async def greet(self, user_id: int) -> str:
        name = await self.db.fetch_user(user_id)
        return f"Hello, {name}!"


class FakeDatabase(Database):
    async def fetch_user(self, user_id: int) -> str:
        return "alice"


class Session(Client): ...


class Pooled(Client):
    async def connect(self) -> None:
        events.append("pooled: connected")


class Broken(Client):
    async def connect(self) -> None:
        raise OSError("unreachable")


class Exiting(Client):
    async def connect(self) -> None:
        sys.exit(3)


class Unbuildable(Client):
    def __init__(self, retries: int) -> None:
        self.retries = retries


class CustomRoute(APIRoute): ...


def make_app(deps: Dependencies, **kwargs: Any) -> FastAPI:
    app = FastAPI(**kwargs)
    setup(app, deps)
    return app


async def greet(user_id: int, users: UserService) -> str:
    return await users.greet(user_id)


def test_endpoint_gets_client_by_type_hint() -> None:
    deps = Dependencies()
    app = make_app(deps)
    app.get("/users/{user_id}")(greet)

    with TestClient(app) as client:
        events.append("serving")
        assert client.get("/users/42").json() == "Hello, user-42!"

    assert events == ["database: connected", "serving", "database: disconnected"]
    assert deps.clients == {}


def sync_greet(users: UserService) -> str:
    return type(users).__name__


def test_sync_endpoint() -> None:
    app = make_app(Dependencies())
    app.get("/")(sync_greet)

    with TestClient(app) as client:
        assert client.get("/").json() == "UserService"


async def documented(user_id: int, users: Annotated[UserService, "the users"]) -> str:
    return await users.greet(user_id)


def test_annotated_client_without_depends() -> None:
    app = make_app(Dependencies())
    app.get("/users/{user_id}")(documented)

    with TestClient(app) as client:
        assert client.get("/users/1").json() == "Hello, user-1!"


def test_clients_stay_out_of_openapi() -> None:
    app = make_app(Dependencies())
    app.get("/users/{user_id}")(greet)

    documented = app.openapi()["paths"]["/users/{user_id}"]["get"]["parameters"]

    assert [parameter["name"] for parameter in documented] == ["user_id"]


async def greet_directly() -> None:
    assert await greet(7, UserService(FakeDatabase())) == "Hello, alice!"


async def test_endpoint_stays_callable_directly() -> None:
    app = make_app(Dependencies())
    app.get("/users/{user_id}")(greet)

    await greet_directly()


async def two_sessions(first: Session, second: Session, users: UserService) -> bool:
    return first is second


def test_arguments_of_the_same_type_share_a_client() -> None:
    app = make_app(Dependencies())
    app.get("/")(two_sessions)

    with TestClient(app) as client:
        assert client.get("/").json() is True


async def current_user(users: UserService) -> AsyncIterator[str]:
    try:
        yield await users.greet(1)
    except ValueError as exc:
        events.append(f"current_user saw {exc}")
        raise


async def me(user: Annotated[str, Depends(current_user)]) -> str:
    return user


CURRENT_USER_DEPENDS: Any = Depends(current_user)


async def me_by_default(user: str = CURRENT_USER_DEPENDS) -> str:
    return user


async def fails(user: Annotated[str, Depends(current_user)]) -> str:
    raise ValueError("boom")


def test_dependency_with_yield_gets_client() -> None:
    app = make_app(Dependencies())
    app.get("/annotated")(me)
    app.get("/default")(me_by_default)
    app.get("/fails")(fails)

    with TestClient(app, raise_server_exceptions=False) as client:
        assert client.get("/annotated").json() == "Hello, user-1!"
        assert client.get("/default").json() == "Hello, user-1!"
        assert client.get("/fails").status_code == 500

    assert "current_user saw boom" in events


async def app_audit(db: Database) -> None:
    events.append("app audit")


async def router_audit(db: Database) -> None:
    events.append("router audit")


async def route_audit(db: Database) -> None:
    events.append("route audit")


async def ping() -> str:
    return "pong"


def test_app_router_and_route_dependencies_get_clients() -> None:
    deps = Dependencies()
    app = make_app(deps, dependencies=[Depends(app_audit)])
    router = ClientRouter(container=deps, dependencies=[Depends(router_audit)])
    router.get("/ping", dependencies=[Depends(route_audit)])(ping)
    app.include_router(router, prefix="/r")

    with TestClient(app) as client:
        assert client.get("/r/ping").json() == "pong"

    assert sorted(events[1:-1]) == ["app audit", "route audit", "router audit"]


def test_dependency_overrides_still_apply() -> None:
    app = make_app(Dependencies())
    app.get("/")(me)
    app.dependency_overrides[current_user] = lambda: "overridden"

    with TestClient(app) as client:
        assert client.get("/").json() == "overridden"


def test_mock_before_startup() -> None:
    deps = Dependencies()
    deps.mock(Database, FakeDatabase())
    app = make_app(deps)
    app.get("/users/{user_id}")(greet)

    with TestClient(app) as client:
        assert client.get("/users/1").json() == "Hello, alice!"

    assert "database: connected" not in events


def test_global_container_by_default() -> None:
    app = FastAPI()
    setup(app)
    app.get("/users/{user_id}")(greet)

    assert app.router.route_class is ClientRoute
    with TestClient(app) as client:
        assert client.get("/users/3").json() == "Hello, user-3!"
        assert DI.connected
    assert not DI.connected


def test_router_on_global_container_by_default() -> None:
    app = FastAPI()
    setup(app)
    router = ClientRouter()
    router.get("/users/{user_id}")(greet)
    app.include_router(router)

    assert router.route_class is ClientRoute
    with TestClient(app) as client:
        assert client.get("/users/4").json() == "Hello, user-4!"


def test_plain_router_with_client_route() -> None:
    app = FastAPI()
    setup(app)
    router = APIRouter(route_class=ClientRoute)
    router.get("/users/{user_id}")(greet)
    app.include_router(router)

    with TestClient(app) as client:
        assert client.get("/users/5").json() == "Hello, user-5!"


async def outer_audit(db: Database) -> None:
    events.append("outer audit")


async def include_audit(db: Database) -> None:
    events.append("include audit")


def test_nested_router_dependencies_get_clients() -> None:
    deps = Dependencies()
    app = make_app(deps)
    inner = ClientRouter(container=deps)
    inner.get("/ping")(ping)
    outer = ClientRouter(container=deps, dependencies=[Depends(outer_audit)])
    outer.include_router(inner, prefix="/in", dependencies=[Depends(include_audit)])
    app.include_router(outer, prefix="/out")

    with TestClient(app) as client:
        assert client.get("/out/in/ping").json() == "pong"

    assert sorted(events[1:-1]) == ["include audit", "outer audit"]


def test_router_route_class_must_match_its_container() -> None:
    with pytest.raises(TypeError, match=r"route_class=CustomRoute does not fill clients"):
        ClientRouter(route_class=CustomRoute)

    other = ClientRouter(container=Dependencies()).route_class
    assert not issubclass(other, ClientRoute)
    with pytest.raises(TypeError, match=r"route_class=ContainerRoute does not fill clients"):
        ClientRouter(route_class=other)


def test_app_include_router_dependencies_get_clients() -> None:
    deps = Dependencies()
    app = make_app(deps)
    router = ClientRouter(container=deps)
    router.get("/ping")(ping)
    app.include_router(router, dependencies=[Depends(include_audit)])

    with TestClient(app) as client:
        assert client.get("/ping").json() == "pong"

    assert events[1:-1] == ["include audit"]


def test_router_of_another_container_is_refused() -> None:
    app = make_app(Dependencies())
    module_router = ClientRouter()
    outer = ClientRouter(container=Dependencies())

    expected = r"the router fills clients from another container than this app"
    with pytest.raises(TypeError, match=expected):
        app.include_router(module_router)
    with pytest.raises(TypeError, match=r"the router fills clients from another container than this router"):
        outer.include_router(module_router)


async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    events.append("app: startup")
    yield
    events.append("app: shutdown")


def test_app_lifespan_runs_inside_connected_clients() -> None:
    app = make_app(Dependencies(), lifespan=asynccontextmanager(lifespan))
    app.get("/users/{user_id}")(greet)

    with TestClient(app):
        ...

    assert events == ["database: connected", "app: startup", "app: shutdown", "database: disconnected"]


async def broken(broken: Broken) -> None: ...


def test_app_restarts_with_fresh_clients() -> None:
    app = make_app(Dependencies())
    app.get("/users/{user_id}")(greet)

    with TestClient(app) as client:
        assert client.get("/users/1").json() == "Hello, user-1!"
    with TestClient(app) as client:
        assert client.get("/users/2").json() == "Hello, user-2!"

    assert events == repeated(["database: connected", "database: disconnected"], 2)


def test_failed_connect_fails_startup_and_forgets_clients() -> None:
    deps = Dependencies()
    app = make_app(deps)
    app.get("/")(broken)

    with pytest.raises(ConnectError, match=r"Broken.connect\(\) raised OSError") as excinfo, TestClient(app):
        ...

    assert isinstance(excinfo.value.__cause__, OSError)
    assert not deps.connected
    assert deps.clients == {}


async def unbuildable(client: Unbuildable) -> None: ...


def test_failed_resolution_fails_startup_and_flushes() -> None:
    deps = Dependencies()
    app = make_app(deps)
    app.get("/users/{user_id}")(greet)
    app.get("/")(unbuildable)

    with pytest.raises(TypeError, match=r'Argument "retries" of "Unbuildable\.__init__"'), TestClient(app):
        ...

    assert deps.clients == {}


async def test_container_connected_before_startup_is_left_alone() -> None:
    deps = Dependencies()
    app = make_app(deps)
    app.get("/users/{user_id}")(greet)
    deps.resolve(Database)
    await deps.connect()

    with pytest.raises(RuntimeError, match="already connected"), TestClient(app):
        ...

    assert deps.connected
    await deps.disconnect()


class Pagination:
    def __init__(self, page: int = 1) -> None:
        self.page = page


async def paged(pagination: Annotated[Pagination, Depends()], users: UserService) -> int:
    return pagination.page


def test_class_dependency_is_left_to_fastapi() -> None:
    app = make_app(Dependencies())
    app.get("/")(paged)

    with TestClient(app) as client:
        assert client.get("/", params={"page": 3}).json() == 3


class Auth:
    def __init__(self, users: UserService, user_id: int = 1) -> None:
        self.users = users
        self.user_id = user_id


async def whoami(auth: Annotated[Auth, Depends()]) -> str:
    return await auth.users.greet(auth.user_id)


async def whoami_by_class(auth: Annotated[Auth, Depends(Auth)]) -> str:
    return await auth.users.greet(auth.user_id)


def test_class_dependency_gets_clients() -> None:
    app = make_app(Dependencies())
    app.get("/annotated")(whoami)
    app.get("/default")(whoami_by_class)

    with TestClient(app) as client:
        assert client.get("/annotated", params={"user_id": 2}).json() == "Hello, user-2!"
        assert client.get("/default").json() == "Hello, user-1!"


async def test_failed_startup_of_another_app_keeps_the_running_one() -> None:
    deps = Dependencies()
    first, second = make_app(deps), make_app(deps)
    first.get("/users/{user_id}")(greet)

    with TestClient(first) as client:
        with pytest.raises(RuntimeError, match="already connected"), TestClient(second):
            ...

        assert client.get("/users/1").json() == "Hello, user-1!"


def make_closure_app(deps: Dependencies) -> FastAPI:
    app = make_app(deps)

    @app.get("/")
    async def endpoint(pooled: Pooled) -> None: ...

    return app


def test_routes_of_dropped_apps_are_not_connected() -> None:
    deps = Dependencies()
    make_closure_app(deps)
    gc.collect()

    with TestClient(make_closure_app(deps)):
        ...

    assert events.count("pooled: connected") == 1


def collectable_container() -> weakref.ref[Dependencies]:
    deps = Dependencies()
    app = make_app(deps)
    app.get("/users/{user_id}")(greet)
    return weakref.ref(deps)


def test_container_is_garbage_collected() -> None:
    collected = collectable_container()
    gc.collect()

    assert collected() is None


async def optional(db: Database | None = None) -> None: ...


def test_optional_client_is_not_filled() -> None:
    app = make_app(Dependencies())

    with pytest.raises(TypeError, match=r"Database is a nuke-di client.*not as an optional"):
        app.get("/")(optional)


def test_request_without_lifespan_explains() -> None:
    app = make_app(Dependencies())
    app.get("/users/{user_id}")(greet)

    expected = r"UserService is not connected: start the app with its lifespan, e\.g\. `with TestClient\(app\)`"
    with pytest.raises(RuntimeError, match=expected):
        TestClient(app).get("/users/1")


async def plain(users: UserService) -> None: ...


def test_router_without_route_class_explains() -> None:
    router = APIRouter()

    with pytest.raises(TypeError, match=r"UserService is a nuke-di client, not a pydantic type.*FastAPI"):
        router.get("/")(plain)


async def unserved(users: UserService) -> None: ...


def test_app_without_setup_explains() -> None:
    router = ClientRouter(container=Dependencies())
    router.get("/")(unserved)
    app = FastAPI()
    app.include_router(router)

    with pytest.raises(RuntimeError, match=r"UserService is not connected: start the app with its lifespan"):
        TestClient(app).get("/")


def test_function_on_two_containers_sequentially() -> None:
    first_app = make_app(Dependencies())
    second = Dependencies()
    second.mock(Database, FakeDatabase())
    second_app = make_app(second)
    first_app.get("/users/{user_id}")(greet)
    second_app.get("/users/{user_id}")(greet)

    with TestClient(first_app) as client_a:
        assert client_a.get("/users/1").json() == "Hello, user-1!"
    with TestClient(second_app) as client_b:
        assert client_b.get("/users/1").json() == "Hello, alice!"


async def database_audit(db: Database) -> None:
    class_name = type(db).__name__
    events.append(f"audit: {class_name}")


def audits() -> list[str]:
    return [event for event in events if event.startswith("audit")]


def audited(*class_names: str) -> list[str]:
    return [f"audit: {class_name}" for class_name in class_names for _ in range(4)]


def make_nested_app(deps: Dependencies) -> FastAPI:
    app = make_app(deps)
    inner = ClientRouter(container=deps, dependencies=[Depends(database_audit)])
    inner.get("/users/{user_id}")(greet)
    inner.get("/me")(by_header)
    inner.websocket("/chat")(chat)
    outer = ClientRouter(container=deps)
    outer.get("/users/{user_id}")(greet)
    outer.include_router(inner, prefix="/inner", dependencies=[Depends(database_audit)])
    app.include_router(outer, prefix="/outer", dependencies=[Depends(database_audit)])
    return app


def served(client: TestClient) -> list[str]:
    answers = [
        client.get("/outer/users/1").json(),
        client.get("/outer/inner/users/2").json(),
        client.get("/outer/inner/me", headers={"X-User-Id": "3"}).json(),
    ]
    with client.websocket_connect("/outer/inner/chat") as ws:
        ws.send_text("4")
        answers.append(ws.receive_text())
    return answers


def test_included_routes_of_an_app_built_before_another_container() -> None:
    second = Dependencies()
    second.mock(Database, FakeDatabase())
    first_app = make_nested_app(Dependencies())
    second_app = make_nested_app(second)

    with TestClient(first_app) as client:
        assert served(client) == ["Hello, user-1!", "Hello, user-2!", "user-3", "Hello, user-1!: Hello, user-4!"]
    with TestClient(second_app) as client:
        assert served(client) == ["Hello, alice!", "Hello, alice!", "alice", "Hello, alice!: Hello, alice!"]

    assert audits() == audited("Database", "FakeDatabase")


def test_shared_handler_refuses_two_running_apps_at_once() -> None:
    first_app = make_nested_app(Dependencies())

    with TestClient(first_app):
        second_app = make_nested_app(Dependencies())
        with pytest.raises(RuntimeError, match="filled for another app that is running"), TestClient(second_app):
            ...


class _SlowInit(Client):
    gate: tuple[threading.Event, threading.Event] | None = None

    def __init__(self) -> None:
        if self.gate is not None:
            started, proceed = self.gate
            started.set()
            assert proceed.wait(timeout=2)


class _SlowConnect(Client):
    gate: tuple[threading.Event, threading.Event] | None = None

    async def connect(self) -> None:
        if self.gate is not None:
            started, proceed = self.gate
            started.set()
            assert proceed.wait(timeout=2)


def _run_blocked_second_app(
    gates: tuple[threading.Event, threading.Event],
    app: FastAPI,
) -> BaseException | None:
    started, proceed = gates
    assert started.wait(timeout=2)
    try:
        with TestClient(app):
            return None
    except RuntimeError as exc:
        return exc
    finally:
        proceed.set()


def _assert_concurrent_conflict(
    monkeypatch: pytest.MonkeyPatch,
    gate_owner: type[_SlowInit] | type[_SlowConnect],
    apps: tuple[FastAPI, FastAPI],
    expected_error: str,
    probe: tuple[str, str],
) -> None:
    gates = (threading.Event(), threading.Event())
    monkeypatch.setattr(gate_owner, "gate", gates)
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(_run_blocked_second_app, gates, apps[1])
        with TestClient(apps[0]) as client:
            error = future.result(timeout=5)
            assert isinstance(error, RuntimeError) and expected_error in str(error)
            assert client.get(probe[0]).json() == probe[1]


def test_shared_handler_refuses_concurrent_startup_and_keeps_winner_alive(monkeypatch: pytest.MonkeyPatch) -> None:
    async def shared(slow: _SlowInit) -> str:
        return type(slow).__name__

    first_app, second_app = make_app(Dependencies()), make_app(Dependencies())
    first_app.get("/who")(shared)
    second_app.get("/who")(shared)
    _assert_concurrent_conflict(
        monkeypatch,
        _SlowInit,
        (first_app, second_app),
        "filled for another app that is running",
        ("/who", "_SlowInit"),
    )


def test_same_container_refuses_concurrent_startup_before_connected(monkeypatch: pytest.MonkeyPatch) -> None:
    async def first_route(slow: _SlowConnect) -> str:
        return "first"

    async def second_route(slow: _SlowConnect) -> str:
        return "second"

    shared = Dependencies()
    first_app, second_app = make_app(shared), make_app(shared)
    first_app.get("/first")(first_route)
    second_app.get("/second")(second_route)
    _assert_concurrent_conflict(
        monkeypatch,
        _SlowConnect,
        (first_app, second_app),
        "already connected",
        ("/first", "first"),
    )


def test_stopped_app_cannot_borrow_clients_from_another_running_app() -> None:
    async def who(db: Database) -> str:
        return type(db).__name__

    deps_a = Dependencies()
    deps_a.mock(Database, FakeDatabase())
    app_a, app_b = make_app(deps_a), make_app(Dependencies())
    app_a.get("/who")(who)
    app_b.get("/who")(who)

    with TestClient(app_b) as client_b:
        assert client_b.get("/who").json() == "Database"

    with TestClient(app_a) as client_a:
        assert client_a.get("/who").json() == "FakeDatabase"
        with pytest.raises(RuntimeError, match="is not connected"):
            TestClient(app_b).get("/who")


def test_plain_app_without_lifespan_raises_not_connected() -> None:
    async def who(db: Database) -> str:
        return type(db).__name__

    plain = FastAPI()
    router = ClientRouter(container=Dependencies())
    router.get("/who")(who)
    plain.include_router(router)
    with pytest.raises(RuntimeError, match="is not connected"):
        TestClient(plain).get("/who")


def test_setup_allows_foreign_api_router_with_container_attribute() -> None:
    class ForeignRoute(APIRoute):
        container = "foreign"

    def plain_ok() -> str:
        return "ok"

    app = make_app(Dependencies())
    router = APIRouter(route_class=ForeignRoute)
    router.get("/foreign")(plain_ok)
    app.include_router(router)

    with TestClient(app) as client:
        assert client.get("/foreign").json() == "ok"


def make_api(deps: Dependencies) -> FastAPI:
    api = make_app(deps)
    api.get("/users/{user_id}")(greet)
    router = ClientRouter(container=deps)
    router.get("/me")(by_header)
    api.include_router(router)
    return api


def served_by_api(client: TestClient) -> list[str]:
    user = client.get("/users/1").json()
    me = client.get("/me", headers={"X-User-Id": "2"}).json()
    return [user, me]


@pytest.mark.skipif(not MERGES_LIFESPANS, reason="FastAPI runs the lifespan of an included router")
def test_router_of_an_app_included_into_another_app() -> None:
    root = FastAPI()
    root.include_router(make_api(Dependencies()).router)

    with TestClient(root) as client:
        assert served_by_api(client) == ["Hello, user-1!", "user-2"]


def test_routes_of_an_app_served_by_another_app() -> None:
    api = make_api(Dependencies())
    root = FastAPI(lifespan=api.router.lifespan_context)
    root.router.routes.extend(api.routes)

    with TestClient(root) as client:
        assert served_by_api(client) == ["Hello, user-1!", "user-2"]


@pytest.mark.parametrize("set_up", [True, False], ids=["set up", "plain"])
def test_mounted_app_sharing_functions_with_its_parent(set_up: bool) -> None:
    deps = Dependencies()
    parent = make_api(deps)
    child = make_app(deps) if set_up else FastAPI()
    child.get("/users/{user_id}")(greet)
    child.get("/me")(by_header)
    parent.mount("/child", child)

    with TestClient(parent) as client:
        assert client.get("/child/users/1").json() == "Hello, user-1!"
        assert client.get("/child/me", headers={"X-User-Id": "2"}).json() == "user-2"


def test_app_without_setup_on_a_running_container() -> None:
    deps = Dependencies()
    router = ClientRouter(container=deps)
    router.get("/users/{user_id}")(greet)
    api = make_app(deps)
    api.include_router(router)
    plain = FastAPI()
    plain.include_router(router)

    with TestClient(api), TestClient(plain) as client:
        assert client.get("/users/1").json() == "Hello, user-1!"


async def _probe_first(db: Database) -> str:
    return type(db).__name__


async def _probe_second(db: Database) -> str:
    return type(db).__name__


def test_two_independent_apps_on_distinct_containers_run_at_once() -> None:
    second = Dependencies()
    second.mock(Database, FakeDatabase())
    first_app, second_app = make_app(Dependencies()), make_app(second)
    first_app.get("/who")(_probe_first)
    second_app.get("/who")(_probe_second)

    with TestClient(first_app) as client_a, TestClient(second_app) as client_b:
        assert client_a.get("/who").json() == "Database"
        assert client_b.get("/who").json() == "FakeDatabase"


def test_setup_refuses_foreign_route_class() -> None:
    app = FastAPI()
    app.router.route_class = CustomRoute

    with pytest.raises(TypeError, match=r"app\.router\.route_class is CustomRoute"):
        setup(app, Dependencies())


def test_setup_keeps_derived_route_class() -> None:
    derived = type("Derived", (ClientRoute,), {})
    app = FastAPI()
    app.router.route_class = derived

    setup(app)

    assert app.router.route_class is derived


def test_setup_refuses_route_class_of_another_container() -> None:
    app = FastAPI()
    app.router.route_class = ClientRoute

    with pytest.raises(TypeError, match=r"app\.router\.route_class is ClientRoute"):
        setup(app, Dependencies())


def test_setup_twice() -> None:
    deps = Dependencies()
    app = make_app(deps)

    with pytest.raises(TypeError, match=r"setup\(\) was already called for this app"):
        setup(app, deps)


async def price() -> Decimal:
    return cast("Decimal", 3)


async def priced(amount: Annotated[int, Depends(price)], users: UserService) -> int:
    return amount


def test_dependency_with_unevaluable_hints_is_left_to_fastapi() -> None:
    app = make_app(Dependencies())
    app.get("/")(priced)

    with TestClient(app) as client:
        assert client.get("/").json() == 3


async def greeting_of(users: UserService) -> str:
    return await users.greet(5)


GREETING_DEPENDS: Any = Depends(greeting_of)


async def merged_context(request: Request, greeting: str = GREETING_DEPENDS, label: str = "ok") -> Decimal:
    path = request.url.path
    return cast("Decimal", f"{path}: {greeting}")


merged_context.__annotations__ = {"request": Request, "greeting": str, "return": "Decimal"}


async def with_context(context: Annotated[str, Depends(merged_context)]) -> str:
    return context


def test_dependency_with_an_unevaluable_hint_still_reaches_its_dependencies() -> None:
    app = make_app(Dependencies())
    app.get("/context")(with_context)

    with TestClient(app) as client:
        assert client.get("/context").json() == "/context: Hello, user-5!"


DEFERRED = """
from typing import TYPE_CHECKING, Annotated

if TYPE_CHECKING:
    from decimal import Decimal


async def deferred_context(request: Request, greeting: str = Depends(greeting_of)) -> Decimal:
    return f"{request.url.path}: {greeting}"


async def with_deferred(context: Annotated[str, Depends(deferred_context)]) -> str:
    return context
"""


@pytest.mark.skipif(sys.version_info < (3, 14), reason="annotations evaluated when read, Python 3.14")
def test_dependency_with_a_deferred_unevaluable_hint_still_reaches_its_dependencies(tmp_path: Path) -> None:
    module_path = tmp_path / "deferred_fastapi_case.py"
    module_path.write_text(DEFERRED, encoding="utf-8")
    spec = importlib_util.spec_from_file_location("deferred_fastapi_case", module_path)
    assert spec is not None and spec.loader is not None
    module = importlib_util.module_from_spec(spec)
    module.__dict__.update(Request=Request, Depends=Depends, greeting_of=greeting_of)
    spec.loader.exec_module(module)

    app = make_app(Dependencies())
    app.get("/deferred")(module.with_deferred)

    with TestClient(app) as client:
        assert client.get("/deferred").json() == "/deferred: Hello, user-5!"


def test_pydantic_explains_client_type() -> None:
    with pytest.raises(TypeError, match="UserService is a nuke-di client, not a pydantic type"):
        TypeAdapter(UserService)
    with pytest.raises(TypeError, match="UserService is a nuke-di client, not a pydantic type"):
        TypeAdapter(Holder).json_schema()


class Holder(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    users: UserService


def test_pydantic_arbitrary_types_still_work() -> None:
    users = UserService(Database())

    assert Holder(users=users).users is users


def test_routes_outside_the_app_are_not_connected() -> None:
    deps = Dependencies()
    app = make_app(deps)
    app.get("/users/{user_id}")(greet)
    unused = ClientRouter(container=deps)
    unused.get("/")(two_pooled)

    with TestClient(app):
        ...

    assert "pooled: connected" not in events


async def two_pooled(pooled: Pooled) -> None: ...


class Prefix:
    def __call__(self, prefix: str = "Dear") -> str:
        return prefix


async def addressed(prefix: Annotated[str, Depends(Prefix())], users: UserService) -> str:
    greeting = await users.greet(1)
    return f"{prefix} {greeting}"


def test_callable_object_dependency_is_left_to_fastapi() -> None:
    app = make_app(Dependencies())
    app.get("/")(addressed)

    with TestClient(app) as client:
        assert client.get("/").json() == "Dear Hello, user-1!"


def test_app_router_include_router_is_tracked_too() -> None:
    deps = Dependencies()
    app = make_app(deps)
    router = ClientRouter(container=deps)
    router.get("/users/{user_id}")(greet)
    app.router.include_router(router, dependencies=[Depends(include_audit)])

    with TestClient(app) as client:
        assert client.get("/users/1").json() == "Hello, user-1!"

    assert "include audit" in events


NOT_STARTED = r"UserService was not started with the app: include the router of its route .* plain APIRouter"


def test_route_the_app_does_not_know_explains() -> None:
    deps = Dependencies()
    app = make_app(deps)
    hidden = ClientRouter(container=deps)
    hidden.get("/users/{user_id}")(greet)
    plain = APIRouter()
    plain.include_router(hidden)
    app.include_router(plain)

    with TestClient(app) as client:
        if not LAZY_INCLUDES:
            assert client.get("/users/1").json() == "Hello, user-1!"
            return
        with pytest.raises(RuntimeError, match=NOT_STARTED):
            client.get("/users/1")


def test_distinct_containers_have_distinct_route_classes() -> None:
    deps = Dependencies()
    original = ClientRouter(container=deps).route_class

    other = ClientRouter(container=Dependencies()).route_class

    assert other is not original
    assert original.__name__ == other.__name__ == "ContainerRoute"


def test_class_dependency_signature_has_no_return_annotation() -> None:
    app = make_app(Dependencies())
    app.get("/annotated")(whoami)

    assert inspect.signature(Auth).return_annotation is inspect.Signature.empty


async def header_user(x_user_id: Annotated[int, Header()], db: Database) -> str:
    return await db.fetch_user(x_user_id)


async def by_header(user: Annotated[str, Depends(header_user)]) -> str:
    return user


def test_dependency_with_header_and_client() -> None:
    app = make_app(Dependencies())
    app.get("/me")(by_header)

    with TestClient(app) as client:
        assert client.get("/me", headers={"X-User-Id": "7"}).json() == "user-7"


async def chat(websocket: WebSocket, user: Annotated[str, Depends(current_user)], users: UserService) -> None:
    await websocket.accept()
    user_id = int(await websocket.receive_text())
    greeting = await users.greet(user_id)
    await websocket.send_text(f"{user}: {greeting}")
    await websocket.close()


def test_websocket_endpoint_gets_clients() -> None:
    deps = Dependencies()
    deps.mock(Database, FakeDatabase())
    app = make_app(deps, dependencies=[Depends(app_audit)])
    app.websocket("/chat", dependencies=[Depends(route_audit)])(chat)

    with TestClient(app) as client:
        assert chatted(client, "/chat", "2") == "Hello, alice!: Hello, alice!"

    assert sorted(events) == ["app audit", "route audit"]


def chatted(client: TestClient, path: str, text: str) -> str:
    with client.websocket_connect(path) as ws:
        ws.send_text(text)
        return ws.receive_text()


def test_websocket_of_included_routers_gets_clients() -> None:
    deps = Dependencies()
    app = make_app(deps)
    inner = ClientRouter(container=deps, dependencies=[Depends(router_audit)])
    inner.websocket("/chat")(chat)
    outer = ClientRouter(container=deps, dependencies=[Depends(outer_audit)])
    outer.include_router(inner, prefix="/in", dependencies=[Depends(include_audit)])
    app.include_router(outer, prefix="/out")

    with TestClient(app) as client:
        assert chatted(client, "/out/in/chat", "2") == "Hello, user-1!: Hello, user-2!"

    assert sorted(events[1:-1]) == ["include audit", "outer audit", "router audit"]


def test_websocket_added_without_decorator_gets_clients() -> None:
    deps = Dependencies()
    app = make_app(deps)
    router = ClientRouter(container=deps)
    router.add_api_websocket_route("/chat", chat)
    app.add_api_websocket_route("/app-chat", chat)
    app.include_router(router)

    with TestClient(app) as client:
        for path in ("/chat", "/app-chat"):
            assert chatted(client, path, "3") == "Hello, user-1!: Hello, user-3!"


def test_websocket_of_a_router_the_app_does_not_include_starts_nothing() -> None:
    deps = Dependencies()
    app = make_app(deps)
    app.get("/ping")(ping)
    ClientRouter(container=deps).websocket("/chat")(chat)

    with TestClient(app):
        assert events == []


async def plain_chat(websocket: WebSocket, users: UserService) -> None: ...


def test_websocket_on_plain_router_explains() -> None:
    router = APIRouter(route_class=ClientRoute)

    with pytest.raises(TypeError, match=r"UserService is a nuke-di client, not a pydantic type"):
        router.websocket("/chat")(plain_chat)


class _Unreadable(type):
    @property
    def __signature__(cls) -> inspect.Signature:
        raise NameError("name 'Missing' is not defined")


class Unreadable(metaclass=_Unreadable):
    def __init__(self, users: UserService) -> None: ...


def test_bind_leaves_an_unreadable_signature_to_the_framework() -> None:
    assert bind(Unreadable, Dependencies()) == []


async def test_running_forgets_the_bindings_when_disconnect_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    async def handler(users: UserService) -> str:
        return await users.greet(1)

    async def failing_disconnect() -> None:
        raise RuntimeError("disconnect failed")

    container = Dependencies()
    bindings = bind(handler, container)
    with pytest.raises(RuntimeError, match="disconnect failed"):
        async with running(container, bindings):
            monkeypatch.setattr(container, "disconnect", failing_disconnect)

    assert [binding.instance for binding in bindings] == [None]


def test_system_exit_during_startup_is_wrapped() -> None:
    async def failing(exiting: Exiting) -> None: ...

    app = make_app(Dependencies())
    app.get("/")(failing)

    with pytest.raises(RuntimeError, match=r"nuke-di clients failed to start: 3"), TestClient(app):
        ...


async def _first_dep() -> int:
    return 1


async def _second_dep(db: Database) -> int:
    assert isinstance(db, Database)
    return 2


_FirstDependsAlias: TypeAlias = Annotated[int, Depends(_first_dep)]


def test_depends_default_and_nested_annotated_follow_fastapi_order() -> None:
    async def custom_db(db: Database) -> Database:
        return db

    custom_depends = Depends(custom_db)

    async def endpoint(
        db: Database = custom_depends,
        picked: Annotated[_FirstDependsAlias, Depends(_second_dep)] = 0,
    ) -> list[object]:
        return [type(db).__name__, picked]

    app = make_app(Dependencies())
    app.get("/order")(endpoint)
    with TestClient(app) as client:
        assert client.get("/order").json() == ["Database", 2]


def test_plain_app_with_client_router_cannot_borrow_other_running_container() -> None:
    async def who(db: Database) -> str:
        return type(db).__name__

    deps_a = Dependencies()
    deps_a.mock(Database, FakeDatabase())
    app_a = make_app(deps_a)
    app_a.get("/who")(who)

    plain_b = FastAPI()
    router_b = ClientRouter(container=Dependencies())
    router_b.get("/who")(who)
    plain_b.include_router(router_b)

    with TestClient(app_a) as client_a:
        assert client_a.get("/who").json() == "FakeDatabase"
        with pytest.raises(RuntimeError, match="is not connected"):
            TestClient(plain_b).get("/who")


def test_plain_app_without_setup_or_running_container_raises_not_connected() -> None:
    async def who(db: Database) -> str:
        return type(db).__name__

    make_app(Dependencies()).get("/who")(who)
    plain = FastAPI()
    plain.get("/who")(who)
    with pytest.raises(RuntimeError, match="is not connected"):
        TestClient(plain).get("/who")


class _SlowDisconnect(Client):
    gate: tuple[threading.Event, threading.Event] | None = None

    async def disconnect(self) -> None:
        if self.gate is not None:
            started, proceed = self.gate
            started.set()
            assert proceed.wait(timeout=2)


def _enter_app(app: FastAPI) -> None:
    with TestClient(app):
        return


def test_client_is_not_exposed_while_connecting_or_disconnecting(monkeypatch: pytest.MonkeyPatch) -> None:
    async def probe(slow: _SlowConnect) -> str:
        return type(slow).__name__

    gates = (threading.Event(), threading.Event())
    monkeypatch.setattr(_SlowConnect, "gate", gates)
    app = make_app(Dependencies())
    app.get("/probe")(probe)

    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(_enter_app, app)
        assert gates[0].wait(timeout=2)
        with ExitStack() as stack:
            stack.callback(future.result, timeout=5)
            stack.callback(gates[1].set)
            with pytest.raises(RuntimeError, match="is not connected"):
                TestClient(app).get("/probe")


def _stop_while_blocked(client: TestClient, app: FastAPI, gates: tuple[threading.Event, threading.Event]) -> None:
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(client.__exit__, None, None, None)
        assert gates[0].wait(timeout=2)
        with pytest.raises(RuntimeError, match="is not connected"):
            TestClient(app).get("/probe")
        gates[1].set()
        future.result(timeout=5)


def test_client_is_cleared_before_disconnect_completes(monkeypatch: pytest.MonkeyPatch) -> None:
    async def probe(slow: _SlowDisconnect) -> str:
        return type(slow).__name__

    gates = (threading.Event(), threading.Event())
    monkeypatch.setattr(_SlowDisconnect, "gate", gates)
    app = make_app(Dependencies())
    app.get("/probe")(probe)
    client = TestClient(app)
    client.__enter__()
    _stop_while_blocked(client, app, gates)


def test_rejected_include_router_does_not_connect_clients(monkeypatch: pytest.MonkeyPatch) -> None:
    connected: list[str] = []

    async def record_connect(self: Database) -> None:
        connected.append("connected")

    async def route(db: Database) -> str:
        return type(db).__name__

    monkeypatch.setattr(Database, "connect", record_connect)
    deps = Dependencies()
    app = make_app(deps)
    bad_router = ClientRouter(container=deps)
    bad_router.get("/item")(route)
    with pytest.raises(AssertionError):
        app.include_router(bad_router, prefix="bad")

    with TestClient(app):
        assert connected == []


def test_setup_twice_after_include_router_still_raises() -> None:
    deps = Dependencies()
    app = make_app(deps)
    app.include_router(ClientRouter(container=deps))

    with pytest.raises(TypeError, match=r"setup\(\) was already called for this app"):
        setup(app, deps)


def test_concurrent_client_router_creation_reuses_one_route_class() -> None:
    deps = Dependencies()

    def make_router(_: int) -> ClientRouter:
        return ClientRouter(container=deps)

    with ThreadPoolExecutor(max_workers=4) as pool:
        routers = list(pool.map(make_router, range(4)))
    assert len({router.route_class for router in routers}) == 1
