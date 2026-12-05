import asyncio
import sys
from collections.abc import AsyncIterator, Awaitable, Callable, Coroutine, Iterator
from contextlib import asynccontextmanager
from http import HTTPStatus
from importlib.util import find_spec
from typing import Any, TypeAlias

from suite.measure import Measurement

_Samples: TypeAlias = Coroutine[Any, Any, list[float]]
RequestSamples: TypeAlias = Callable[[Any, str, int], _Samples]
Get: TypeAlias = Callable[[str], Awaitable[object]]


def fastapi_scenario(sizes: list[int], repeat: int, request_samples: RequestSamples) -> Iterator[Measurement]:
    try:
        from fastapi_apps import ROWS
    except ImportError as exc:
        sys.stderr.write(f"fastapi: skipped, {exc.name} is not installed\n")
        return
    if find_spec("httpx") is None:
        sys.stderr.write("fastapi: skipped, httpx is not installed\n")
        return
    for shape, app, path in ROWS:
        samples = asyncio.run(request_samples(app, path, repeat))
        yield Measurement("one request", shape, None, samples)


@asynccontextmanager
async def serving(app: Any, path: str) -> AsyncIterator[Get]:
    import httpx

    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://benchmark") as http:
            response = await http.get(path)
            assert response.status_code == HTTPStatus.OK, response.text
            yield http.get
