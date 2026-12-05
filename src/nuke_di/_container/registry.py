"""Resolved clients and their declared dependencies."""

from typing import NamedTuple, TypeAlias

from nuke_di.types import Client

ClientClass: TypeAlias = type[Client]


class Registration(NamedTuple):
    """A resolved client and its declared dependencies (`()` for none, `None` for a Replacement)."""

    client: Client
    dependencies: tuple[ClientClass, ...] | None


class BindingLifetime:
    """Invalidated when the container forgets the registrations a function captured."""

    def __init__(self) -> None:
        self.valid = True
