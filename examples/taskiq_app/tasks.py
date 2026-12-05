from collections.abc import AsyncGenerator
from typing import Annotated

from nuke_di.taskiq import setup
from taskiq import Context, InMemoryBroker, TaskiqDepends

from taskiq_app.clients import Mailer, Reports

broker = InMemoryBroker()
setup(broker)


@broker.task
async def send_report(user_id: int, reports: Reports = TaskiqDepends()) -> str:  # noqa: WPS404
    return await reports.send_weekly(user_id)


async def notify_admin(context: Annotated[Context, TaskiqDepends()], mailer: Mailer) -> AsyncGenerator[None, None]:
    yield
    task_name = context.message.task_name
    await mailer.send("admin", f"{task_name} finished")


@broker.task
async def send_reports(
    user_ids: list[int],
    reports: Reports = TaskiqDepends(),  # noqa: WPS404
    _: None = TaskiqDepends(notify_admin),  # noqa: WPS404
) -> int:
    for user_id in user_ids:
        await reports.send_weekly(user_id)
    return len(user_ids)
