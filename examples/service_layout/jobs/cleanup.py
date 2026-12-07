import asyncio
import datetime

from nuke_di import DI

from service_layout.clients import Outbox


async def cleanup(outbox: Outbox, older_than_days: int = 7) -> None:
    deleted = await outbox.delete_sent(datetime.timedelta(days=older_than_days))
    print(f"cleanup: deleted {deleted} sent outbox rows older than {older_than_days} days")


async def main() -> None:
    injected = DI.inject(cleanup)
    async with DI:
        await injected()


if __name__ == "__main__":
    asyncio.run(main())
