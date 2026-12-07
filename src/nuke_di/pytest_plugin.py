from collections.abc import Iterator

import pytest

from nuke_di.core import DI, Dependencies


def _di() -> Iterator[Dependencies]:
    deps = Dependencies()
    yield deps
    _release(deps, 'the test left the container of the "di" fixture connected')


def _global_di() -> Iterator[Dependencies]:
    _release(DI, "a previous test left the global DI connected")
    yield DI
    _release(DI, "the test left the global DI connected")


def _release(deps: Dependencies, reason: str) -> None:
    with deps._lock:
        state = deps._state
        if state is None:
            deps.flush()
            return
        if state == "connected":
            deps._reset()
    pytest.fail(f"{reason}; its clients were not disconnected, use `async with` or call disconnect()", pytrace=False)


_di.__doc__ = "A fresh container for one test."
_global_di.__doc__ = "The global `DI`, flushed before and after the test."

di = pytest.fixture(name="di")(_di)
global_di = pytest.fixture(name="global_di")(_global_di)
