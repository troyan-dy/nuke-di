from collections.abc import Iterator

import pytest

from nuke_di.core import DI, Dependencies


@pytest.fixture
def di() -> Iterator[Dependencies]:
    deps = Dependencies()
    yield deps
    _release(deps, 'the test left the container of the "di" fixture connected')


@pytest.fixture
def global_di() -> Iterator[Dependencies]:
    _release(DI, "a previous test left the global DI connected")
    yield DI
    _release(DI, "the test left the global DI connected")


def _release(deps: Dependencies, reason: str) -> None:
    if not deps.connected:
        deps.flush()
        return

    deps._reset()
    pytest.fail(f"{reason}; its clients were not disconnected, use `async with` or call disconnect()", pytrace=False)
