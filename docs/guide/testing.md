# Testing

← [Documentation](../../README.md#documentation)

**A fresh container per test.** Create `Dependencies()` (or request the `di` fixture below),
register Replacements with `mock()`, then resolve or inject:

```python
from unittest.mock import call

from nuke_di import Dependencies


async def test_greet() -> None:
    deps = Dependencies()
    db = deps.mock(Database)
    db.fetch_user.return_value = "alice"

    users = deps.resolve(UserService)
    async with deps:
        assert await users.greet(1) == "Hello, alice!"

    assert db.fetch_user.await_args_list == [call(1)]
```

**Replacing a client across tests (`mock()`).** `mock(client_class, new=None)` registers a
Replacement that lasts until the container is flushed (which happens automatically at the end
of `disconnect()`). When testing code that uses the global `DI`, pair it with the `global_di`
fixture or flush in teardown:

```python
# test_greet.py, with Database, UserService and handler from the Quick start
from nuke_di import Dependencies


class FakeDatabase(Database):
    async def fetch_user(self, user_id: int) -> str:
        return "alice"


async def test_greet_with_fake() -> None:
    deps = Dependencies()
    deps.mock(Database, FakeDatabase())
    injected = deps.inject(handler)
    async with deps:
        print(await injected(1))

    print("after disconnect:", dict(deps.clients))


async def test_greet_with_autospec() -> None:
    deps = Dependencies()
    db = deps.mock(Database)  # an autospec mock by default
    db.fetch_user.return_value = "bob"
    injected = deps.inject(handler)
    async with deps:
        print(await injected(2))

    db.fetch_user.assert_awaited_once_with(2)
```

The async tests in this section use [pytest-asyncio](https://pypi.org/project/pytest-asyncio/) with
`asyncio_mode = auto` in `pytest.ini`; without it pytest does not run `async def` tests.

```console
$ pytest -q -s test_greet.py
Hello, alice!
after disconnect: {}
.Hello, bob!
.
2 passed in 0.01s
```

`database: connected` is never printed: a Replacement is not connected.

The rules:

- **Replace before you resolve.** A Replacement registered after `client_class` was resolved would
  reach only the consumers resolved later, while the earlier ones keep the real client, so `mock()`
  raises instead:

  ```python
  DI.inject(handler)  # resolves UserService -> Database
  DI.mock(Database)  # RuntimeError: Database is already resolved, call mock() before resolve() or inject()
  ```

- **One Replacement per class.** `mock(client_class)` called again returns the Replacement
  already registered; `mock(client_class, other)` raises
  `RuntimeError: Database already has a replacement`.
- **Replacements are not connected.** Their `connect()` / `disconnect()` are never called, and they
  do not take part in the [connect order](clients.md#connect-order).
- **How long a Replacement lasts.** One from `mock()` lasts until the next flush, including the
  one at the end of `disconnect()`. For multiple startups, create a fresh container for each
  startup and pass the fake again, and call `inject()` again before each start to refresh
  callable bindings.

**pytest fixtures.** Installing `nuke-di` registers a pytest plugin with two fixtures. Neither is
autouse, so existing tests run exactly as before:

| Fixture     | Gives                                                  |
|-------------|--------------------------------------------------------|
| `di`        | A fresh `Dependencies` for one test                    |
| `global_di` | The global `DI`, flushed before and after the test     |

A test that leaves the container connected gets an error at teardown, and the container is still
flushed, so the next test starts clean:

```python
# test_users.py, with Database, UserService and handler from the Quick start
from nuke_di import Dependencies


async def test_greet(di: Dependencies) -> None:
    di.mock(Database).fetch_user.return_value = "alice"
    users = di.resolve(UserService)
    async with di:
        assert await users.greet(1) == "Hello, alice!"


async def test_handler(global_di: Dependencies) -> None:  # e.g. code that calls DI.inject()
    global_di.mock(Database).fetch_user.return_value = "bob"
    injected = global_di.inject(handler)
    async with global_di:
        assert await injected(2) == "Hello, bob!"


async def test_forgets_to_disconnect(di: Dependencies) -> None:
    di.resolve(UserService)
    await di.connect()
```

```console
$ pytest -q test_users.py
...E                                                                     [100%]
==================================== ERRORS ====================================
_______________ ERROR at teardown of test_forgets_to_disconnect ________________
the test left the container of the "di" fixture connected; its clients were not disconnected, use `async with` or call disconnect()
----------------------------- Captured stdout call -----------------------------
database: connected
=========================== short test summary info ============================
ERROR test_users.py::test_forgets_to_disconnect - Failed: the test left the c...
3 passed, 1 error in 0.01s
```

The fixtures cannot disconnect a forgotten container themselves: by teardown the event loop of the
test may be closed. `global_di` only protects the tests that request it: a test that uses the global
`DI` without it can still leave clients behind for the next one. A project that defines its own
`di` fixture keeps it, since a `conftest.py` fixture wins over a plugin one;
`pytest -p no:nuke_di` turns the plugin off.

**Through a container or directly.** Call a handler directly with `AsyncMock()` arguments in a
unit test, or use a fresh container to exercise the full wiring:

```python
from nuke_di import Dependencies

from quick_start import UserService, handler


async def test_greet_with_container() -> None:
    deps = Dependencies()
    users = deps.mock(UserService)
    users.greet.return_value = "Hello, alice!"
    run_greet = deps.inject(handler)

    async with deps:
        assert await run_greet(1) == "Hello, alice!"

    users.greet.assert_awaited_once_with(1)
```

**A wiring test.** `inject()` builds the dependency tree and runs every `__init__` without
connecting anything. Check all entrypoints in CI without starting a database:

```python
# test_wiring.py
from inspect import signature

from nuke_di import Dependencies

from quick_start import handler


def test_handler_wiring() -> None:
    bound = Dependencies().inject(handler)
    signature(bound).bind(1)
```
