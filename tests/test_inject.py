import functools
import gc
import inspect
import weakref
from collections.abc import AsyncGenerator, Callable, Generator
from dataclasses import dataclass, field
from typing import Any, cast

import pytest

from nuke_di import Client, Dependencies, InvalidSignatureError


class InnerDeps(Client):
    def number(self) -> int:
        return 1


class PublicClient(Client):
    def __init__(self, inner: InnerDeps):
        self.inner = inner

    async def add(self, left: int, right: int) -> int:
        return left + right


async def any_func(number: int, adder: PublicClient, inner: InnerDeps) -> int:
    assert adder.inner is inner

    return await adder.add(number, inner.number())


async def test_inject() -> None:
    dep = Dependencies()
    new_func = dep.inject(any_func)

    async with dep:
        assert (await new_func(1)) == 2


def test_inject_rejects_argument_without_type_hint() -> None:
    def func(number: object, inner: InnerDeps) -> None: ...

    func.__annotations__ = {"inner": InnerDeps, "return": None}

    with pytest.raises(InvalidSignatureError, match='"number"'):
        cast(Any, Dependencies()).inject(func)


async def test_inject_allows_untyped_var_arguments() -> None:
    def func(*args: Any, inner: InnerDeps, **kwargs: Any) -> InnerDeps:
        return inner

    func.__annotations__ = {"inner": InnerDeps, "return": InnerDeps}

    dep = Dependencies()
    bound = dep.inject(func)
    async with dep:
        assert bound().__class__ is InnerDeps


class Request:
    def __init__(self, number: int) -> None:
        self.number = number


class OptionalClient(Client):
    def __init__(self, inner: InnerDeps | None = None) -> None:
        self.inner = inner


def optional_client(inner: InnerDeps | None = None) -> None: ...


def positional_client(inner: InnerDeps, /) -> None: ...


def test_optional_client_is_invalid_even_with_a_default() -> None:
    dep = Dependencies()
    with pytest.raises(InvalidSignatureError, match="a client cannot be optional"):
        cast(Any, dep).resolve(OptionalClient)
    with pytest.raises(InvalidSignatureError, match="a client cannot be optional"):
        cast(Any, dep).inject(optional_client)
    assert not dep.clients


def test_positional_only_client_fails_at_binding() -> None:
    dep = Dependencies()
    with pytest.raises(InvalidSignatureError, match="is positional-only, a client is passed by keyword"):
        cast(Any, dep).inject(positional_client)
    assert not dep.clients


async def test_plain_arguments_are_still_supplied_by_the_caller() -> None:
    def handler(request: Request, inner: InnerDeps) -> int:
        return request.number + inner.number()

    dep = Dependencies()
    bound = dep.inject(handler)
    async with dep:
        assert bound(Request(4)) == 5


async def test_injected_function_requires_connected_container() -> None:
    def sync_handler(inner: InnerDeps) -> InnerDeps:
        return inner

    async def async_handler(inner: InnerDeps) -> InnerDeps:
        return inner

    dep = Dependencies()
    with pytest.raises(RuntimeError, match=r"sync_handler.*requires a connected container"):
        dep.inject(sync_handler)()
    with pytest.raises(RuntimeError, match=r"async_handler.*requires a connected container"):
        await dep.inject(async_handler)()
    with pytest.raises(RuntimeError, match=r"stream.*requires a connected container"):
        next(dep.inject(stream)())
    with pytest.raises(RuntimeError, match=r"async_stream.*requires a connected container"):
        await anext(dep.inject(async_stream)())

    seen_states: list[str] = []

    class ProbeClient(Client):
        async def connect(self) -> None:
            with pytest.raises(RuntimeError, match=r"requires a connected container"):
                bound_sync()
            seen_states.append("connecting")

        async def disconnect(self) -> None:
            with pytest.raises(RuntimeError, match=r"requires a connected container"):
                bound_sync()
            seen_states.append("disconnecting")

    probe_dep = Dependencies()
    probe_dep.resolve(ProbeClient)
    bound_sync = probe_dep.inject(sync_handler)
    async with probe_dep:
        assert isinstance(bound_sync(), InnerDeps)
    assert seen_states == ["connecting", "disconnecting"]


async def test_injected_function_is_stale_after_flush() -> None:
    seen: list[InnerDeps] = []

    def handler(inner: InnerDeps) -> InnerDeps:
        seen.append(inner)
        return inner

    dep = Dependencies()
    bound = dep.inject(handler)
    async with dep:
        first = bound()

    with pytest.raises(RuntimeError, match=r"handler.*inject again"):
        bound()
    assert seen == [first]
    rebound = dep.inject(handler)
    async with dep:
        assert rebound() is not first


async def test_injected_coroutine_checks_its_binding_when_awaited() -> None:
    seen: list[InnerDeps] = []

    async def handler(inner: InnerDeps, label: str = "default") -> str:
        seen.append(inner)
        return label

    dep = Dependencies()
    bound = dep.inject(handler)
    assert inspect.iscoroutinefunction(bound)
    assert inspect.signature(bound).bind()
    pending = bound()

    async with dep:
        assert await bound(label="ready") == "ready"

    dep.resolve(InnerDeps)
    async with dep:
        with pytest.raises(RuntimeError, match=r"handler.*inject again"):
            await pending
        with pytest.raises(RuntimeError, match=r"handler.*inject again"):
            await bound()

    assert len(seen) == 1
    rebound = dep.inject(handler)
    async with dep:
        assert await rebound() == "default"


