import asyncio
from collections.abc import Sequence

from nuke_di import Dependencies

from plain_script.clients import Customers, Sqlite

DEMO_CUSTOMERS = (
    ("Ada Lovelace", "ada@example.com"),
    ("Alan Turing", "alan@example.com"),
    ("Grace Hopper", "grace@example.com"),
    ("Edsger Dijkstra", "edsger@example.com"),
    ("Barbara Liskov", "barbara@example.com"),
)


async def seed(customers: Customers, rows: Sequence[tuple[str, str]]) -> int:
    await customers.recreate()
    await customers.add_many(rows)
    return await customers.count()


async def main() -> None:
    deps = Dependencies()
    injected = deps.inject(seed)
    db = deps.resolve(Sqlite)
    async with deps:
        total = await injected(rows=DEMO_CUSTOMERS)
        print(f"seed: {total} customers in {db.path}")


if __name__ == "__main__":
    asyncio.run(main())
