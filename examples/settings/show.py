import asyncio

from nuke_di import DI

from settings.clients import Cache, Database, Settings


async def show(settings: Settings, db: Database, cache: Cache) -> None:
    print(f"show: {settings}")
    shared = db.settings is settings and cache.settings is settings
    print(f"show: one Settings for everyone: {shared}")


async def main() -> None:
    injected = DI.inject(show)
    async with DI:
        await injected()


if __name__ == "__main__":
    asyncio.run(main())
