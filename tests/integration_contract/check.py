from collections.abc import Awaitable, Callable
from contextlib import AbstractAsyncContextManager
from typing import Any, TypeAlias

from nuke_di._integration import DependsFramework, Framework
from nuke_di.core import Dependencies
from tests.integration_contract.cases import (
    CASE_NOTES,
    _dependency,
    _failed_connect,
    _handler,
    _not_connected,
    _override,
)
from tests.integration_contract.outcomes import Send, _events

_Case: TypeAlias = Callable[[Framework, Any, Any], Awaitable[None]]


async def check(
    framework: Framework,
    make_app: Callable[[Dependencies, Callable[..., Any]], Any],
    run: Callable[[Any, bool], AbstractAsyncContextManager[Send]],
) -> None:
    cases: list[_Case] = [_handler, _override, _not_connected, _failed_connect]
    if isinstance(framework, DependsFramework):
        cases.insert(1, _dependency)
    errors: list[Exception] = []
    for case in cases:
        _events.clear()
        try:
            await _run_case(case, framework, make_app, run)
        except Exception as exc:
            name = case.__name__.lstrip("_")
            exc.add_note(f"{framework.name} integration, case {name}: {CASE_NOTES[case]}")
            errors.append(exc)
    if errors:
        raise ExceptionGroup(f"the {framework.name} integration breaks the nuke-di contract", errors)


async def _run_case(case: _Case, framework: Framework, make_app: Any, run: Any) -> None:
    try:
        await case(framework, make_app, run)
    except SystemExit as exc:
        raise AssertionError(f"a SystemExit escaped the app, which a server cannot report: {exc!r}") from exc
