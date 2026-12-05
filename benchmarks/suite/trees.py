import itertools
import sys
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, make_dataclass
from types import ModuleType
from typing import cast

from nuke_di import Client


@dataclass
class Tree:
    root: type[Client]
    clients: list[type[Client]]
    module: ModuleType | None = None

    def discard(self) -> None:
        if self.module is not None:
            sys.modules.pop(self.module.__name__)


def client(
    name: str,
    deps: Sequence[type[Client]] = (),
    base: type = Client,
    module: ModuleType | None = None,
) -> type[Client]:
    if module is None:
        fields = [(f"dep{number}", dependency) for number, dependency in enumerate(deps)]
        made = make_dataclass(name, fields, bases=(base,), eq=False, repr=False)
    else:
        made = _in_module(name, deps, base, module)
    return cast(type[Client], made)


def _in_module(
    name: str,
    deps: Sequence[type[Client]],
    base: type,
    module: ModuleType,
) -> type:
    strings = [(f"dep{number}", dependency.__name__) for number, dependency in enumerate(deps)]
    if sys.version_info >= (3, 12):
        made = make_dataclass(
            name,
            strings,
            bases=(base,),
            eq=False,
            repr=False,
            module=module.__name__,
        )
    else:
        made = make_dataclass(
            name,
            strings,
            bases=(base,),
            eq=False,
            repr=False,
            namespace={"__module__": module.__name__},
        )
    setattr(module, name, made)
    return made


_modules = itertools.count()


def new_module(strings: bool) -> ModuleType | None:
    if not strings:
        return None
    module = ModuleType(f"benchmarks.strings{next(_modules)}")
    sys.modules[module.__name__] = module
    return module


@contextmanager
def built(build: Callable[[], Tree]) -> Iterator[Tree]:
    tree = build()
    try:
        yield tree
    finally:
        tree.discard()


def shape_label(shape: str, strings: bool) -> str:
    return f"{shape}, strings" if strings else shape
