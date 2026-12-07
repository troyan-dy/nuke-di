import asyncio
from collections.abc import Callable, Iterator
from functools import partial
from typing import Any, Final

from nuke_di import Client, Dependencies
from suite.measure import Measurement, measured
from suite.shapes import mixed

_CALLS: Final = 100_000


class Database(Client): ...


class Cache(Client): ...


def handler(db: Database, cache: Cache) -> tuple[Database, Cache]:
    return db, cache


def inject_scenario(sizes: list[int], repeat: int) -> Iterator[Measurement]:
    deps = Dependencies()
    injected = deps.inject(handler)
    db = deps.resolve(Database)
    cache = deps.resolve(Cache)

    figure = partial(Measurement, shape="2 clients", size=None)
    yield figure("inject(), clients resolved", samples=measured(repeat, deps.inject, 1000, handler))
    yield figure("call of the injected function", samples=asyncio.run(_measure_injected(deps, injected, repeat)))
    yield figure("call of the plain function", samples=measured(repeat, handler, _CALLS, db, cache))


async def _measure_injected(deps: Dependencies, injected: Callable[..., Any], repeat: int) -> list[float]:
    async with deps:
        return measured(repeat, injected, _CALLS)


def mock_cycle(deps: Dependencies, leaf: type[Client], root: type[Client]) -> None:
    deps.flush()
    deps.mock(leaf)
    deps.resolve(root)


def overrides_scenario(sizes: list[int], repeat: int) -> Iterator[Measurement]:
    for size in sizes:
        tree = mixed(size)
        leaf = tree.clients[0]
        shape = "mixed, a leaf replaced"

        samples = measured(repeat, mock_cycle, 1, Dependencies(), leaf, tree.root)
        yield Measurement("flush() + mock() + resolve()", shape, size, samples, per_client=False)
