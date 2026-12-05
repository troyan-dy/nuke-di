import inspect
from collections.abc import Callable
from typing import Any, TypeVar

from nuke_di.naming import sname


class Client:
    @classmethod
    def __get_pydantic_core_schema__(cls, source: Any, handler: Callable[[Any], Any]) -> Any:
        try:
            return handler(source)
        except Exception as exc:
            raise TypeError(_not_a_pydantic_type(cls)) from exc

    @classmethod
    def __get_pydantic_json_schema__(cls, schema: Any, handler: Callable[[Any], Any]) -> Any:
        try:
            return handler(schema)
        except Exception as exc:
            raise TypeError(_not_a_pydantic_type(cls)) from exc

    async def connect(self) -> None: ...

    async def disconnect(self) -> None: ...


def isclient(candidate: Any) -> bool:
    return inspect.isclass(candidate) and issubclass(candidate, Client)


ClientT = TypeVar("ClientT", bound=Client)


def _not_a_pydantic_type(client_class: type) -> str:
    return (
        f"{sname(client_class)} is a nuke-di client, not a pydantic type. A pydantic model takes it only with "
        f"arbitrary_types_allowed, and has no JSON schema for it. A framework fills it only as a plain type hint, "
        f"not as an optional, through its nuke-di integration: e.g. in a FastAPI route declared through "
        f"nuke_di.fastapi, or in an MCP tool added after setup() of nuke_di.mcp or nuke_di.fastmcp. See "
        f"https://github.com/troyan-dy/nuke-di#documentation"
    )
