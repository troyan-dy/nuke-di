# Starlette

Starlette has no dependency injection, so a native lifespan connects a `Dependencies` container,
stores resolved clients on `app.state`, and clears them on shutdown. See
[Recipes](../../docs/guide/recipes.md#starlette-and-asgi-appstate).

| File          | What it holds                                                                        |
|---------------|--------------------------------------------------------------------------------------|
| `clients.py`  | `Database` and `UserService` that depends on it                                      |
| `app.py`      | `create_app(deps)` with a Starlette lifespan storing `users` and `db` on `app.state` |
| `test_app.py` | Starlette's `TestClient` with a fresh container and `di.mock()`                      |

## Run

```console
$ cd examples
$ uv run --with uvicorn uvicorn starlette_app.app:app
INFO:     Started server process [45493]
INFO:     Waiting for application startup.
database: connected
INFO:     Application startup complete.
INFO:     Uvicorn running on http://127.0.0.1:8000 (Press CTRL+C to quit)
INFO:     127.0.0.1:49986 - "GET /users/1 HTTP/1.1" 200 OK
INFO:     127.0.0.1:49988 - "GET /users/42 HTTP/1.1" 404 Not Found
INFO:     127.0.0.1:49990 - "GET /me HTTP/1.1" 200 OK
^C
INFO:     Shutting down
INFO:     Waiting for application shutdown.
database: disconnected
INFO:     Application shutdown complete.
INFO:     Finished server process [45493]
```

In another terminal:

```console
$ curl localhost:8000/users/1
Hello, alice!
$ curl localhost:8000/users/42
user 42 not found
$ curl localhost:8000/me -H "X-User-Id: 2"
You are bob
```

## Test

```console
$ uv run pytest -q starlette_app
....                                                                     [100%]
4 passed in 0.07s
```

## What to look at

- `create_app(deps)` resolves `UserService` and `Database` into `app.state` inside the lifespan
  and enters `async with deps:`.
- Importing `app.py` resolves nothing: the clients are resolved on **every startup**, so
  `di.mock(Database, FakeDatabase())` before `TestClient(create_app(di))` replaces `Database`, and
  a second start gets fresh, connected clients. `test_restarts_with_fresh_clients` checks the second.
- Without the lifespan, `TestClient(app).get(...)` outside `with`, `app.state.users` is missing and
  raises `AttributeError`; `test_without_the_lifespan` shows it.
