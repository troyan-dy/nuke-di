from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import TypeAlias

from suite.trees import Tree

from nuke_di import Client

Stop: TypeAlias = Callable[[], Awaitable[None]]
Start: TypeAlias = Callable[[type[Client]], Awaitable[Stop]]


@dataclass(frozen=True)
class Library:
    name: str
    package: str
    cold: Callable[[Tree], object]
    warm: Callable[[Tree], Callable[[], object]]
    prepare: Callable[[Tree], None] = lambda tree: None
    start: Start | None = None
    start_gathered: Start | None = None
