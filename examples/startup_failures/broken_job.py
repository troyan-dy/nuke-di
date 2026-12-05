import logging
from collections.abc import Callable, Coroutine
from typing import Any, TypeAlias, cast

from nuke_di import entrypoint

from startup_failures.resolution import Checkout

_Entrypoint: TypeAlias = Callable[..., Coroutine[Any, Any, None]]

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)-5s %(name)s: %(message)s")


async def checkout(checkout: Checkout) -> None:
    print("checkout: never runs, Cache cannot be built")


entrypoint(cast(_Entrypoint, checkout))
