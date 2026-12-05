import asyncio
import sys
from collections.abc import Awaitable, Callable, Iterable
from functools import partial

from suite.cli import options, read_options, run_scenarios
from suite.infrastructure import Sleeper
from suite.measure import timed
from suite.report import environment, summary, write_json
from suite.scenarios import scenarios
from suite.table import table
from suite.web import Get, serving

from nuke_di import Client


async def _in_order(clients: list[Client]) -> None:
    for instance in clients:
        await instance.connect()
    for instance in reversed(clients):
        await instance.disconnect()


ideal = partial(timed, _in_order)


async def after(
    tasks: dict[int, asyncio.Task[None]],
    others: Iterable[Sleeper],
    step: Callable[[], Awaitable[None]],
) -> None:
    for other in others:
        await tasks[id(other)]
    await step()


async def critical_path(clients: list[Sleeper]) -> float:
    consumers: dict[int, list[Sleeper]] = {id(client): [] for client in clients}
    for client in clients:
        for dependency in client.dependencies:
            consumers[id(dependency)].append(client)
    return await timed(_schedule, clients, consumers)


async def _schedule(clients: list[Sleeper], consumers: dict[int, list[Sleeper]]) -> None:
    connects: dict[int, asyncio.Task[None]] = {}
    for client in clients:
        step = after(connects, client.dependencies, client.connect)
        connects[id(client)] = asyncio.create_task(step)
    await asyncio.gather(*connects.values())
    disconnects: dict[int, asyncio.Task[None]] = {}
    for client in clients:
        step = after(disconnects, consumers[id(client)], client.disconnect)
        disconnects[id(client)] = asyncio.create_task(step)
    await asyncio.gather(*disconnects.values())


async def request_samples(app: object, path: str, repeat: int, loops: int = 200) -> list[float]:
    async with serving(app, path) as get:
        samples = []
        for _ in range(repeat):
            seconds = await timed(_requests, get, path, loops)
            samples.append(seconds / loops)
        return samples


async def _requests(get: Get, path: str, loops: int) -> None:
    for _ in range(loops):
        await get(path)


SCENARIOS = scenarios(ideal, critical_path, request_samples)


def main(argv: list[str] | None = None) -> int:
    parser = options("Measure what nuke-di costs; see docs/benchmarks.md.", SCENARIOS)
    args, sizes = read_options(parser, argv)
    env = environment(sizes, args.repeat)
    sys.stdout.write(f"{summary(env)}\n\n")
    measurements = run_scenarios(SCENARIOS, args.only, sizes, args.repeat)
    sys.stdout.write(f"{table(measurements)}\n")
    write_json(args.json, env, measurements)
    return 0


if __name__ == "__main__":
    sys.exit(main())
