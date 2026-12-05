import asyncio

from nuke_di import Client


class Sleeper(Client):
    connect_seconds: float = 0
    disconnect_seconds: float = 0
    dependencies: tuple["Sleeper", ...] = ()

    async def connect(self) -> None:
        await asyncio.sleep(self.connect_seconds)

    async def disconnect(self) -> None:
        await asyncio.sleep(self.disconnect_seconds)


class Settings(Sleeper):
    connect_seconds = 0.001


class Postgres(Sleeper):
    connect_seconds = 0.03
    disconnect_seconds = 0.005

    def __init__(self, settings: Settings) -> None:
        self.dependencies = (settings,)


class Redis(Sleeper):
    connect_seconds = 0.02
    disconnect_seconds = 0.002

    def __init__(self, settings: Settings) -> None:
        self.dependencies = (settings,)


class Kafka(Sleeper):
    connect_seconds = 0.06
    disconnect_seconds = 0.01

    def __init__(self, settings: Settings) -> None:
        self.dependencies = (settings,)
