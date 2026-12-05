import logging

from nuke_di import entrypoint

from startup_failures.resolution import Checkout

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)-5s %(name)s: %(message)s")


@entrypoint  # type: ignore[nuke-di]
async def checkout(checkout: Checkout) -> None:
    print("checkout: never runs, Cache cannot be built")