def test_function_without_injected_clients_is_still_callable_after_flush() -> None:
    def handler(request: Request) -> int:
        return request.number

    dep = Dependencies()
    bound = dep.inject(handler)
    dep.flush()
    assert bound(Request(7)) == 7


def stream(inner: InnerDeps) -> Generator[int, None, None]:
    yield inner.number()


async def async_stream(inner: InnerDeps) -> AsyncGenerator[int, int | None]:
    try:
        sent = yield inner.number()
    except LookupError:
        yield -1
    else:
        yield sent or 2


async def test_injected_generator_checks_binding_before_first_iteration() -> None:
    dep = Dependencies()
    injected = dep.inject(stream)
    assert inspect.isgeneratorfunction(injected)
    async with dep:
        assert list(injected()) == [1]
    pending = dep.inject(stream)()
    dep.flush()
    with pytest.raises(RuntimeError, match=r"stream.*inject again"):
        next(pending)


async def test_injected_async_generator_checks_binding_before_first_iteration() -> None:
    dep = Dependencies()
    injected = dep.inject(async_stream)
    assert inspect.isasyncgenfunction(injected)
    pending = injected()
    dep.flush()
    with pytest.raises(RuntimeError, match=r"async_stream.*inject again"):
        await anext(pending)


async def test_injected_async_generator_forwards_iteration_and_throw() -> None:
    dep = Dependencies()
    injected = dep.inject(async_stream)
    async with dep:
        assert [number async for number in injected()] == [1, 2]

        generator = injected()
        assert await anext(generator) == 1
        assert await generator.athrow(LookupError()) == -1
        await generator.aclose()


async def test_injected_async_generator_forwards_sent_values() -> None:
    dep = Dependencies()
    injected = dep.inject(async_stream)
    async with dep:
        generator = injected()
        assert await anext(generator) == 1
        assert await generator.asend(7) == 7
        await generator.aclose()


async def test_inject_validates_clients_declared_in_a_class_constructor() -> None:
    class NeedsClient:
        def __init__(self, inner: InnerDeps) -> None:
            self.inner = inner

    dep = Dependencies()
    bound = dep.inject(NeedsClient)
    async with dep:
        assert bound().inner is dep.resolve(InnerDeps)
    with pytest.raises(InvalidSignatureError, match="a client cannot be optional"):
        cast(Any, dep).inject(OptionalClient)


async def test_dataclass_subclass_with_custom_post_init_supports_inject_and_lifecycle() -> None:
    @dataclass(eq=False, repr=False)
    class CustomDependencies(Dependencies):
        label: str = "custom"

        def __post_init__(self) -> None:
            self.initialized_label = self.label

    def read_inner(inner: InnerDeps) -> InnerDeps:
        return inner

    dep = CustomDependencies(label="ok")
    assert dep.initialized_label == "ok"
    bound = dep.inject(read_inner)
    async with dep:
        assert isinstance(bound(), InnerDeps)
    assert not dep.connected
    dep.flush()
    rebound = dep.inject(read_inner)
    async with dep:
        assert isinstance(rebound(), InnerDeps)


async def test_flushed_injected_binding_does_not_retain_next_generation() -> None:
    def read_inner(inner: InnerDeps) -> InnerDeps:
        return inner

    def make_stale() -> tuple[Any, weakref.ref[Dependencies], weakref.ref[InnerDeps]]:
        dep = Dependencies()
        stale = dep.inject(read_inner)
        dep.flush()
        fresh = dep.resolve(InnerDeps)
        return stale, weakref.ref(dep), weakref.ref(fresh)

    stale, dep_ref, fresh_ref = make_stale()
    gc.collect()
    assert dep_ref() is None
    assert fresh_ref() is None
    with pytest.raises(RuntimeError, match=r"read_inner.*inject again"):
        stale()


async def test_stale_binding_stays_rejected_after_next_generation_connects() -> None:
    def read_inner(inner: InnerDeps) -> InnerDeps:
        return inner

    dep = Dependencies()
    stale = dep.inject(read_inner)
    dep.flush()
    rebound = dep.inject(read_inner)
    async with dep:
        with pytest.raises(RuntimeError, match=r"read_inner.*inject again"):
            stale()
        assert isinstance(rebound(), InnerDeps)


async def test_sync_wrapped_coroutine_checks_lifetime_on_await() -> None:
    def trace(fn: Callable[..., Any]) -> Callable[..., Any]:
        @functools.wraps(fn)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            return fn(*args, **kwargs)

        return wrapper

    @trace
    async def decorated(inner: InnerDeps) -> int:
        return inner.number()

    dep = Dependencies()
    bound = dep.inject(decorated)
    async with dep:
        assert await bound() == 1
        pending = bound()
    with pytest.raises(RuntimeError, match=r"decorated.*inject again"):
        await pending


async def test_inject_skips_dataclass_init_false_class_annotations() -> None:
    @dataclass
    class Service:
        inner: InnerDeps
        cached: InnerDeps = field(init=False)

    dep = Dependencies()
    bound = dep.inject(Service)
    async with dep:
        service = bound()
        assert isinstance(service.inner, InnerDeps)
        assert not hasattr(service, "cached")
