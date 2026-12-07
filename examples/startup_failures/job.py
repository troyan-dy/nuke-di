import asyncio
import logging

from nuke_di import DI

from startup_failures.clients import Orders


async def publish(orders: Orders) -> None:
    print("publish: never runs, Kafka is down")


async def main() -> None:
    injected = DI.inject(publish)
    async with DI:
        await injected()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)-5s %(name)s: %(message)s")
    asyncio.run(main())
