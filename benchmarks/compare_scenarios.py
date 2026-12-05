import itertools
from collections.abc import Callable, Iterator
from functools import partial
from typing import Final

from compare_trees import trees
from libraries.compared import LIBRARIES
from libraries.library import Library
from suite.measure import Measurement, collect, measure
from suite.shapes import SHAPES
from suite.trees import Tree, built, shape_label

COLD_START: Final = "cold: container, registration, root"
WARM: Final = "warm: the root again"
_RECURSION_ERROR: Final = "RecursionError"
_HINTS: Final = (False, True)


def attempt(measurement: Measurement, sample: Callable[[], float], repeat: int) -> Measurement:
    try:
        measurement.samples = collect(sample, repeat)
    except RecursionError:
        measurement.error = _RECURSION_ERROR
    return measurement


def cold_sample(library: Library, build: Callable[[], Tree]) -> float:
    with built(build) as tree:
        library.prepare(tree)
        return measure(library.cold, 1, tree)


def cold_scenario(sizes: list[int], repeat: int) -> Iterator[Measurement]:
    for strings in _HINTS:
        for shape, size, library in itertools.product(SHAPES, sizes, LIBRARIES):
            yield _cold(library, shape, strings, size, repeat)


def _cold(library: Library, shape: str, strings: bool, size: int, repeat: int) -> Measurement:
    build = partial(SHAPES[shape], size, strings)
    label = shape_label(shape, strings)
    measurement = Measurement(COLD_START, label, size, [], library=library.name)
    return attempt(measurement, partial(cold_sample, library, build), repeat)


def warm_scenario(sizes: list[int], repeat: int) -> Iterator[Measurement]:
    for shape, size, tree in trees(sizes):
        for library in LIBRARIES:
            yield _warm(library, shape, size, tree, repeat)


def _warm(library: Library, shape: str, size: int, tree: Tree, repeat: int) -> Measurement:
    measurement = Measurement(WARM, shape, size, [], per_client=False, library=library.name)
    try:
        get = library.warm(tree)
    except RecursionError:
        measurement.error = _RECURSION_ERROR
        return measurement
    return attempt(measurement, partial(measure, get, 1000), repeat)
