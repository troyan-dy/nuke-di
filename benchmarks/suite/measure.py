import gc
import statistics
import time
from collections.abc import Awaitable, Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from functools import partial
from typing import Final, TypeVar

_QUANTILE_BUCKETS: Final = 20
_P95_CUTPOINT_INDEX: Final = 18

SampleT = TypeVar("SampleT")


@dataclass
class Measurement:
    scenario: str
    shape: str
    size: int | None
    samples: list[float]
    unit: str = "s"
    per_client: bool = True
    library: str | None = None
    error: str | None = None

    @property
    def median(self) -> float:
        return statistics.median(self.samples)

    @property
    def p95(self) -> float:
        if len(self.samples) < 2:
            return max(self.samples)
        return statistics.quantiles(self.samples, n=_QUANTILE_BUCKETS, method="inclusive")[_P95_CUTPOINT_INDEX]

    @property
    def per_client_value(self) -> float | None:
        if self.size is None or not self.per_client or self.error is not None:
            return None
        return self.median / self.size


@contextmanager
def gc_paused() -> Iterator[None]:
    gc.disable()
    try:
        yield
    finally:
        gc.enable()


def measure(fn: Callable[..., object], loops: int, *args: object) -> float:
    with gc_paused():
        started = time.perf_counter()
        for _ in range(loops):
            fn(*args)
        return (time.perf_counter() - started) / loops


def collect(sample: Callable[[], SampleT], repeat: int) -> list[SampleT]:
    sample()
    return [sample() for _ in range(repeat)]


def measured(
    repeat: int,
    fn: Callable[..., object],
    loops: int,
    *args: object,
) -> list[float]:
    return collect(partial(measure, fn, loops, *args), repeat)


async def timed(run: Callable[..., Awaitable[object]], *args: object) -> float:
    with gc_paused():
        started = time.perf_counter()
        await run(*args)
        return time.perf_counter() - started
