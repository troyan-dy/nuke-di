import asyncio
import logging
from typing import Any, cast

from nuke_di import DI

from startup_failures.resolution import Checkout


async def checkout(checkout: Checkout) -> None:
    print("checkout: never runs, Cache cannot be built")


async def main() -> None:
    injected = cast(Any, DI).inject(checkout)
    async with DI:
        await injected()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)-5s %(name)s: %(message)s")
    asyncio.run(main())
