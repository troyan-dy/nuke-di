from collections.abc import Iterable, Sequence
from typing import TypeVar

ElementT = TypeVar("ElementT")


def single(candidates: Iterable[ElementT]) -> ElementT:
    found = list(candidates)
    assert len(found) == 1, found
    return found[0]


def repeated(elements: Sequence[ElementT], times: int) -> list[ElementT]:
    return [element for _ in range(times) for element in elements]
