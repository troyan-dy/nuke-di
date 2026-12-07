import asyncio

from nuke_di import DI

from testing.clients import Database, Mailer


async def reminders(db: Database, mailer: Mailer, limit: int = 100, dry_run: bool = False) -> None:
    emails = await db.unconfirmed(limit)
    for email in emails:
        if dry_run:
            print(f"reminders: would remind {email}")
        else:
            await mailer.send(email, "Please confirm your email")
    print(f"reminders: {len(emails)} users")


async def main() -> None:
    injected = DI.inject(reminders)
    async with DI:
        await injected()


if __name__ == "__main__":
    asyncio.run(main())
