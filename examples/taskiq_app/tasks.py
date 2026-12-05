from collections.abc import AsyncGenerator
from typing import Annotated, Any

from nuke_di.taskiq import setup
from taskiq import Context, InMemoryBroker, TaskiqDepends

from taskiq_app.clients import Mailer, Reports

broker = InMemoryBroker()
setup(broker)
_TASKIQ_DEPENDS: Any = TaskiqDepends()


@broker.task
async def send_report(user_id: int, reports: Reports = _TASKIQ_DEPENDS) -> str:
    return await reports.send_weekly(user_id)


async def notify_admin(context: Annotated[Context, TaskiqDepends()], mailer: Mailer) -> AsyncGenerator[None, None]:
    yield
    task_name = context.message.task_name
    await mailer.send("admin", f"{task_name} finished")


_NOTIFY_ADMIN = TaskiqDepends(notify_admin)


@broker.task
async def send_reports(
    user_ids: list[int],
    reports: Reports = _TASKIQ_DEPENDS,
    _: None = _NOTIFY_ADMIN,
) -> int:
    for user_id in user_ids:
        await reports.send_weekly(user_id)
    return len(user_ids)
