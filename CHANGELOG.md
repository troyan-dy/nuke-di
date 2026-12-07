# Changelog

All notable changes to this project are documented in this file.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and the project adheres to [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [4.0.0] - 2026-12-07

### Added

- Require a connected container when calling `inject()`-bound functions, coroutines, generators,
  and async generators so unconnected clients never reach application code silently.
- Report the deepest user await frame outside `nuke_di` and the Python standard library on
  `connect()` and `disconnect()` timeouts and deadline expirations (`CONNECT_TIMEOUT_SECONDS`,
  `DISCONNECT_TIMEOUT_SECONDS`, `DISCONNECT_DEADLINE_SECONDS`), while letting client/driver
  `TimeoutError` exceptions report as normal `ConnectError` / disconnect failures.
- Document and test supported vs rejected client annotation shapes (`Annotated`, concrete generic
  subclasses, `NewType`, parameterized generics, unions, and PEP 695 `type` aliases).
- Add `docs/guide/recipes.md` with native recipes for scripts, servers, Starlette, Litestar,
  FastStream, aiogram, MCP, and taskiq, and derive `context7.json`, `docs/guide/agents.md`,
  `llms.txt`, and `llms-full.txt` from `skills/nuke-di/SKILL.md` via `scripts/llms.py`.

### Changed

- Simplify `nuke_di.fastapi` by absorbing the minimal FastAPI helpers directly from `_integration/`,
  replacing `_AppBindings` / `_Getter` with app-and-route-validated bindings and single-owner
  lifespan reservation, and raising the minimum supported version to `fastapi>=0.137`.
- Center testing docs and examples on fresh `Dependencies()` containers with `mock()` and app
  factories (`create_app(container)`), and consolidate `README.md`, `docs/guide/`, and `examples/`.

### Removed

- Remove peripheral framework integration modules (`nuke_di.aiogram`, `nuke_di.litestar`,
  `nuke_di.fastmcp`, `nuke_di.mcp`, `nuke_di.faststream`, `nuke_di.taskiq`, `nuke_di.asgi`),
  `nuke_di._integration`, and their `*-min` CI jobs.
- Remove the `nuke_di.mypy` plugin in favor of wiring tests using `Dependencies().inject(...)`.
- Remove `@entrypoint` in favor of explicit `asyncio.run(main())`.
- Remove `Dependencies.override()` in favor of fresh containers and `mock()`.

## [3.0.5] - 2026-12-05

### Added

- Add the `NC001` flake8 local plugin (`scripts/no_comments.py`) to forbid all `#` comments, inline linter/type/coverage suppressions, and docstrings across Python files in `make lint` and CI, with `disable-noqa = true` in `setup.cfg` and `ruff check --ignore-noqa`.

### Changed

- Remove `WPS236` from `src/nuke_di/_container/tree.py` by deriving the resumed parent class from `_resolving[-1]` with a 4-tuple frame, and remove all inline `# noqa`, `# type: ignore`, `# pyright: ignore`, and `# pragma: no cover` directives across the repository.
- Remove all `#` comments and docstrings across `src/`, `tests/`, `examples/`, `benchmarks/`, and `scripts/` by encoding invariants in structure, naming, types, and tests.

## [3.0.4] - 2026-12-05

### Changed

- Enforce Ruff `S101` in `src/` and `scripts/` by narrowing the ignore to tests, examples, and benchmarks.
- Remove `# noqa: B004` in `nuke_di.mcp` and `nuke_di.fastmcp.signatures` using `type(call).__call__`.
- Remove `# noqa: WPS327` in `nuke_di._container.tree.resolve_tree` without changing cold-resolution performance.
- Remove `# noqa: RUF012`, `# noqa: B018`, and `# noqa: RUF001` ignores across tests, examples, and benchmarks.

## [3.0.3] - 2026-12-05

### Added

- Execute runnable README and guide code blocks in `tests/test_guide.py` and compare their printed output and lifecycle outcomes against the documentation.

## [3.0.2] - 2026-11-26

### Changed

- Run benchmark checks separately from the default tests and in parallel with the release build.
- Run the tests of the examples in one pytest process and keep the example programs in separate processes.
- Install comparison benchmark dependencies on demand.

## [3.0.1] - 2026-11-26

### Fixed

- Use UTF-8 for captured benchmark test output and generated product-page SVGs on Windows.

## [3.0.0] - 2026-11-26

### Changed

- Use `@entrypoint` for a module executable. It injects clients and runs one async function
  inside the container lifecycle. Modules that take launch arguments or need process supervision
  use an explicit `main()`. See [migration from 2.x](https://github.com/troyan-dy/nuke-di/blob/v3.0.0/docs/guide/workers-and-jobs.md#migrating-from-2x).
- Raise ordinary exceptions for dependency initialization and connection failures. Container
  state errors use `RuntimeError`. Framework lifespans report DI errors directly and wrap an
  explicit client `SystemExit` as a startup failure.
- Construct containers with `Dependencies(settings=None)`. Client instances are stored once per
  class, `clients` is a read-only snapshot, and containers compare by identity. `resolve()`
  returns already resolved clients and Replacements during startup and while connected.
- Reject optional and positional-only client arguments in both constructors and `inject()`.
  Call `inject()` again before reusing a callable that captured clients after a flush or disconnect.
- Read default container settings at the first `connect()`. Reject negative or NaN connect timeouts.

### Fixed

- Roll back startup if a client cancels its own `connect()` task. During shutdown, a
  self-cancelled client releases its dependencies so their cleanup can continue.

### Removed

- Remove `connect_clients` and constructor arguments for pre-populating client instances.
- Remove the `@job` and `@worker` runtime, including launch parameters, hooks, grace periods,
  exit-code policies, `Shutdown` and `BackgroundTasks`.
- Remove public graph and timing objects. Dependency paths and lifecycle logs remain available
  for diagnosis.
- Remove `client_dataclass` and `CONNECT_CONCURRENCY`. Use `dataclasses.dataclass` on a `Client`
  subclass. Clients start concurrently as their dependencies become ready.
- Make shared integration helpers private. Continue using the framework-specific adapters.
- Remove `NotSingletonClient`. A container shares one instance of each `Client` class across all consumers.
  Use a method on a client to create fresh state for an operation.

## [2.0.4] - 2026-11-25

The library is unchanged.

### Added

- `docs/research/2026-10-30-review.md`: the evidence and reasoning behind the 3.0 backlog (epic #89).

## [2.0.3] - 2026-11-25

### Fixed

- Roll back a failed `connect()` when a client raises a `BaseException`. The container disconnects clients that
  already connected and clears its state before reporting the failure.
- Keep startup cancellation from interrupting the rollback of a failed `connect()`. A new cancellation during
  rollback can still interrupt it.

## [2.0.2] - 2026-11-25

### Added

- Project-scoped Codex configuration for implementation, code exploration, and independent review.

## [2.0.1] - 2026-10-24

The library is unchanged; this release tests it on Python 3.15 and refreshes the development tooling.

### Added

- Python 3.15 in the classifiers and the CI matrix; the free-threaded job runs on 3.15t.

### Changed

- The development dependencies in `uv.lock` are upgraded (FastAPI 0.162, Litestar 2.25, FastMCP 4.1.3, mypy 2.4,
  pytest 9.1, ruff 0.17), with `multidict<7` as a lock constraint until Litestar accepts multidict 7.
- CI uses `actions/checkout@v7`, `astral-sh/setup-uv@v10.3.2`, `actions/upload-artifact@v7` and
  `actions/download-artifact@v8`.

## [2.0.0] - 2026-10-23

The whole repository follows [wemake-python-styleguide](https://github.com/wemake-services/wemake-python-styleguide)
now: `flake8` runs its rules next to ruff, in `make lint` and in CI. The container, the integrations, the CLI and
the mypy and pytest plugins behave as in 1.19.0; the names below changed to satisfy the style guide.

### Changed (breaking)

- `Dependencies.resolve()`, `mock()`, `override()` and `nuke_di.asgi` `Lifespan.get()` take `client_class`
  instead of `cls`: a call that passes it by keyword (`mock(cls=Db)`) passes `client_class=Db`.
- `Node.cls` is `Node.client_class`, both the field and the constructor keyword.
- `nuke_di.integration.Binding(cls, container, framework)` is `Binding(client_class, container, framework)`, and
  `Binding.cls` is `Binding.client_class`. `Binding.require()` returns the client without awaiting, `get()`
  delegates to it.
- `nuke_di.run.run_entrypoint(func, *, kind, name, hooks, container, settings, params, error)` is
  `run_entrypoint(request, *, parameter_values, error)`, where `request` is a new `nuke_di.run.RunRequest(func,
  kind, name, hooks, container, settings)`. `nuke_di.run.SIGNALS` is gone.
- `nuke_di.utils` is `nuke_di.naming`; `isa`, `isclient` and `isnotsingleton` live in `nuke_di.types`.
- A name a module imported for its own use, outside its `__all__`, is no longer importable from it: e.g.
  `nuke_di.core.Node`, `nuke_di.run.Shutdown`, `nuke_di.integration.Dependencies`, `nuke_di.fastapi.bind`. Import
  them from `nuke_di` or `nuke_di.integration`, which export them.
- The constants of the mypy plugin (`NUKE_DI`, `INDIRECT_DEPS_HOOK`, `CLIENT`, `CONTAINER`, `DATACLASS`,
  `DECORATOR`, `ENTRYPOINTS`, `METADATA`) live in `nuke_di.mypy.names`; `nuke_di.mypy` exports `NukeDIPlugin`,
  `plugin` and `__version__`, a digest of the plugin's modules, so mypy's cache is cleared when any of them changes.
- The TypeVars are named by role: `ReturnT` (was `R`), `ClientT` (was `CT`), `ClassT` (was `C`), `FuncT` (was `F`).
- The container's machinery moved from `nuke_di.core` into the private package `nuke_di._container`;
  `nuke_di.aiogram`, `fastapi`, `fastmcp`, `litestar`, `mypy`, `integration` and `integration.testing` are
  packages with the same import paths, so the `__module__` of their classes is a submodule now. The logger names
  are unchanged (`nuke_di.core`, `nuke_di.run`, ...); the `module` and `funcName` of the container's records,
  apart from the startup summary, name the `_container` module that logs them, and the records of a Run about
  signals and the shutdown grace come from `nuke_di._runner` (`module` `_runner`, the grace warning's `funcName`
  `wait_grace`). `plugins = nuke_di.mypy` keeps working.
- `Dependencies._abandon()` is gone: the pytest plugin marks the container disconnected and flushes it itself.

### Added

- `setup.cfg` configures flake8 with wemake-python-styleguide; every option and `per-file-ignores` entry carries
  its reason. `make lint` and the CI lint job run `flake8 .` after ruff, and ruff declares `WPS` as `external`,
  so `# noqa: WPS...` comments survive `ruff --fix`.

### Documentation

- [Development](docs/guide/development.md#style) describes the style guide and how to run it.

## [1.19.0] - 2026-10-18

### Added

- `DISCONNECT_DEADLINE_SECONDS` / `DependenciesSettings.disconnect_deadline` (#31): one budget for the whole
  `disconnect()` and for the rollback of a failed `connect()`, whatever the depth of the tree, so a process stops
  in `SHUTDOWN_GRACE_SECONDS + DISCONNECT_DEADLINE_SECONDS`. A client still disconnecting when it runs out is
  `"timed_out"`, logged with `did not disconnect before DISCONNECT_DEADLINE_SECONDS ran out`; the clients that have
  not started by then are skipped, keep `None` in their `ClientTiming` and are named in one ERROR record.
  `DISCONNECT_TIMEOUT_SECONDS` still bounds each client's `disconnect()`; `inf` disables the deadline.
  [ADR-0012](docs/adr/0012-disconnect-bounded-by-one-deadline.md).

### Changed

- The whole disconnect is bounded by 20 seconds by default: a tree whose chain of hung disconnects took longer,
  up to `DISCONNECT_TIMEOUT_SECONDS × the longest chain of dependencies`, is now cut off. Set
  `DISCONNECT_DEADLINE_SECONDS=inf` to keep the previous behaviour.
- `DISCONNECT_TIMEOUT_SECONDS=nan` is rejected with a `ValueError`, as a negative value is, instead of lifting the
  timeout without a word; so is `DISCONNECT_DEADLINE_SECONDS=nan`.

## [1.18.5] - 2026-10-18

### Changed

- The repository is set up for [ralphex](https://github.com/umputun/ralphex), which executes a plan from
  `docs/plans/` task by task in fresh Claude Code sessions: `.ralphex/` holds its project config (the external
  codex review is off) and the commented-out default prompts and review agents. Nothing changes in the package.

## [1.18.4] - 2026-10-11

### Documentation

- The documentation is in English only: the translations of the README and the guide into Russian, Simplified
  Chinese, Spanish, Brazilian Portuguese, Japanese and Polish (`docs/i18n/`) are removed, with the language
  switchers at the top of every page. The source package no longer ships them.
- `tests/test_readme_translations.py` becomes `tests/test_docs.py`: it keeps checking that every link of the
  README and the guide lands on a file and a heading that exist.

## [1.18.3] - 2026-10-10

### Documentation

- Recipes for the framework integrations in the guide, in every language, each with its code, the command and
  what it printed:
  - FastAPI, class-based views (#74): routes share a class whose `__init__` takes request data and clients,
    used as `Annotated[Account, Depends()]`; why not a `Client` there, and why fastapi-utils' `@cbv` is not
    needed.
  - FastAPI, an app per test container (#74): `make_app(container)` with its own `ClientRouter`, a test per
    container on the `di` fixture, `uvicorn --factory`, and `app.dependency_overrides` next to `override()`.
  - FastStream, publishing from a client (#76): a `Client` that takes the app's broker as a default argument and
    leaves its lifecycle to FastStream, tested through `TestNatsBroker` and with `override()`; and what one app
    at a time (`per_container=False`) means for tests on a module-level broker.
  - Litestar (#75): the differences from FastAPI in one table, and Litestar 3: not released, injection by type
    announced, the annotations nuke-di writes already the explicit form that 2.24 does not warn about. ADR-0004
    records the revisit.
  - Strawberry GraphQL (#105): resolvers read clients from `info.context`. On FastAPI the context is a class
    that takes the clients, given to `GraphQLRouter` with `route_class=ClientRoute`; on Litestar a context
    getter function, through `ClientPlugin`; queries and subscriptions.
- `skills/nuke-di/SKILL.md` names the three recipes; `llms-full.txt` grows to about 52k tokens.

## [1.18.2] - 2026-10-10

### Fixed

- FastAPI 0.137 and later: the routes of an included router serve the clients of their own app's container.
  FastAPI now builds those routes on the app's first request and reads the signatures then, while `bind()`
  rewrote a function again for every container it was declared with, so the routes read whatever the last
  container had written. An app built before another container's app failed on its included routes with
  "Database is not connected", and of two apps on two containers running at once, the older app's included
  routes served the newer app's clients. A function is now rewritten once, whatever the container; its
  `Depends` calls a getter that takes the request and returns the client of the app the request came to,
  resolved in that app's container on startup. Two apps on two containers still serve the same function at
  once, included and nested routers and websockets too, and one request with one client costs what it did.
  An app that serves the routes of a set-up app, e.g. through `include_router(api.router)`, a mounted app and
  an app without `setup()` get the clients of the one running app that started them.
- FastAPI, on every version: `app.dependency_overrides` on one app while an app on another container ran at
  the same time gave the override the other container's clients, since FastAPI reads the signature of an
  override on every request. It gets its own app's clients now.
- `bind()` evaluates the type hints of a function each on its own, for every integration built on
  `nuke_di.integration` (FastAPI, FastStream, taskiq and third-party ones): a hint that cannot be evaluated,
  such as a name imported under `TYPE_CHECKING`, is left as written instead of making `bind()` skip the whole
  function, and on Python 3.14, which evaluates annotations when it reads a signature, such a name is read as
  a `ForwardRef`. The client arguments and `Depends(...)` of that function are found again, so Strawberry's
  `GraphQLRouter(schema, context_getter=Context, route_class=ClientRoute)` works with clients in `Context`
  without also listing `Depends(Context)` in its `dependencies=`: Strawberry wraps the getter in a dependency
  whose return type is imported only under `TYPE_CHECKING`.

### Documentation

- The 1.x integration guide says which frameworks `per_container=True`
  fits, now that no shipped integration uses it, and documents the `Binding(cls, container, framework)`
  constructor and its `cls` and `instance`; the [FastAPI](docs/guide/fastapi.md) rules say which container's
  clients an app gets, mounted apps included; in every language. ADR-0003 has a dated revisit with the
  designs considered and rejected.

## [1.18.1] - 2026-10-10

### Documentation

- Servers without dependency injection of their own run inside a `@worker` (#73), and a new guide page,
  `docs/guide/servers-in-workers.md`, in every language, shows each of them with its code, the command and the
  output of a run stopped by SIGTERM in the middle of a call. Each server stops within its own bound, kept below
  `SHUTDOWN_GRACE_SECONDS`, since a cancelled worker does not stop the handlers running in the server's tasks:
  grpc.aio (the servicer is a client, `server.stop(grace)`, and `server.stop(None)` in a `finally` aborts the
  calls when the grace period runs out), aiohttp (`AppRunner` instead of `web.run_app()`, `cleanup()` waits up to
  twice `shutdown_timeout`), websockets (`close_timeout` bounds only the closing handshake; a message in flight
  loses its reply), APScheduler 3 and the 4.0 alpha (a running coroutine job is cancelled on shutdown, so the
  worker waits for the run in flight and shuts the scheduler down in a `finally`), Textual (`App.run_async()`,
  Ctrl+C is a key, a test with `run_test()`) and Temporal (#105: the activities class is a client,
  `temporalio.client.Client` is wrapped in one, `graceful_shutdown_timeout`, workflows never take clients, a test
  on the time-skipping server). Linked from the README, `docs/guide/integrations.md`,
  `docs/guide/workers-and-jobs.md`, the Agent Skill, `context7.json` and `llms.txt`; `llms-full.txt` grows to about
  45k tokens. No code in the package.

## [1.18.0] - 2026-10-10

### Added

- `nuke_di.asgi.lifespan(container, *clients)` for an app whose framework has no dependency injection: Starlette,
  Quart, aiohttp, a plain ASGI app, or a FastAPI app that keeps its signatures (#72). `clients = lifespan(DI,
  UserService, Database)` is the app's lifespan, `Starlette(lifespan=clients)`: on startup it resolves the
  listed clients and connects them with their dependencies, on shutdown it sets `Shutdown`, stops the
  `BackgroundTasks` and disconnects, and a failed connect fails the startup with a `RuntimeError`, all through
  `nuke_di.integration.running()`. A handler takes a client with `clients.get(UserService)`, typed for mypy and
  pyright; a client the list lacks, or a handler run without the lifespan, raises a `RuntimeError` that says
  what to do. `clients(app)` is an async context manager, so the app's own lifespan runs inside it, a
  `Quart` subclass enters it around `startup()` and `shutdown()`, and aiohttp 3.14 takes it in `cleanup_ctx`
  as it is. No framework is
  imported and no extra is needed. `tests/test_asgi.py` runs `nuke_di.integration.testing.check()` on a
  Starlette app.

### Changed

- `examples/starlette_app` uses `lifespan()` instead of a hand-written `Wiring` class that bound every handler
  with `inject()`.

### Documentation

- A guide page, `docs/guide/asgi.md`, "Starlette, Quart and any ASGI app": Starlette, the app's own lifespan,
  testing, Quart, aiohttp and a plain ASGI app, each run with its real output, and the errors; in every
  language, linked from the README and from "Writing an integration". `docs/specs/asgi.md` records why
  handlers take clients from `get()` rather than from `request.state`, and why Quart connects around
  `startup()` / `shutdown()` rather than in serving hooks.
- The Agent Skill, the `AGENTS.md` block of `docs/guide/agents.md`, `context7.json`, the plugin manifests and
  `llms.txt` / `llms-full.txt` name the new module; `llms-full.txt` grows to about 38k tokens.

## [1.17.0] - 2026-10-10

### Added

- The taskiq integration (#69): `nuke_di.taskiq.setup(broker, container=DI)`, with the `taskiq` extra
  (`taskiq>=0.11`, `taskiq-dependencies>=1.5`). A task takes a client by type hint next to its arguments,
  `async def send_report(user_id: int, users: UserService)`, and so does every `TaskiqDepends(...)` function it
  uses, generator dependencies included. The signatures are rewritten as in FastAPI and FastStream, when a task is
  registered: `setup()` rewrites the tasks the broker has, shared ones included, and wraps `broker.task` (and
  with it `register_task()`) for the tasks declared later, since `taskiq worker` reads them before it starts.
- The container connects on `WORKER_STARTUP`, before the other startup handlers, and disconnects once
  `broker.shutdown()` has run the shutdown handlers, the middlewares and the result backend. A process that only
  kicks tasks connects nothing; an `InMemoryBroker`, which runs the tasks it is kicked, connects on its
  `startup()`. A task run without the worker's startup fails with "is not connected", and a failed `connect()`
  fails `broker.startup()` with a `RuntimeError`. `nuke_di.integration.testing.check()` passes on an
  `InMemoryBroker`; CI runs the tests on taskiq 0.11.0 with taskiq-dependencies 1.5.0 as well (`make
  test-taskiq-min`).
- A dependency class whose `__init__` takes clients, `Annotated[Auth, TaskiqDepends()]`, is refused with a
  `TypeError` when its task is registered, since taskiq builds it from that `__init__`; so is a function that
  takes clients in FastAPI handlers, before taskiq registers the task. On an `InMemoryBroker` the shared tasks
  declared before the broker get their clients too, and its shutdown waits for the tasks in flight before the
  clients disconnect.

### Documentation

- A guide page, `docs/guide/taskiq.md`, in every language: an `InMemoryBroker` run, a real `taskiq worker` on
  NATS, the rules, the default `= TaskiqDepends()` that lets type checkers accept `.kiq()` without the client, the
  worker flags `--max-fails 1` and `--shutdown-timeout`, and testing. ADR-0003 names taskiq among the integrations
  that share the rewrite. A spec, `docs/specs/taskiq.md`, and an example, `examples/taskiq_app`.
- taskiq is named with the other integrations in the README, the integrations page, the Agent Skill, `llms.txt`,
  `context7.json` and the plugin manifests; `llms-full.txt` grows to about 35k tokens.

## [1.16.0] - 2026-10-10

### Added

- The aiogram integration (#70): `nuke_di.aiogram.setup(dp)`, installed with the `aiogram` extra (`aiogram>=3.2`).
  A handler of the dispatcher or of any router included into it, before `setup()` or after, takes a client by
  type hint next to the message, `async def start(message: Message, users: UserService)`, and nothing marks it.
  One inner middleware per event type fills the client arguments of the handler that matched the update into
  a copy of aiogram's data, from a dictionary by the id of the handler's callback: under 1 µs per update. A
  handler is a function, a bound method, a `functools.partial` or a callable object; a type hint that does not
  evaluate is skipped alone. Startup and shutdown handlers take clients too.
- The dispatcher runs the container: the clients are resolved and connected before the startup handlers of the
  dispatcher and its routers, so `override()` before `start_polling()` or `dp.emit_startup()` applies, and
  disconnect after all their shutdown handlers, and after a startup handler that fails, which aiogram follows
  with no shutdown. A failed `connect()` fails `start_polling()` with a `RuntimeError` before its first request
  to Telegram.
- `TypeError` on startup for a filter with a client argument, of a handler or of an observer (aiogram runs
  filters before the middleware), for a scene whose handlers take clients, for a client argument under a name
  aiogram passes itself (`bot`, `state`, `scenes`, `event_from_user`, the workflow data, the keyword arguments
  of `start_polling()`), and for `setup()` on a `Router` or twice on one dispatcher. A key of an update's data
  under a client's name, from a filter, a middleware or `feed_update()`, raises `TypeError` on that update
  instead of being replaced, and so does an argument of `emit_shutdown()` under one.
- A shutdown after a failed startup, which aiogram's webhook app calls on cleanup, or a second shutdown runs
  the shutdown handlers with the caller's arguments.
- A guide page, `docs/guide/aiogram.md`, mirrored in the six translations: the bot, a `Bot` with a session that
  answers in the process to feed it updates with no token, the rules, testing and the errors, each with its real
  output. `docs/specs/aiogram.md` holds the decisions and the aiogram internals read.
- `examples/aiogram_bot`: a bot whose `start_polling()` runs against a fake Telegram, with its tests.
- `make test-aiogram-min` and the `aiogram-min` CI job run the aiogram tests on aiogram 3.2.0.

### Changed

- aiogram is named with the other integrations in the README, the integrations page, the Agent Skill, `llms.txt`,
  `context7.json` and the plugin manifests; `llms-full.txt` grows to about 32k tokens.

## [1.15.0] - 2026-10-10

### Added

- MCP servers: tools take clients by type hint ([#67](https://github.com/troyan-dy/nuke-di/issues/67), #105),
  the way they take `Context`, and the clients are left out of the input schema the LLM sees. The container
  connects when the server's lifespan starts and disconnects when it ends, and `override()` before the server
  starts replaces a client. Two modules, one per library:
  - `nuke_di.mcp.setup(server)` for the official SDK's `MCPServer` (`pip install "nuke-di[mcp]"`, `mcp` 2.0 or
    newer). The client arguments of a tool, and of the resolvers it uses, are handed to the SDK's own
    `Resolve(...)` marker while the SDK reads the tool; the function is left as written, with no wrapper.
    Functions, bound methods and callable objects take clients. The SDK has no resolvers for resources and
    prompts, so they take no clients. `mcp` 1.x is not supported.
  - `nuke_di.fastmcp.setup(mcp)` for FastMCP (`pip install "nuke-di[fastmcp]"`, FastMCP 4.0 or newer): tools,
    resources, prompts and the functions of their `Depends(...)` take clients, through a `Depends` default that
    the integration gives every client argument. A server mounted with `mount()` on one set up on the same
    container shares its clients, which connect once.

  A shape that takes no clients (a `functools.partial`, a FastMCP callable object or class in `Depends(...)`,
  an SDK tool that returns an `InputRequiredResult`) raises a `TypeError` that says so when it is added.

  Both run the contract of `nuke_di.integration.testing.check()`. ADR-0011 records why there is no wrapper and
  why there are two modules; `docs/specs/mcp.md` lists the internals read. CI runs the tests on `mcp` 2.0.0 and
  FastMCP 4.0.0 too (`make test-mcp-min`, `make test-fastmcp-min`).
- `examples/mcp_server`: the bookshop on the SDK and on FastMCP, asked over stdio by a host in a few lines.

### Changed

- The `TypeError` of a client where pydantic expects a type names the MCP integrations next to FastAPI and
  links to the documentation of every framework. A pydantic model that allows arbitrary types raises it too
  when pydantic fails to generate its JSON schema, which is what the SDK does with a tool declared before
  `setup()`; a JSON schema generator that tolerates such types keeps its own answer.

### Removed

- `nuke_di._integration`, deprecated in 1.14.0: import from `nuke_di.integration`.

### Documentation

- A guide page, `docs/guide/mcp.md`, in every language: the bookshop on the SDK and on FastMCP with the real
  output, the rules of each, testing with `override()` and the errors. The README, the integrations page, the
  Agent Skill, the `AGENTS.md` block, `context7.json` and `llms.txt` name the MCP integrations.

## [1.14.3] - 2026-10-10

### Changed

- The slow-connection comparison runs on the backend of a product page instead of 10 independent clients: an HTTP
  API, four features and four connections of 100–300 ms under each, 21 clients (`PRODUCT_PAGE_TREE` in
  `benchmarks/compare.py`). `nuke-di` starts it in 335 ms, its longest chain; dishka and wireup in 3.41 s, ten
  times as long, since they connect one client after another; wireup in 945 ms with the four features gathered by
  hand, and dishka in 943 ms with its lock off as well (`lock_factory=None`), which then builds a client that two
  features share twice; dependency-injector in 337 ms with a `Resource` per client, which stops in 657 ms against 365 ms, since
  its layers add up the 300 ms that `Checkout` and `EventsProducer` take to stop.
- The summary of `compare.py` marks in bold every figure within 1% of the best, a difference inside the noise.

### Documentation

- The README Performance section opens with the product page: a picture of the tree with the startup and the
  shutdown of every library, `docs/product-page.svg`, drawn by `benchmarks/product_page.py` from the JSON of the
  run, `docs/benchmarks/connect-py3.11.json`, in every language.

## [1.14.2] - 2026-10-10

### Added

- `benchmarks/compare.py --only connect`: the comparison with other DI libraries with slow connections. Clients
  whose `connect()` takes 1–60 ms are started and stopped through the async lifecycle of each library. For the 8
  clients of the application tree, `nuke-di` starts in 70.8 ms (68 ms along the longest chain), dishka and wireup
  in 156 ms, since they connect one client at a time within a `get()`, and dependency-injector in 71.1 ms with a
  `Resource` per client, which stops in layers: 26.0 ms against 18.7 ms. Ten independent clients of 50 ms start
  in 52 ms in `nuke-di` and dependency-injector and in 520–522 ms in dishka and wireup. wireup connects
  concurrently what the application gathers by hand (86.9 ms), dishka does not. None of the three connects
  anything when the container is created, so without a `get()` at startup the first request pays the
  connections; `tests/test_benchmarks.py` checks it.

### Documentation

- A section of `docs/benchmarks.md` on slow connections and a paragraph of the README Performance section, in
  every language.

## [1.14.1] - 2026-10-09

### Documentation

- Coding agents get the model of `nuke-di` instead of guessing it from other DI libraries (#106). A new guide
  page, `docs/guide/agents.md`, in every language:
  - An Agent Skill, `skills/nuke-di/SKILL.md`: the model, the recipes for the common tasks, a table of what not
    to write (provider functions, interface binding, per-request clients, retries in `connect()`) with the ADR of
    each, and how to check the result. The repository is a Claude Code plugin marketplace
    (`/plugin marketplace add troyan-dy/nuke-di`, then `/plugin install nuke-di@nuke-di`); Codex, Cursor,
    Copilot and Gemini CLI read the same file from `.agents/skills/`.
  - A block to paste into a project's `AGENTS.md` or `CLAUDE.md`, for agents without skills.
  - `llms.txt` and `llms-full.txt` at the root, generated from the English README and guide by
    `scripts/llms.py`; `tests/test_llms.py` fails when they drift from the pages.
  - `context7.json`, so the Context7 MCP server indexes the README, the guide and the examples.
  - The graph as JSON: a recipe over `Graph.nodes`, not a new export.
- `benchmarks/agents/`: coding tasks that an agent solves in a fresh project, with and without the skill, graded
  by pytest, hidden tests, mypy with the plugin and a search for the rejected designs. With Claude Sonnet, six tasks
  three times each: 12/18 without the skill, 18/18 with it and 18/18 with the `AGENTS.md` block; the skill also
  halves the cost and the turns of a run. Without either, the agent retried in `connect()`, created an
  `httpx.AsyncClient` in `__init__` and typed a client's argument with a `Protocol`.
## [1.14.0] - 2026-10-09

### Added

- The integration kit is public: `nuke_di.integration` (#66), with `Framework`, `DependsFramework`, `Binding`,
  `bind()`, `client_of()`, `running()`, `wrap_lifespan()` and `unique()`. The FastAPI, FastStream and Litestar
  integrations are built on it, so an integration with another framework can live in its own package.
- `nuke_di.integration.testing.check(framework, make_app, run)`: the contract every integration keeps, as one
  call for the integration's own tests. It brings its own clients and handlers and checks that a handler takes
  clients by type hint, and a dependency too with a `DependsFramework`, that `override()` before startup applies, that a handler called
  without the app's lifespan raises the framework's "not connected" error, and that a failed `connect()` fails
  the startup with a `RuntimeError` and leaves the container flushed. Failed cases come back as one
  `ExceptionGroup`, each with a note naming its case. The FastAPI, FastStream and Litestar integrations run it.
- A guide page, "Writing an integration" (`docs/guide/integrations.md`), mirrored in the six translations: the
  kit, the FastStream integration written on it as the worked example, what `per_container` means, frameworks
  without `Depends`, and `check()` with its real output. The README "Documentation" section links to it.

### Deprecated

- `nuke_di._integration` imports with a `DeprecationWarning` and is removed in 1.15.0; import from
  `nuke_di.integration`.

## [1.13.0] - 2026-10-09

### Changed

- Clients connect by their own dependencies instead of layer by layer
  ([#28](https://github.com/troyan-dy/nuke-di/issues/28), ADR-0007): a client starts as soon as the clients it
  declares in `__init__` have connected, concurrently with every other client that is ready, and disconnects as
  soon as the clients that depend on it have, whatever their `disconnect()` ended in. A slow client holds back
  only the clients that need it: the example in the Clients guide (Postgres 0.3 s; Consumer 0.3 s, which needs
  only the 0.05 s Kafka) starts in 0.35 s instead of 0.60 s, and one hung `disconnect()` no longer stalls the
  clients beside it. Only declared dependencies are ordered, as before: a client that relied on an unrelated
  client of the layer below being connected first has to declare it now.
- The first failure in `connect()` cancels every client still connecting, across the whole graph; the clients
  still waiting for their dependencies keep `None` in their `ClientTiming`, and the connected ones are rolled
  back as before.
- A client whose `connect()` ends in a `CancelledError` of its own, e.g. re-raised from a task it awaited, fails
  the connect with a `ConnectError` like an exception does; its consumers would otherwise wait for it forever. Up
  to 1.12 it was skipped as not connected and the layers above it connected anyway. Its `connect_outcome` is
  `"failed"`, which tells it apart from the clients cancelled because of it, and the message has no empty `: `
  after an exception without one. A `CancelledError` of its own in `disconnect()` is logged now, like a failure.
- `CONNECT_CONCURRENCY` counts only clients in `connect()` or `disconnect()`; a client waiting for its
  dependencies does not take a slot.
- The `DEBUG` records of a client connecting or disconnecting say how many have finished so far:
  `Connecting client Consumer (2/7 connected)`, `Disconnected client Http in 0.000s (4/7 disconnected)`.
  The startup summary drops the layers: `Connected 7 clients in 0.35s (slowest: ...)`.
- `deps.timings` and `Run.clients` list the clients in resolution order, a client after its dependencies, instead
  of layer by layer.
- The Clients guide section "Layers" is "Connect order" now, with an animated SVG of the example tree connected
  three ways: one after another as in 1.0 (0.90 s), by layer as up to 1.12 (0.60 s) and by own dependencies
  (0.35 s). The README shows how a startup goes now with a second animation, `docs/connect-now.svg`, in every
  language.
- The benchmark scenarios are renamed: `wide: N independent clients`, `deep: a chain of N`, and the application
  rows `ideal: the critical path` and `above the critical path`.

### Removed

- Layers: `ClientTiming.layer`, `Node.layer`, the `layer` field of log records, the `Connecting layer N` debug
  record and the layer subgraphs of `Graph.to_mermaid()`, which now draws the clients and the arrows alone. Removing
  public fields in a minor release departs from semantic versioning on purpose: the fields described a schedule
  that no longer exists (ADR-0007).
- `ClientTiming` takes everything after `name` by keyword only, so `ClientTiming("Orders", 1)`, which set the
  layer up to 1.12, raises a `TypeError` instead of setting `connect` silently.

## [1.12.1] - 2026-10-09

### Documentation

- ADRs for the designs rejected so far that had none: ADR-0008, a client depends on concrete clients, with no
  binding of a Protocol or an ABC to an implementation and no qualifiers or multibinding (#9); ADR-0009,
  `connect()` is fail-fast and restarting is the orchestrator's job (#11); ADR-0010, the library stays pure
  Python, a Rust or compiled core was measured and is not worth it (#89, #16). AGENTS.md points to them.

## [1.12.0] - 2026-10-09

### Added

- A mypy plugin, `plugins = ["nuke_di.mypy"]` (#52). At every `resolve()`, `inject()`, `@job` and `@worker` it
  walks the `__init__` of every client the call would build and reports what the container would raise, with the
  same message: an argument without a type hint, a type that is not a client, an optional client, a positional-only
  client and a cycle, with the path from the call (`resolving settle -> Orders -> Payments -> Orders`), all the
  errors of a tree at once, under the error code `nuke-di`. It also types the result of `inject()` as the function
  without its client arguments, `def (user_id: int) -> Coroutine[Any, Any, str]` instead of
  `Callable[..., Coroutine[Any, Any, str]]`; an argument after a client becomes keyword-only, as with the `partial`
  that `inject()` returns. The plugin reads only what mypy keeps in its cache, so a warm cache reports the same as a
  cold one, and a change to a client deep in a tree checks the calls of that tree again (the
  `get_additional_indirect_deps` hook of mypy 2.4, the checker's module references before; the `dmypy` daemon
  may miss such a change until it restarts). Works with mypy 1.13 and later; Pyright has no plugin API. A client
  whose type mypy sees differently from the container is read as the container reads it: a generic client with its
  parameters, `Repository[int]`, and an alias of a `type` statement are no client, a `__db` argument is not
  positional-only. See "Checking the tree with mypy" in `docs/guide/clients.md`.
- The repository's own `mypy` runs with the plugin: it reports exactly the intended errors of the error tests and
  of the `startup_failures` and `testing` examples, which carry `# type: ignore[nuke-di]`, and nothing else.

### Changed

- `job(hooks=...)` and `worker(hooks=...)` are typed as returning `EntrypointDecorator`, a protocol whose
  `__call__` keeps the type of the decorated function as `Callable[[F], F]` did: applying it is a call the plugin
  sees.
## [1.11.5] - 2026-10-09

### Documentation

- ADR-0006: a client lives as long as its container. Per-request or per-message clients are not added
  (#65 rejected): a transaction or anything else that lives for one request is opened in the handler
  through a method of a client. `NotSingletonClient` is a workaround slated for removal in a future major
  version; new code does not build on it. The decision is noted in CONTEXT.md, AGENTS.md, the FastAPI
  spec and the Clients guide page with its translations.

## [1.11.4] - 2026-10-09

### Added

- `examples/`: 21 runnable scenarios, each a package with a short README, the real output of its run and
  tests. One-off scripts and `@job`s with parameters, workers that consume a SQLite task queue and NATS
  (nats-py in a queue group), a periodic worker, background tasks, FastAPI, Litestar, FastStream on NATS
  and Starlette as a framework without an integration, settings from the environment, `NotSingletonClient`,
  dataclass clients, the graph, startup failures, hooks with metrics and JSON logs, a cookbook of tests and
  a service with an API, an outbox worker, a cleanup job and its Kubernetes manifests. They run from
  `examples/` (`uv run python -m hello.main`); `make examples` runs their tests, and the README "Documentation" section and its
  translations link to the index.
- `tests/test_examples.py` runs the tests of every example and its programs, workers stopped by a signal
  included, so an example that drifts from the library fails CI. The CI test job starts a NATS service for
  the NATS examples, which are skipped where no server listens on localhost:4222. mypy and pyright check
  `examples/` too.

## [1.11.3] - 2026-10-09

### Changed

- The README is a landing page now: the pitch, the Quick start, the principles, the comparison with other DI
  libraries, a job with command-line arguments and a FastAPI app, each with its real output. The full
  documentation moved, unchanged, into a guide of one page per topic in `docs/guide/` (clients, the container,
  workers and jobs, FastAPI, Litestar, FastStream, testing, configuration, errors, development), linked from the
  README "Documentation" section and translated into the same six languages in `docs/i18n/<language>/`. The
  example run of `benchmarks/run.py` moved into `docs/benchmarks.md`. The README links to the guide by
  absolute URLs, so they also work on PyPI. `tests/test_readme_translations.py` checks the guide pages and their
  translations as it checks the README, that a link to a section of another page lands on a heading, and that
  a translation links to the pages of its own language. The error for a client used as a pydantic type links
  to the FastAPI guide page.

## [1.11.2] - 2026-10-09

### Changed

- The benchmark baseline on Python 3.11–3.14 and the comparison with other libraries on 3.11.7 are retaken at
  1.11.1, after the performance changes of 1.9.1–1.11.1 (#29, #30, #32, #33, #35, #36) and the fix below; the
  1.9.0 figures are in the git history of `docs/benchmarks/`. A cold `resolve()` costs 3.7–6.9 µs per client
  instead of 7–14 µs, a chain of 1000 clients 4.2–5.1 ms instead of 12.3–13.8 ms, and a second container of
  the same process, what every test after the first pays, 1.1–1.7 µs per client with real or string
  annotations, where it cost the same as the first. A warm `resolve()` is 82–109 ns instead of 100–135 ns.
  `connect()` of a chain of 1000 clients on 3.11 takes 100 ms instead of 211 ms. Against the other libraries
  at 100 clients, a cold start costs 532 µs against 1.02 ms for dependency-injector, 1.38 ms for injector,
  13.2 ms for dishka and 21.0 ms for wireup; with string annotations dependency-injector is 1.2 times ahead; a
  cached root is 93 ns against 37 ns for dependency-injector and 97 ns for wireup; a FastAPI request costs the
  same as with dishka, half of wireup and dependency-injector. `docs/benchmarks.md`, the README "Performance"
  section and its translations show the new figures.
- `benchmarks/compare.py` makes the classes of the cold start for every sample, as the cold row of
  `benchmarks/run.py` does: with the same classes every sample, the per-class cache of 1.9.1 served `nuke-di`
  after the first one, so the row measured its second container, 158 µs for 100 clients instead of a cold
  about 0.5 ms (532 µs in the baseline).

### Fixed

- A warm `resolve()`, the singleton handed out again, is back to about 100 ns: the check that the class is a
  client ([#55](https://github.com/troyan-dy/nuke-di/issues/55)) runs after the cache lookup instead of before
  it, which a non-client never passes anyway. On 3.11.7 a warm `resolve()` of the same root in a loop took
  99 ns in 1.10.2, 164 ns in 1.11.0 and 1.11.1, and 99 ns now; the baseline has it at 82–109 ns on 3.11–3.14.
  An unhashable argument, `resolve({})`, still gets the "is not a client" message.

## [1.11.1] - 2026-10-09

### Changed

- `resolve()` builds a tree on a stack of frames of its own instead of a call per client of a chain, so a chain
  of any length resolves under the default recursion limit: a chain of 500 clients raised `RecursionError` on 3.11
  and one of 1000 on 3.14, and the tests resolve a chain of 2000. The path of a resolve, its cycle check and every
  error message are unchanged, a failure leaves no frame open, and a client's `__init__` that resolves from the
  same container still re-enters it. `benchmarks/run.py` no longer raises the recursion limit;
  `benchmarks/compare.py` still does, for dishka, wireup, injector and, on 3.11, dependency-injector. The saving
  is smaller than the 2–3 µs per client the issue expected: a chain of 1000 clients resolves in 3.95 ms instead
  of 4.50 ms cold and 1.36 ms instead of 1.47 ms in a second container on 3.11, 0.4–0.55 µs and 0.1–0.15 µs per
  client, and in 4.71 ms instead of 4.77 ms and 1.35 ms instead of 1.39 ms on 3.14, about 0.05 µs. On 3.11 the
  dict comprehension of the old code was a second Python frame per client of a chain, until PEP 709 inlined
  comprehensions in 3.12, which is also why the old limit was about half as long on 3.11. The wide tree of 1000
  is unchanged within a few percent either way: 4.30 against 4.14 ms cold and 1.65 against 1.60 ms in a second
  container on 3.11, 4.58 against 4.41 ms and 1.48 against 1.55 ms on 3.14 (`benchmarks/run.py --only resolve`,
  three interleaved runs of 20 repeats each) ([#35](https://github.com/troyan-dy/nuke-di/issues/35)).

## [1.11.0] - 2026-10-09

### Changed

- Every container error names the call, the state and the way out: `resolve(Cache): the container is already
  connected; resolve, inject, mock and override only work before connect(), flush() after disconnect()`,
  `connect(): already connected, call disconnect() first`, `disconnect(): already disconnected`; a timeout
  reads `Kafka did not connect within 30s (CONNECT_TIMEOUT_SECONDS)`; a failed `connect()` reads
  `Kafka.connect() raised OSError: broker kafka-1:9092 is unreachable`; a failed `__init__` reads
  `Strict.__init__ raised ValidationError (resolving Db -> Strict): ...`, the path before a cause that may span
  lines. The
  exception classes are the same, and "already connected" / "already disconnected" stay in the text, so a test
  that matches them keeps matching; the log records of the `nuke_di.core` logger carry the same texts
  ([#54](https://github.com/troyan-dy/nuke-di/issues/54)).
- Errors, logs and `ClientTiming.name` name a client by its `__qualname__`, so a nested class reads
  `Outer.Inner`, and in full, module included (`app.orders.Database`), when the container holds two clients
  with the same name, a Replacement counted; a unique name stays short, so every message shown in the README is unchanged
  ([#64](https://github.com/troyan-dy/nuke-di/issues/64)).

### Added

- `resolve()` refuses a class that is not a client, with
  `InvalidSignatureError: Settings is not a client: subclass Client or NotSingletonClient`, instead of building
  it and failing at `connect()` with an `AttributeError` on `connect`
  ([#55](https://github.com/troyan-dy/nuke-di/issues/55)).

## [1.10.2] - 2026-10-09

### Added

- CI runs the tests that need no framework on free-threaded CPython 3.14t with `PYTHON_GIL=0`, as
  `make test-free-threaded` does ([#32](https://github.com/troyan-dy/nuke-di/issues/32)).

### Fixed

- `resolve()`, `inject()`, `mock()`, `override()` and `flush()` are serialized by one reentrant lock per
  container, so a singleton asked for by two threads at once is built once instead of twice, and a resolve in
  one thread no longer reports the path of another as a `CircularDependencyError`. The lock is not held inside
  an `override()` block, and `connect()` / `disconnect()` stay unlocked: they belong to one event loop. A
  resolved singleton is still handed out without the lock, on purpose, so the warm path costs what it did; see "The container" in
  the README ([#32](https://github.com/troyan-dy/nuke-di/issues/32)).

## [1.10.1] - 2026-10-09

### Added

- The benchmark suite measures what real code pays: `resolve(), cold` of the wide, deep and mixed trees with
  string annotations (`wide, strings` and so on), the classes `from __future__ import annotations` produces,
  which cost about twice the real-type figure (`resolve(), cold` now builds its classes afresh for every
  sample, so a per-class cache cannot serve it); `resolve(), second container, classes seen before`, a fresh
  `Dependencies()` for classes resolved earlier in the process, what every test of a session pays and the
  row a per-class cache would change; and an `application` connect shape of 8 clients whose `connect()` and
  `disconnect()` sleep for 1–60 ms, with the wall time of the container against the critical path of the
  same coroutines, so the time lost at the layer barriers shows. `benchmarks/compare.py` runs the
  string-annotation trees through every library as an extra row of the cold-start summary; the baseline
  and the comparison in `docs/benchmarks.md` are retaken
  ([#38](https://github.com/troyan-dy/nuke-di/issues/38)).

## [1.10.0] - 2026-10-09

### Changed

- The autospec Replacement of `mock(cls)` and `override(cls)` is created with `instance=True`: it stands in
  for an instance, so calling it raises `TypeError` instead of returning another mock, and the graph labels
  it `NonCallableMagicMock`. It is still an instance of `cls`, and its async methods are still `AsyncMock`s
  ([#53](https://github.com/troyan-dy/nuke-di/issues/53)).
- pyright runs in `make lint` and in CI next to mypy, from `uvx` with a pinned version, over `src/` and
  `tests/`; `[tool.pyright]` in pyproject.toml holds its settings
  ([#60](https://github.com/troyan-dy/nuke-di/issues/60)).

### Fixed

- `Dependencies.mock(cls)` and `override(cls)` without a Replacement of your own are typed `Any`, as
  `unittest.mock.create_autospec` is, so `db.fetch_user.return_value = ...` and
  `db.fetch_user.assert_awaited_once_with(...)` from the README "Testing" examples pass `mypy --strict` and
  pyright; `mock(cls, new)` and `override(cls, new)` keep the type of the class. `tests/test_typing.py` runs
  `mypy --strict` over the Python blocks of the README "Testing" section, laid out as the files they name, so
  a README edit that breaks them fails CI ([#53](https://github.com/troyan-dy/nuke-di/issues/53)).
- `Dependencies.inject(func)` keeps the return type of `func`: `await injected(42)` is a `str` for a handler
  that returns one, not `Any`. The arguments of the result stay untyped, a type checker cannot subtract the
  client arguments from a signature ([#62](https://github.com/troyan-dy/nuke-di/issues/62)).
- `client_dataclass` is typed as an identity decorator, so `resolve(Checkout)` type-checks for a decorated
  class that subclasses `Client`; a class without the base is a client at runtime only, and the README
  recommends `@client_dataclass(frozen=True) class Checkout(Client):`
  ([#60](https://github.com/troyan-dy/nuke-di/issues/60)).

## [1.9.2] - 2026-10-09

### Changed

- `connect()` and `disconnect()` await each client's coroutine under `asyncio.timeout()` instead of
  `asyncio.wait_for()`, in the connecting task itself. On Python 3.11 `wait_for()` ran every call in a task
  of its own, about 40 µs per client per phase: a chain of 1000 clients takes 104 ms instead of 184 ms, a
  layer of 1000 clients 14.2 ms instead of 17.7 ms; 3.12 and later already ran the coroutine in the caller's
  task and are unchanged. Outcomes, errors and logs are the same, and a timeout of `0` still expires before
  the client's coroutine starts ([#30](https://github.com/troyan-dy/nuke-di/issues/30)).

### Fixed

- A `disconnect()` cancelled from outside (an ASGI server tearing down the lifespan, a second signal) left
  the container with `connected=False` but its clients, layers and timings still registered, so the next
  `connect()` would have reconnected the half-disconnected instances and `resolve()` would have handed them
  out. The container is now flushed whichever way `disconnect()` ends. A client whose `disconnect()` raises
  `CancelledError` of its own, re-raising the cancellation of a task it awaited for instance, no longer stops
  `disconnect()` there: the rest of its layer and the layers below are still disconnected, and the client is
  recorded as `cancelled`. The rollback of a failed `connect()` behaves the same
  ([#37](https://github.com/troyan-dy/nuke-di/issues/37)).

## [1.9.1] - 2026-10-09

### Changed

- The arguments of a client's `__init__` are read once per class in the process instead of on every resolve of
  every container: the result is kept on the class, keyed by the identity of the `__init__` it was read from.
  A subclass that inherits `__init__` shares the entry of its base class; one that redefines `__init__`, or a
  class whose `__init__` is replaced, is read again; mutating `__defaults__` or `__annotations__` of the same
  `__init__` in place after the first resolve is not seen. A type hint that fails to evaluate is not kept and
  fails again. A class whose `__init__` is `object.__init__` takes no arguments and is not inspected. The
  per-client debug records of `resolve()`, `connect()` and `disconnect()` are built only when the
  `nuke_di.core` logger is enabled for `DEBUG`. Together with the two changes below, cold `resolve()` of a
  tree of 100 or 1000 clients on the second container of a process went from 7.8–12.2 µs to 1.4–1.7 µs per
  client on CPython 3.14 ([#29](https://github.com/troyan-dy/nuke-di/issues/29)).
- The parameters of a plain `__init__` are read from its code object instead of `inspect.signature`, which
  stays for a decorated `__init__` (`__wrapped__`), a declared `__signature__` and a C function; the type hints
  still come from `get_type_hints`, so forward references and string annotations keep working. The first
  container of a process resolves a tree of 100 clients in about 0.43 ms instead of 0.94 ms
  ([#36](https://github.com/troyan-dy/nuke-di/issues/36)).
- The cycle check of `resolve()` looks a class up in a set beside the path list instead of scanning the list,
  which was as long as the depth of the resolution, about 30% of a chain of 1000 clients before: the chain
  now costs the same per client as a wide tree, 1.45 µs against 1.43 µs
  ([#33](https://github.com/troyan-dy/nuke-di/issues/33)).

## [1.9.0] - 2026-10-09

### Added

- `Dependencies.graph()` returns a `Graph` of the resolved clients: one `Node` per client in resolution order
  with its class, whether it is a singleton, its layer, the Replacement standing in for it and its dependencies
  by `__init__` argument name. `Graph.to_mermaid()` renders it as a Mermaid flowchart with the layers as
  subgraphs, which GitHub draws in a README, a pull request or an issue. `Graph` and `Node` are exported from
  `nuke_di`; see "The graph" in the README ([#13](https://github.com/troyan-dy/nuke-di/issues/13)).
- A recipe in "Testing" that checks the wiring of every entrypoint in CI with `Dependencies().inject()`,
  in place of the `NUKE_DI_CHECK` mode proposed in #13: the test gives the same result without a second way
  to start a process.

## [1.8.0] - 2026-10-08

### Added

- Benchmark suite in `benchmarks/`, measurement only: `uv run python benchmarks/run.py [--size N] [--repeat K]
  [--only SCENARIO] [--json PATH]` times `resolve()` of wide, deep and mixed trees of 10, 100 and 1000 no-op
  clients, cold and warm, the scheduling overhead of `connect()` / `disconnect()` above the clients' own
  coroutines, `inject()` and the call of an injected function, `NotSingletonClient` against a singleton,
  the `flush()` + `mock()` and `override()` cycle of a test, one FastAPI request through nuke-di against a
  plain `Depends()`, the import time of `nuke_di` and `nuke_di.fastapi` and the memory of a resolved tree,
  and prints a Markdown table with the median, the p95 and the figure per client. `docs/benchmarks.md`
  records the baseline on Python 3.11, 3.12, 3.13 and 3.14, with the JSON in `docs/benchmarks/`; CI runs
  the suite as a non-blocking smoke test; see "Performance" in the README
  ([#25](https://github.com/troyan-dy/nuke-di/issues/25)).
- `benchmarks/compare.py` runs the same trees through dishka, wireup, dependency-injector and injector:
  a cold container with its registration and the root, the root again, and one FastAPI request to a
  handler that takes a client through each library's integration. The libraries are the `compare`
  dependency group, installed with the dev dependencies. `--summary` prints the three figures that answer
  which one is faster, the best per row in bold with the ratios, and `benchmarks/chart.py` draws them
  as `docs/benchmarks/compare.png`; the figures are in `docs/benchmarks.md`.

## [1.7.1] - 2026-10-08

### Added

- `docs/adr/0005-third-party-objects-as-client-classes.md`: third-party objects are wrapped in `Client`
  subclasses; provider functions and built-in connectors
  ([#8](https://github.com/troyan-dy/nuke-di/issues/8)) are rejected, with the design principle behind
  it, also stated in AGENTS.md: keep the apparent simplicity, a feature reachable in a simpler existing
  way is not added.

## [1.7.0] - 2026-10-08

### Added

- Litestar integration, `nuke_di.litestar` (`pip install "nuke-di[litestar]"`, Litestar 2.15 or newer):
  `Litestar(..., plugins=[ClientPlugin()])` lets route handlers, `@websocket` handlers, controllers and
  their dependencies take clients by plain type hints, and connects the clients on startup. Litestar
  provides dependencies by name, so one argument name means one client in the app. See "Litestar" in
  the README, `docs/specs/litestar.md` and `docs/adr/0004-litestar-clients-by-name.md`
  ([#19](https://github.com/troyan-dy/nuke-di/issues/19)).
- FastStream integration, `nuke_di.faststream` (`pip install "nuke-di[faststream]"`, FastStream 0.6 or
  newer, any broker): after `setup(app)`, subscribers and their `Depends(...)` take clients by plain type
  hints; the clients connect before the brokers start and disconnect after they stop. A test starts the
  app with `TestApp` inside the test broker. See "FastStream" in the README and
  `docs/specs/faststream.md` ([#19](https://github.com/troyan-dy/nuke-di/issues/19)).
- FastAPI websocket endpoints and their dependencies take clients by type hint, on the app given to
  `setup()` and on a `ClientRouter` ([#19](https://github.com/troyan-dy/nuke-di/issues/19)).

## [1.6.0] - 2026-10-08

### Added

- Startup timings ([#14](https://github.com/troyan-dy/nuke-di/issues/14)): the container measures every client's
  `connect()` and `disconnect()`, not counting the wait for `CONNECT_CONCURRENCY`. `Dependencies.timings` holds one
  `ClientTiming` per client of the last `connect()` (name, layer, durations, and an outcome per phase: `"ok"`,
  `"failed"`, `"timed_out"` or `"cancelled"`) and outlives `disconnect()`; a worker or a job passes the same list to
  hooks as `Run.clients`.
- An `INFO` summary after a successful connect, e.g. `Connected 12 clients in 3 layers in 1.84s (slowest: Kafka
  1.52s, Postgres 0.21s, Redis 0.05s)`, and a `WARNING` for every client that used more than half of
  `CONNECT_TIMEOUT_SECONDS`. `DEBUG` records of a connected or disconnected client now carry its duration.
- Structured fields on every log record of `nuke_di`, for `logging`'s `extra=`: `client`, `layer`, `duration` and,
  on every record made inside a worker or a job (the container's and background tasks' included), `run`.

### Changed

- `import nuke_di` no longer imports `unittest` (now imported by `mock()`) or `argparse` (now imported when an
  entrypoint runs): about 5 ms less at the start of every process. `Option` moved to `nuke_di.options`; it is still
  exported from `nuke_di` and `nuke_di.cli`.

## [1.5.2] - 2026-10-08

### Added

- The README in Russian, Simplified Chinese, Spanish, Brazilian Portuguese, Japanese and Polish
  (`docs/i18n/README.<language>.md`), with a language switcher at the top of every README. Code examples and their
  output are not translated: a test checks that every translation shows exactly the code blocks of
  `README.md`, the same sections and links, and that the links resolve. The source package includes the translations.
- PyPI keywords and classifiers for search: `Framework :: FastAPI`, `Framework :: Pytest` (the pytest
  plugin list picks it up), application framework, workers, background jobs, graceful shutdown.

The code of the package is unchanged; its metadata and PyPI description are new.

## [1.5.1] - 2026-10-08

### Changed

- Every merge into `master` is a release: the `Release` workflow publishes the version in `pyproject.toml`
  to PyPI, tags it and creates a GitHub release with its CHANGELOG section. A pull request into `master`
  fails CI unless it raises the version and adds its CHANGELOG section and compare link; a change that
  reaches `master` without a new version fails the `Release` workflow. `make check-version` runs the same
  check locally. The package itself is unchanged.

## [1.5.0] - 2026-10-08

### Added

- FastAPI integration, `nuke_di.fastapi` (`pip install "nuke-di[fastapi]"`, FastAPI 0.105 or newer): path
  operations and their dependency functions take clients by plain type hints, e.g.
  `async def get_user(user_id: int, users: UserService)`; classes used as dependencies too. `setup(app)`
  connects the clients of the routes the app serves on startup and disconnects them on shutdown;
  `ClientRouter` is an `APIRouter` whose routes take clients the same way. A test replaces a client with
  `override()` before `TestClient` starts the app. See "FastAPI" in the README,
  `docs/specs/fastapi.md` and `docs/adr/0003-fastapi-signature-rewrite.md`
  ([#12](https://github.com/troyan-dy/nuke-di/issues/12)).
- A client used where pydantic expects a field type, e.g. in a router without `ClientRouter`, raises a
  `TypeError` that names the fix instead of pydantic's schema error. Models with `arbitrary_types_allowed`
  are unaffected.

## [1.4.0] - 2026-10-08

### Added

- `CircularDependencyError`, a subclass of `InvalidSignatureError`, names the cycle:
  `Circular dependency: Orders -> Payments -> Orders`
  ([#6](https://github.com/troyan-dy/nuke-di/issues/6)).

### Changed

- Resolution checks a client's `__init__` before calling it. A required argument without a type hint,
  of a type that is not a client (e.g. a `Protocol`), of an optional client (`Client | None`), or a
  positional-only client now raises `InvalidSignatureError` naming the argument and the resolution path,
  e.g. `(resolving Checkout -> Profiles)`. Before, `__init__` was called anyway and failed with an
  `InitializeDependencyError` wrapping `TypeError: missing 1 required positional argument`.
- A type hint that cannot be evaluated, in a client's `__init__` or in a function given to `inject()`,
  raises `InvalidSignatureError` instead of a bare `NameError`.
- These signatures failed before too, only with another exception. Code that caught
  `InitializeDependencyError` or `NameError` for them should catch `InvalidSignatureError`; in a worker or
  a job the exit code stays `1`.

### Fixed

- Clients that depend on each other in a cycle raised `RecursionError` with a thousand-frame traceback.

## [1.3.0] - 2026-10-08

### Added

- `Dependencies.override(cls, new=None)`: a context manager that registers a Replacement for `cls` until the
  end of the `with` block, across any number of connect / disconnect cycles, and leaves the container
  flushed. It needs a container without resolved clients on entry. Works with the global `DI`. See
  "Testing" in the README ([#7](https://github.com/troyan-dy/nuke-di/issues/7)).
- A pytest plugin, registered through the `pytest11` entry point, with the `di` (a fresh container) and
  `global_di` (the global `DI`, flushed before and after the test) fixtures. A test that leaves its
  container connected gets an error at teardown. Nothing is autouse. Turn it off with
  `pytest -p no:nuke_di`.

### Fixed

- `mock(cls)` after `cls` was resolved silently returned the real client, so a test ran against it while
  holding what it took for a mock. It now raises `ConnectError`: register Replacements before
  `resolve()` / `inject()`. Code that relied on the old result gets an error instead of a false pass.
- `mock(cls, new)` silently ignored `new` when `cls` already had a Replacement; it now raises
  `ConnectError`. Calling `mock(cls)` again still returns the registered Replacement.

## [1.2.0] - 2026-10-08

### Added

- Parameters: every annotated argument of a `@job` or `@worker` function that is not a client is filled
  from a command-line option, e.g. `python -m app.jobs.sync --date 2026-10-01`. Supported types are
  `str`, `int`, `float`, `Path`, `bool`, `date`, `datetime`, enums, `list[...]` of them and `... | None`
  ([#3](https://github.com/troyan-dy/nuke-di/issues/3)). See "Parameters" in the README and
  `docs/specs/entrypoint-parameters.md`.
- `Option` to give a parameter a help text and a one-letter alias through `Annotated`.
- `UsageError`: an invalid command line fails the run with exit code `2` before any client is resolved.

### Changed

- A worker or a job no longer ignores its command line: `--help` prints the generated help instead of
  running, and an unknown argument fails the run with exit code `2`.

## [1.1.0] - 2026-10-08

### Changed

- Clients connect concurrently in layers, from the deepest dependencies up, instead of one by one
  in resolution order. A client still connects only after its own dependencies, but there is no
  ordering between unrelated clients anymore: declare a dependency in `__init__` if you need one.
  `disconnect()` runs the layers in reverse, concurrently within a layer.
- A failed `connect()` cancels the clients still connecting in the same layer;
  the next layers never start. See `docs/adr/0001-layered-concurrent-connect.md`.
- Every client's `disconnect()` is bounded by `DISCONNECT_TIMEOUT_SECONDS` (default `10`). A hanging client
  is logged and the others still disconnect; before, it blocked shutdown forever.

### Fixed

- A failed or cancelled `connect()` disconnects the clients that already connected, layers in reverse,
  and leaves the container disconnected and empty. Before, they stayed connected and the container
  stayed in the connected state ([#1](https://github.com/troyan-dy/nuke-di/issues/1)).
- `inject()` now raises `InvalidSignatureError` for a function argument without a type hint.
  The check never fired before, so such functions were accepted silently.
  Unannotated `*args` / `**kwargs` are still allowed.

### Added

- `@job` and `@worker` turn an async function into the main program of a process run with `python -m`:
  the clients are injected and connected, the function runs, the clients disconnect and the process
  exits with `0`, `1` or `128 + signum`. See "Workers and jobs" in the README and
  `docs/adr/0002-entrypoint-runs-on-decoration.md`.
- `Shutdown` client, set on the first SIGTERM / SIGINT; the entrypoint is cancelled after
  `SHUTDOWN_GRACE_SECONDS` (default `10`) or on a second signal.
- `BackgroundTasks` client that supervises background tasks; a failing task fails the worker or job.
- Run hooks (`RunHook`, `Run`) to observe every run, e.g. for metrics or tracing.
- `CONNECT_CONCURRENCY` setting (`DependenciesSettings.connect_concurrency`) caps how many clients
  connect or disconnect at once; `0` (the default) means no limit.
- Line and branch coverage is 100% and enforced in CI (`fail_under = 100`).

## [1.0.0] - 2026-10-08

First public release, extracted from the `nuke.di` package of the nuke framework.

### Added

- `Client` / `NotSingletonClient` base classes with async `connect()` / `disconnect()` hooks.
- `Dependencies` container and the global `DI` instance: `resolve`, `inject`, `mock`, `flush`,
  `connect` / `disconnect` and `async with` support.
- `client_dataclass` decorator.
- `CONNECT_TIMEOUT_SECONDS` setting and `DependenciesSettings`.

### Changed compared to `nuke.di`

- No runtime dependencies: settings no longer use `pydantic-settings`, logging uses the standard
  `logging` module under the `nuke_di` logger.
- Clients no longer get a per-class `_logger` attribute.

[Unreleased]: https://github.com/troyan-dy/nuke-di/compare/v4.0.0...HEAD
[4.0.0]: https://github.com/troyan-dy/nuke-di/compare/v3.0.5...v4.0.0
[3.0.5]: https://github.com/troyan-dy/nuke-di/compare/v3.0.4...v3.0.5
[3.0.4]: https://github.com/troyan-dy/nuke-di/compare/v3.0.3...v3.0.4
[3.0.3]: https://github.com/troyan-dy/nuke-di/compare/v3.0.2...v3.0.3
[3.0.2]: https://github.com/troyan-dy/nuke-di/compare/v3.0.1...v3.0.2
[3.0.1]: https://github.com/troyan-dy/nuke-di/compare/v3.0.0...v3.0.1
[3.0.0]: https://github.com/troyan-dy/nuke-di/compare/v2.0.4...v3.0.0
[2.0.4]: https://github.com/troyan-dy/nuke-di/compare/v2.0.3...v2.0.4
[2.0.3]: https://github.com/troyan-dy/nuke-di/compare/v2.0.2...v2.0.3
[2.0.2]: https://github.com/troyan-dy/nuke-di/compare/v2.0.1...v2.0.2
[2.0.1]: https://github.com/troyan-dy/nuke-di/compare/v2.0.0...v2.0.1
[2.0.0]: https://github.com/troyan-dy/nuke-di/compare/v1.19.0...v2.0.0
[1.19.0]: https://github.com/troyan-dy/nuke-di/compare/v1.18.5...v1.19.0
[1.18.5]: https://github.com/troyan-dy/nuke-di/compare/v1.18.4...v1.18.5
[1.18.4]: https://github.com/troyan-dy/nuke-di/compare/v1.18.3...v1.18.4
[1.18.3]: https://github.com/troyan-dy/nuke-di/compare/v1.18.2...v1.18.3
[1.18.2]: https://github.com/troyan-dy/nuke-di/compare/v1.18.1...v1.18.2
[1.18.1]: https://github.com/troyan-dy/nuke-di/compare/v1.18.0...v1.18.1
[1.18.0]: https://github.com/troyan-dy/nuke-di/compare/v1.17.0...v1.18.0
[1.17.0]: https://github.com/troyan-dy/nuke-di/compare/v1.16.0...v1.17.0
[1.16.0]: https://github.com/troyan-dy/nuke-di/compare/v1.15.0...v1.16.0
[1.15.0]: https://github.com/troyan-dy/nuke-di/compare/v1.14.3...v1.15.0
[1.14.3]: https://github.com/troyan-dy/nuke-di/compare/v1.14.2...v1.14.3
[1.14.2]: https://github.com/troyan-dy/nuke-di/compare/v1.14.1...v1.14.2
[1.14.1]: https://github.com/troyan-dy/nuke-di/compare/v1.14.0...v1.14.1
[1.14.0]: https://github.com/troyan-dy/nuke-di/compare/v1.13.0...v1.14.0
[1.13.0]: https://github.com/troyan-dy/nuke-di/compare/v1.12.1...v1.13.0
[1.12.1]: https://github.com/troyan-dy/nuke-di/compare/v1.12.0...v1.12.1
[1.12.0]: https://github.com/troyan-dy/nuke-di/compare/v1.11.5...v1.12.0
[1.11.5]: https://github.com/troyan-dy/nuke-di/compare/v1.11.4...v1.11.5
[1.11.4]: https://github.com/troyan-dy/nuke-di/compare/v1.11.3...v1.11.4
[1.11.3]: https://github.com/troyan-dy/nuke-di/compare/v1.11.2...v1.11.3
[1.11.2]: https://github.com/troyan-dy/nuke-di/compare/v1.11.1...v1.11.2
[1.11.1]: https://github.com/troyan-dy/nuke-di/compare/v1.11.0...v1.11.1
[1.11.0]: https://github.com/troyan-dy/nuke-di/compare/v1.10.2...v1.11.0
[1.10.2]: https://github.com/troyan-dy/nuke-di/compare/v1.10.1...v1.10.2
[1.10.1]: https://github.com/troyan-dy/nuke-di/compare/v1.10.0...v1.10.1
[1.10.0]: https://github.com/troyan-dy/nuke-di/compare/v1.9.2...v1.10.0
[1.9.2]: https://github.com/troyan-dy/nuke-di/compare/v1.9.1...v1.9.2
[1.9.1]: https://github.com/troyan-dy/nuke-di/compare/v1.9.0...v1.9.1
[1.9.0]: https://github.com/troyan-dy/nuke-di/compare/v1.8.0...v1.9.0
[1.8.0]: https://github.com/troyan-dy/nuke-di/compare/v1.7.1...v1.8.0
[1.7.1]: https://github.com/troyan-dy/nuke-di/compare/v1.7.0...v1.7.1
[1.7.0]: https://github.com/troyan-dy/nuke-di/compare/v1.6.0...v1.7.0
[1.6.0]: https://github.com/troyan-dy/nuke-di/compare/v1.5.2...v1.6.0
[1.5.2]: https://github.com/troyan-dy/nuke-di/compare/v1.5.1...v1.5.2
[1.5.1]: https://github.com/troyan-dy/nuke-di/compare/v1.5.0...v1.5.1
[1.5.0]: https://github.com/troyan-dy/nuke-di/compare/v1.4.0...v1.5.0
[1.4.0]: https://github.com/troyan-dy/nuke-di/compare/v1.3.0...v1.4.0
[1.3.0]: https://github.com/troyan-dy/nuke-di/compare/v1.2.0...v1.3.0
[1.2.0]: https://github.com/troyan-dy/nuke-di/compare/v1.1.0...v1.2.0
[1.1.0]: https://github.com/troyan-dy/nuke-di/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/troyan-dy/nuke-di/releases/tag/v1.0.0
