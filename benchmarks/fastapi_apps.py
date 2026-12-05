from typing import Annotated, Final

from fastapi import Depends, FastAPI

from nuke_di import Client
from nuke_di.fastapi import setup


class Database(Client): ...


class PlainDatabase: ...


async def get_db() -> PlainDatabase:
    return PlainDatabase()


nuke_app = FastAPI()
setup(nuke_app)
plain_app = FastAPI()


@nuke_app.get("/nuke")
async def with_client(db: Database) -> dict[str, bool]:
    return {"ok": True}


@plain_app.get("/depends")
async def with_depends(db: Annotated[PlainDatabase, Depends(get_db)]) -> dict[str, bool]:
    return {"ok": True}


@plain_app.get("/plain")
async def without_dependencies() -> dict[str, bool]:
    return {"ok": True}


ROWS: Final = (
    ("a client through nuke-di", nuke_app, "/nuke"),
    ("a plain FastAPI Depends()", plain_app, "/depends"),
    ("no dependencies", plain_app, "/plain"),
)
