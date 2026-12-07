import asyncio

from nuke_di import DI

from testing.clients import Queue, Signups


async def signups(queue: Queue, users: Signups) -> None:
    email = await queue.get()
    user_id = await users.register(email)
    print(f"signups: registered {email} as user {user_id}")


async def main() -> None:
    injected = DI.inject(signups)
    async with DI:
        await injected()


if __name__ == "__main__":
    asyncio.run(main())
