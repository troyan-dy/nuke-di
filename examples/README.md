# Examples

Runnable scenarios for `nuke-di`, from a one-file script to a service with an API, a worker,
and a job. Every example is a small package with its own README: what the scenario is, how to run
it, the real output, and tests.

## How to run

From a clone of the repository, install the dependencies once and run everything from this directory:

```console
$ make install
$ cd examples
$ uv run python -m hello.main
database: connected
Hello, user-42!
database: disconnected
```

The tests of every example run with `uv run pytest` from here, or `uv run pytest <example>` for
one of them.

## Scenarios

### Basics

| Example                                 | Scenario                                                                    |
|-----------------------------------------|-----------------------------------------------------------------------------|
| [hello](hello/)                         | The smallest program: two clients, `inject()` and `async with DI`           |
| [settings](settings/)                   | Configuration from environment variables as a client, replaced in tests     |
| [dataclass_clients](dataclass_clients/) | `@dataclass` on a `Client` subclass                                         |
| [startup_failures](startup_failures/)   | A dependency that is down or hangs, and a tree that cannot be built         |

### Scripts

| Example                                 | Scenario                                                                    |
|-----------------------------------------|-----------------------------------------------------------------------------|
| [plain_script](plain_script/)           | A one-off script with its own container and an explicit `main()`            |

### Web frameworks

| Example                                 | Scenario                                                                    |
|-----------------------------------------|-----------------------------------------------------------------------------|
| [fastapi_app](fastapi_app/)             | FastAPI: routes, a router, a dependency, a websocket, and a lifespan        |
| [starlette_app](starlette_app/)         | Starlette with a native lifespan and `app.state`                            |

### Putting it together

| Example                                 | Scenario                                                                    |
|-----------------------------------------|-----------------------------------------------------------------------------|
| [testing](testing/)                     | A cookbook of tests: `mock()`, fresh containers, fixtures, and wiring       |
| [service_layout](service_layout/)       | One service, three processes: an API, an outbox worker, and a cleanup job   |
