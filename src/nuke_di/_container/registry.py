from typing import TYPE_CHECKING, NamedTuple, TypeAlias

from nuke_di.types import Client

if TYPE_CHECKING:
    from nuke_di.core import Dependencies

ClientClass: TypeAlias = type[Client]


class Registration(NamedTuple):
    client: Client
    dependencies: tuple[ClientClass, ...] | None


class BindingLifetime:
    def __init__(self, container: "Dependencies") -> None:
        self.container = container
        self.valid = True
