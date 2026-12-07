from typing import NamedTuple, TypeAlias

from nuke_di.types import Client

ClientClass: TypeAlias = type[Client]


class Registration(NamedTuple):
    client: Client
    dependencies: tuple[ClientClass, ...] | None


class BindingLifetime:
    def __init__(self) -> None:
        self.valid = True
        self.ready = False
