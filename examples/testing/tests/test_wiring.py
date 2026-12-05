from collections.abc import Callable

import pytest
from nuke_di import Client, Dependencies, InvalidSignatureError

from testing.clients import Database
from testing.jobs.reminders import reminders
from testing.main import register
from testing.workers.signups import signups


@pytest.mark.parametrize("entrypoint", [register, reminders, signups])
def test_entrypoint_resolves(entrypoint: Callable[..., object]) -> None:
    Dependencies().inject(entrypoint)


class Audit(Client):
    def __init__(self, db: Database, table: str) -> None:
        self.db = db
        self.table = table


async def audited(audit: Audit) -> None: ...


def test_wiring_catches_a_broken_init() -> None:
    broken: Callable[..., object] = audited
    with pytest.raises(InvalidSignatureError, match=r'Argument "table" of "Audit.__init__" is str'):
        Dependencies().inject(broken)
