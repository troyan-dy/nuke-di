from collections import Counter
from collections.abc import Iterable
from typing import Any


def sname(target: Any) -> str:
    try:
        return target.__name__  # type: ignore[no-any-return]
    except AttributeError:
        return sname(target.__class__)


def qualname(target: type) -> str:
    return target.__qualname__.rsplit("<locals>.", 1)[-1]


def display_names(classes: Iterable[type]) -> dict[type, str]:
    names = {client_class: qualname(client_class) for client_class in classes}
    shared = _shared(names.values())
    return {
        client_class: f"{client_class.__module__}.{client_class.__qualname__}" if name in shared else name
        for client_class, name in names.items()
    }


def _shared(names: Iterable[str]) -> set[str]:
    occurrences = Counter(names)
    return {name for name, seen in occurrences.items() if seen > 1}


def count(number: int, noun: str) -> str:
    return f"{number} {noun}" if number == 1 else f"{number} {noun}s"
