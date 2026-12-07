# FastAPI handlers get clients from plain type hints, through a route class that rewrites signatures in place

A FastAPI path operation (and any dependency function it uses) declares a client the way a job does, by its type: `async def get_user(user_id: int, users: UserService)`. A route class (`ClientRoute` for the global `DI`, one per container) runs before FastAPI analyses the endpoint and sets `__signature__` on the function, replacing every client argument with `Annotated[UserService, Depends(<getter>)]`; FastAPI then injects it like any other dependency. A route only *records* its clients; the lifespan installed by `setup(app)` resolves the clients of the routes the app serves and connects the container on startup, and disconnects it on shutdown.

## Considered Options

- **A marker type** (`users: Inject[UserService]`, as in dishka's `FromDishka[T]`): explicit and needs no route class, but every handler repeats it, which is the verbosity this integration exists to remove.
- **A wrapper function** with a new signature instead of mutating the user's: FastAPI keys `app.dependency_overrides` by the dependency callable, so wrapping a dependency function silently disables the overrides users already have in their tests; a wrapper also has to re-implement generator delegation (`athrow` into a `yield` dependency) by hand.
- **Patching FastAPI internals** (`analyze_param`, `get_dependant`) so that no route class is needed: works for every router, but breaks on any internal refactor — FastAPI 0.142 already replaced route copying in `include_router` with lazy route groups.
- **Resolving clients when the route is declared**, like `inject()`: nothing to keep until startup, but importing the app module would build the client tree, and a test could no longer `override()` a client before starting the app.
- **Finding the clients by walking `app.routes` on startup**: routes of included routers are only reachable through FastAPI's private `_IncludedRouter` since 0.142. nuke-di records the includes itself instead, through `ClientRouter.include_router()` and the `app.include_router()` that `setup()` wraps.
- **One list of clients per container**: simple, but a startup would also connect the routes of other apps and of apps already dropped, which FastAPI's own caches keep alive.

## Consequences

- `__signature__` of a user function changes. Calling the function directly is unaffected; only introspection sees the `Depends`. A function is rewritten once, whatever the container; each app resolves its clients in its own container (see the revisit below).
- Every router must be a `ClientRouter` (or use `route_class=ClientRoute`); `setup(app)` covers the app itself. Forgetting it is caught by `Client.__get_pydantic_core_schema__`, which turns pydantic's schema error into a message that names the fix.
- FastAPI 0.14x applies router-, include- and app-level dependencies to included routes lazily, outside the route class. `ClientRouter` rewrites its own and its `include_router()` dependencies; `setup()` rewrites the app's and wraps `include_router()` of that app instance.
- A class used as a dependency gets its rewritten `__signature__` through a descriptor that returns it for that class only, since subclasses would inherit a plain attribute.
- Websocket endpoints: FastAPI builds `APIWebSocketRoute` without the route class, so `ClientRouter` and the app that `setup()` was given override `add_api_websocket_route()`, which every websocket declaration goes through, and rewrite the endpoint before FastAPI reads it. A websocket on a plain `APIRouter(route_class=ClientRoute)` is not covered.
- FastStream builds subscribers with fast-depends, which reads `inspect.signature()` as FastAPI does; `nuke_di.faststream` shares this rewrite (`nuke_di.integration`, public since 1.14.0) with `faststream.Depends` as the marker. FastStream builds a subscriber on every start, sometimes before the app's lifespan, so there a function is bound once, whatever the container, and the apps that share it run one at a time. One function cannot be rewritten for both frameworks: `TypeError`. Litestar matches dependencies by name instead, see ADR-0004.
- taskiq builds its dependency graphs with taskiq-dependencies, which reads `inspect.signature()` too; `nuke_di.taskiq` shares the rewrite with `TaskiqDepends` as the marker. A worker reads the signatures when it builds its receiver, before startup, so a task is rewritten when it is registered and bound once, whatever the container (`per_container=False`).
- A router included into a plain `APIRouter` rather than a `ClientRouter` is invisible on FastAPI 0.14x: its requests fail with "not connected".

## Revisited 2026-10-10: one signature for every container (1.18.2)

Until 1.18.1 a function declared again with another container was rewritten again from its original signature, on the premise that FastAPI reads a route's signature once, when the route is declared. FastAPI 0.137 broke the premise: `include_router()` keeps the router (`_IncludedRouter`) and builds its routes on the app's first request (`_EffectiveRouteContext.from_api_route` → `get_dependant`), reading whatever signature the container bound last has written. An app built before another container's app then failed on its included routes with "not connected", and of two apps running at once the older one served the newer one's clients.

Now a function is bound once (`per_container=False`), so every read of its signature gives the same result, on every FastAPI version. The `Depends` in the signature calls a getter that takes the request (`HTTPConnection`, a request or a websocket) and returns the client of `request.app`: `setup()` gives each app its own `Binding` for every shared one, resolved in the app's container on startup. Two apps on two containers still serve the same function at once, included routes too. A request to an app that has no `Binding` of its own for a function (an app that serves the routes of a set-up app, e.g. through `include_router(api.router)`, a mounted app, an app without `setup()`) gets the one copy that a running app filled, and "not connected" when there is none or more than one. The kit's `bind()` writes the getter through `DependsFramework._getter`, an internal field for `nuke_di.fastapi`, not part of the public kit. A side effect: `app.dependency_overrides` on one app while an app on another container runs no longer gets the other container's clients, since FastAPI reads an override's signature on every request. Rejected:

- **Rewriting the signatures again right before FastAPI reads them**: the lazy build has no public hook (it is not done through the route class, and websocket routes are rebuilt as plain `APIWebSocketRoute`), and its private internals changed between 0.137 and 0.142.
- **A copy of the function per container**: would break `app.dependency_overrides`, keyed by the original dependency, for the reason a wrapper was rejected above.
- **`app.dependency_overrides` mapping one getter to each app's own**: public and request-time, but a test that clears `dependency_overrides` would silently drop the clients.
- **`per_container=False` alone**: fixes the mix-up, but two apps sharing a handler could no longer run at once.

The getter costs no more than before: one request with one client measured 105 µs median against 107 µs on 1.18.1, and 105 µs for a plain FastAPI `Depends()` (`benchmarks/run.py --only fastapi --repeat 30`, CPython 3.14, FastAPI 0.142.4).

## Revisited in 3.0

The signature rewrite and FastAPI entry points (`setup()`, `ClientRoute`, `ClientRouter`) stay,
while the shared multi-framework integration kit (`_integration/`) was removed and absorbed
directly into `nuke_di.fastapi`.

Per-request app lookup (`_AppBindings` / `_Getter`) was also removed: each rewritten parameter
binds directly to `Depends(binding.get)`. Sequential apps on separate containers share route
functions cleanly; two apps running concurrently on the same shared route function fail fast
with `RuntimeError`. FastAPI `>=0.137` (lazy route groups) is the minimum supported version.
