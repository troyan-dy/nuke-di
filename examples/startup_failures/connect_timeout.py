import asyncio

from nuke_di import ConnectTimeoutError, Dependencies

from startup_failures.clients import Reports


async def main() -> None:
    deps = Dependencies()
    deps.resolve(Reports)
    try:
        await deps.connect()
    except ConnectTimeoutError as exc:
        print(f"{type(exc).__name__}: {exc}")
        print(f"__cause__: {exc.__cause__!r}")


if __name__ == "__main__":
    asyncio.run(main())
