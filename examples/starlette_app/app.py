from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from functools import partial

from nuke_di import DI, Dependencies
from starlette import status
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import PlainTextResponse, Response
from starlette.routing import Route

from starlette_app.clients import Database, UserService


async def greet_user(request: Request) -> Response:
    user_id: int = request.path_params["user_id"]
    users: UserService = request.app.state.users
    greeting = await users.greet(user_id)
    if greeting is None:
        return PlainTextResponse(f"user {user_id} not found", status_code=status.HTTP_404_NOT_FOUND)
    return PlainTextResponse(greeting)


async def me(request: Request) -> Response:
    user_id = int(request.headers.get("X-User-Id", "0"))
    db: Database = request.app.state.db
    name = await db.fetch_user(user_id)
    if name is None:
        return PlainTextResponse("unknown X-User-Id", status_code=status.HTTP_401_UNAUTHORIZED)
    return PlainTextResponse(f"You are {name}")


@asynccontextmanager
async def _lifespan(deps: Dependencies, starlette_app: Starlette) -> AsyncIterator[None]:
    users = deps.resolve(UserService)
    db = deps.resolve(Database)
    async with deps:
        starlette_app.state.users = users
        starlette_app.state.db = db
        try:
            yield
        finally:
            delattr(starlette_app.state, "users")
            delattr(starlette_app.state, "db")


def create_app(deps: Dependencies = DI) -> Starlette:
    return Starlette(
        routes=[
            Route("/users/{user_id:int}", greet_user),
            Route("/me", me),
        ],
        lifespan=partial(_lifespan, deps),
    )


app = create_app()
