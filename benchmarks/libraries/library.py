"""
What benchmarks/compare.py knows of a library: how it registers and resolves a tree, and starts and stops it.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import TypeAlias

from suite.trees import Tree

from nuke_di import Client

Stop: TypeAlias = Callable[[], Awaitable[None]]
Start: TypeAlias = Callable[[type[Client]], Awaitable[Stop]]


@dataclass(frozen=True)
class Library:
    """
    Registering and resolving: `cold(tree)` builds a container and gets the root; `warm(tree)` builds one, gets
    the root and returns a function that gets it again.
    """

    name: str
    package: str
    cold: Callable[[Tree], object]
    warm: Callable[[Tree], Callable[[], object]]
    prepare: Callable[[Tree], None] = lambda tree: None
    start: Start | None = None
    start_gathered: Start | None = None
