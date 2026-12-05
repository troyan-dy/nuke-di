from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, WebSocket, status
from nuke_di.fastapi import ClientRouter, setup

from fastapi_app.clients import UserCache


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    print("app: started")
    try:
        yield
    finally:
        print("app: stopping")


app = FastAPI(lifespan=lifespan)
setup(app)


@app.get("/users/{user_id}")
async def get_user(user_id: int, cache: UserCache) -> str:
    name = cache.get(user_id)
    if name is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"user {user_id} not found")
    return name


async def current_user(x_user_id: Annotated[int, Header()], cache: UserCache) -> str:
    name = cache.get(x_user_id)
    if name is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="unknown X-User-Id")
    return name


account = ClientRouter(prefix="/me")


@account.get("")
async def me(user: Annotated[str, Depends(current_user)]) -> str:
    return f"Hello, {user}!"


@app.websocket("/ws/users")
async def lookup(websocket: WebSocket, cache: UserCache) -> None:
    await websocket.accept()
    async for user_id in websocket.iter_text():
        await websocket.send_text(cache.get(int(user_id)) or "not found")


app.include_router(account)
