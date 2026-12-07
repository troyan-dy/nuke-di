from collections.abc import Callable

import pytest

INI = """
[pytest]
asyncio_mode = auto
asyncio_default_fixture_loop_scope = function
"""

CLIENTS = """
from nuke_di import DI, Client, Dependencies


class Database(Client):
    pass


class Users(Client):
    def __init__(self, db: Database) -> None:
        self.db = db
"""


Run = Callable[[str], pytest.RunResult]


@pytest.fixture
def run(pytester: pytest.Pytester) -> Run:
    pytester.makeini(INI)

    def run(tests: str) -> pytest.RunResult:
        pytester.makepyfile(test_inner=CLIENTS + tests)
        return pytester.runpytest("-p", "no:cacheprovider")

    return run


def test_di_is_a_fresh_container_per_test(run: Run) -> None:
    session = run(
        """
seen = []


def test_first(di: Dependencies) -> None:
    assert di is not DI
    assert di.clients == {}
    seen.append(di.resolve(Users))


def test_second(di: Dependencies) -> None:
    assert di.clients == {}
    assert di.resolve(Users) is not seen[0]
"""
    )

    session.assert_outcomes(passed=2)


def test_di_left_connected_errors(run: Run) -> None:
    session = run(
        """
async def test_forgets_to_disconnect(di: Dependencies) -> None:
    di.resolve(Users)
    await di.connect()
"""
    )

    session.assert_outcomes(passed=1, errors=1)
    session.stdout.fnmatch_lines(['*the test left the container of the "di" fixture connected*'])


def test_global_di_is_flushed_before_and_after_test(run: Run) -> None:
    session = run(
        """
def test_leaks_into_global_di() -> None:
    DI.resolve(Users)


def test_starts_clean(global_di: Dependencies) -> None:
    assert global_di is DI
    assert DI.clients == {}
    DI.mock(Database)
    DI.resolve(Users)


def test_after_global_di() -> None:
    assert DI.clients == {}
"""
    )

    session.assert_outcomes(passed=3)


def test_global_di_left_connected_errors(run: Run) -> None:
    session = run(
        """
async def test_forgets_to_disconnect(global_di: Dependencies) -> None:
    DI.resolve(Users)
    await DI.connect()


def test_next_test_starts_clean(global_di: Dependencies) -> None:
    assert not DI.connected
    assert DI.clients == {}
"""
    )

    session.assert_outcomes(passed=2, errors=1)
    session.stdout.fnmatch_lines(["*the test left the global DI connected*"])


def test_global_di_left_connected_by_previous_test_errors(run: Run) -> None:
    session = run(
        """
async def test_connects_global_di_without_fixture() -> None:
    DI.resolve(Users)
    await DI.connect()


def test_with_fixture(global_di: Dependencies) -> None:
    pass


def test_next_test_starts_clean(global_di: Dependencies) -> None:
    assert not DI.connected
    assert DI.clients == {}
"""
    )

    session.assert_outcomes(passed=2, errors=1)
    session.stdout.fnmatch_lines(["*a previous test left the global DI connected*"])


def test_fixtures_show_descriptions_in_pytest_help(pytester: pytest.Pytester) -> None:
    pytester.makeini(INI)
    session = pytester.runpytest("--fixtures", "-p", "no:cacheprovider")
    output = session.stdout.str()

    assert session.ret == 0
    assert "A fresh container for one test." in output
    assert "The global `DI`, flushed before and after the test." in output


def test_global_di_in_connecting_state_fails_without_resetting_lifetime(run: Run) -> None:
    session = run(
        """
import pytest

from nuke_di import pytest_plugin


def test_connecting_state_is_not_reset() -> None:
    DI._state = "connecting"
    before = DI._binding_lifetime
    try:
        with pytest.raises(pytest.fail.Exception, match="global DI"):
            pytest_plugin._release(DI, "the test left the global DI connected")
        assert DI._binding_lifetime is before
    finally:
        DI._state = None
        DI.flush()
"""
    )

    session.assert_outcomes(passed=1)
