from collections.abc import Mapping
from types import MappingProxyType, ModuleType
from typing import Final, Protocol

from nuke_di import Client
from suite.trees import Tree, client, new_module


class Shape(Protocol):
    def __call__(self, size: int, strings: bool = False) -> Tree: ...


def wide(size: int, strings: bool = False) -> Tree:
    module = new_module(strings)
    numbers = range(size - 1)
    leaves = [client(f"Wide{number}", module=module) for number in numbers]
    root = client("WideRoot", leaves, module=module)
    return Tree(root, [*leaves, root], module)


def deep(size: int, strings: bool = False) -> Tree:
    module = new_module(strings)
    clients: list[type[Client]] = []
    for number in range(size):
        below = clients[-1:]
        clients.append(client(f"Deep{number}", below, module=module))
    return Tree(clients[-1], clients, module)


def mixed(size: int, strings: bool = False) -> Tree:
    module = new_module(strings)
    clients: list[type[Client]] = []
    below: list[type[Client]] = []
    for level, width in reversed(list(enumerate(_widths(size)))):
        below = _row(level, width, below, module)
        clients.extend(below)
    return Tree(below[0], clients, module)


def _widths(size: int) -> list[int]:
    widths = []
    total = 0
    width = 1
    while total + width <= size:
        widths.append(width)
        total += width
        width *= 2
    if total < size:
        widths.append(size - total)
    return widths


def _row(
    level: int,
    width: int,
    below: list[type[Client]],
    module: ModuleType | None,
) -> list[type[Client]]:
    row = []
    for number in range(width):
        dependencies = list(dict.fromkeys(_picked(below, 2 * number)))
        row.append(client(f"Mixed{level}_{number}", dependencies, module=module))
    return row


def _picked(below: list[type[Client]], first: int) -> list[type[Client]]:
    if not below:
        return []
    width = len(below)
    return [below[(first + offset) % width] for offset in range(3)]


SHAPES: Final[Mapping[str, Shape]] = MappingProxyType({"wide": wide, "deep": deep, "mixed": mixed})
