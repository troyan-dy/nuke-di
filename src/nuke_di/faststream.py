"""
FastStream integration: subscriber handlers and their dependencies take clients by type hint.

See docs/specs/faststream.md and docs/adr/0003-fastapi-signature-rewrite.md.
"""

from collections.abc import Callable, Iterator
from typing import Any

from faststream import Depends, FastStream
from faststream.asgi import AsgiFastStream

from nuke_di._integration import Binding, DependsFramework, bind, unique, wrap_lifespan
from nuke_di.core import DI, Dependencies

__all__ = ("setup",)


def _noop() -> None: ...  # pragma: no cover


_FASTSTREAM_DEPENDS_TYPE = type(Depends(_noop))

_FASTSTREAM = DependsFramework(
    name="FastStream",
    depends=_FASTSTREAM_DEPENDS_TYPE,
    make_depends=Depends,
    not_started=(
        "{client} was not started with the app: declare its subscriber on a broker of the app before the app "
        "starts, or on a router included into that broker"
    ),
    not_connected="{client} is not connected: start the app with its lifespan, e.g. `async with TestApp(app)`",
    per_container=False,
)


def setup(app: FastStream | AsgiFastStream, container: Dependencies = DI) -> None:
    """
    Fill client arguments of the subscribers of `app`'s brokers, and run `container` with the app: connect
    it before the brokers start, disconnect it after they stop.
    """
    app.lifespan_context = wrap_lifespan(app.lifespan_context, container, lambda: _app_bindings(app, container))
    for broker in app.brokers:
        _rewrite_on_build(broker, container)


class _Rewrite:
    """
    Rewrites a subscriber's function whenever FastStream builds the subscriber, i.e. on every broker start:
    a broker started without the app then raises "not connected" instead of reading the client from the
    message. One per broker: a function is bound once, whatever the container.
    """

    def __init__(self, container: Dependencies) -> None:
        self.container = container

    def __call__(self, call: Callable[..., Any]) -> Callable[..., Any]:
        bind(call, self.container, _FASTSTREAM)
        return call


def _rewrite_on_build(broker: Any, container: Dependencies) -> None:
    """Attach one `_Rewrite` decorator per broker, updating its target container on repeated setup calls."""
    config = broker.config.fd_config
    rewrite = next((decorator for decorator in config.call_decorators if isinstance(decorator, _Rewrite)), None)
    if rewrite is None:
        config.call_decorators = (*config.call_decorators, _Rewrite(container))
    else:
        rewrite.container = container


def _app_bindings(app: FastStream | AsgiFastStream, container: Dependencies) -> list[Binding]:
    """
    The clients of every subscriber the brokers of `app` serve, routers included, each once.
    """
    subscribers = (subscriber for broker in app.brokers for subscriber in broker.subscribers)
    return unique(binding for subscriber in subscribers for binding in _subscriber_bindings(subscriber, container))


def _subscriber_bindings(subscriber: Any, container: Dependencies) -> Iterator[Binding]:
    outer_config = getattr(subscriber, "_outer_config", None)
    for depends in getattr(outer_config, "broker_dependencies", ()):
        yield from bind(depends.dependency, container, _FASTSTREAM)
    for call in subscriber.calls:
        yield from bind(_declared(call.handler), container, _FASTSTREAM)
        for depends in call.dependencies:
            yield from bind(depends.dependency, container, _FASTSTREAM)


def _declared(handler: Any) -> Callable[..., Any]:
    """
    The function a subscriber was declared with (`_declared_call` on FastStream 0.7+, `_original_call` on 0.6).
    """
    declared_call = getattr(handler, "_declared_call", None)
    return handler._original_call if declared_call is None else declared_call  # type: ignore[no-any-return]
