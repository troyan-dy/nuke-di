import ast
import io
import subprocess
import sys
import tokenize
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import ModuleType
from typing import TypeAlias

import pytest

ROOT = Path(__file__).resolve().parent.parent
SETUP_CFG = ROOT / "setup.cfg"
Violation: TypeAlias = tuple[int, int, str]


def load() -> ModuleType:
    path = ROOT / "scripts" / "no_comments.py"
    spec = spec_from_file_location("no_comments_script", path)
    assert spec is not None and spec.loader is not None
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


no_comments = load()


def run_plugin(source: str) -> list[Violation]:
    tree = ast.parse(source)
    tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))
    raw = no_comments.NoCommentsPlugin(tree, tokens).run()
    return [error[:3] for error in raw]


def positions(errors: list[Violation]) -> list[tuple[int, int]]:
    return [error[:2] for error in errors]


def run_flake8(target: Path, *extra_args: str) -> subprocess.CompletedProcess[str]:
    pytest.importorskip("flake8")
    return subprocess.run(  # noqa: S603
        [sys.executable, "-m", "flake8", f"--config={SETUP_CFG}", *extra_args, str(target)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


@pytest.mark.parametrize(
    ("comment", "line", "column", "allow_encoding"),
    [
        ("#!/usr/bin/env python3", 1, 0, True),
        ("# -*- coding: utf-8 -*-", 1, 0, True),
        ("# coding=utf-8", 2, 0, True),
        ("# vim: set fileencoding=utf-8 :", 1, 0, True),
        ("# vim: set fileencoding=utf-8", 1, 0, True),
        ("# noqa", 10, 4, False),
        ("# noqa: WPS404", 10, 4, False),
        ("# noqa: B008, WPS404", 10, 4, False),
        ("# flake8: noqa", 1, 0, False),
        ("# flake8: noqa: WPS412", 1, 0, False),
        ("# ruff: noqa: E501", 1, 0, False),
        ("# type: ignore", 10, 4, False),
        ("# type: ignore[attr-defined]", 10, 4, False),
        ("# type: ignore[attr-defined, unused-ignore]", 10, 4, False),
        ("# mypy: ignore-errors", 1, 0, False),
        ('# mypy: disable-error-code="attr-defined"', 1, 0, False),
        ("# mypy: warn-unused-ignores=false, strict-optional=true", 1, 0, False),
        ("# pyright: ignore[reportArgumentType]", 10, 4, False),
        ("# pyright: ignore [reportPrivateUsage]", 10, 4, False),
        ("# pyright: strict", 1, 0, False),
        ("# pyright: reportPrivateUsage=false, strict", 1, 0, False),
        ("# pragma: no cover", 10, 4, False),
        ("# pragma: no branch", 10, 4, False),
        ("# fmt: off", 10, 0, False),
        ("# fmt: on", 12, 0, False),
        ("# fmt: skip", 10, 4, False),
        ("# type: ignore[name-defined]  # noqa: F821", 10, 4, False),
        ("# type: ignore[type-var]  # pyright: ignore[reportArgumentType]", 10, 4, False),
    ],
)
def test_allowed_directives(comment: str, line: int, column: int, allow_encoding: bool) -> None:
    assert no_comments.is_allowed_comment(comment, line, column, allow_encoding=allow_encoding)


@pytest.mark.parametrize(
    ("comment", "line", "column", "allow_encoding"),
    [
        ("#", 10, 0, False),
        ("# explain why this works", 10, 0, False),
        ("#!/usr/bin/env python3", 2, 0, True),
        ("#!/usr/bin/env python3", 1, 4, True),
        ("# coding: utf-8", 3, 0, True),
        ("# coding: utf-8", 1, 7, False),
        ("# coding: utf-8 and this explains why", 1, 0, True),
        ("# avoid hardcoding: values", 1, 0, True),
        ("# noqa: WPS404 - FastMCP reads defaults", 10, 4, False),
        ("# pragma: no cover - exercised by CI", 10, 4, False),
        ("# type: ignore[nuke-di]  # prose after directive", 10, 4, False),
        ("# type: not a directive", 10, 4, False),
        ("# mypy: this is prose", 1, 0, False),
        ("# mypy: todo, later", 1, 0, False),
        ("# pragma: unknown", 10, 4, False),
        ("# fmt: something", 10, 4, False),
        ("# noqa: WPS404  #", 10, 4, False),
    ],
)
def test_disallowed_comments(comment: str, line: int, column: int, allow_encoding: bool) -> None:
    assert not no_comments.is_allowed_comment(comment, line, column, allow_encoding=allow_encoding)


def test_strings_with_hashes_and_ellipsis_bodies_are_allowed() -> None:
    source = (
        'MARKER = "# not a comment in string"\nLIMIT = 1  # noqa: WPS432\nclass Empty: ...\ndef noop() -> None: ...\n'
    )

    assert run_plugin(source) == []


def test_docstrings_are_forbidden() -> None:
    source = (
        '"""module doc"""\n'
        "class Sample:\n"
        '    """class doc"""\n'
        "    limit: int = 1\n"
        '    """attr doc"""\n'
        "    def run(self) -> None:\n"
        '        """method doc"""\n'
        "async def serve() -> None:\n"
        '    """async doc"""\n'
    )

    violations = run_plugin(source)
    found = positions(violations)

    assert found == [
        (1, 0),
        (3, 4),
        (5, 4),
        (7, 8),
        (9, 4),
    ]
    for _, _, message in violations:
        assert message.startswith("NC001 Forbidden docstring:")
        assert "encode the invariant in structure, naming, types, or tests" in message


def test_encoding_cookie_allowed_only_before_code() -> None:
    assert run_plugin("#!/usr/bin/env python3\n# -*- coding: utf-8 -*-\nvalue = 1\n") == []
    assert run_plugin("\n# coding: latin-1\nvalue = 1\n") == []

    inline = run_plugin("value = 1  # coding: utf-8\n")
    after_code = run_plugin("from __future__ import annotations\n# coding: utf-8\n")

    assert positions(inline) == [(1, 11)]
    assert positions(after_code) == [(2, 0)]


def test_reports_line_column_and_explanation() -> None:
    source = "first = 1\n# section banner\nsecond = 2  # inline prose\nthird = 3  # pragma: no cover\n"

    violations = run_plugin(source)

    assert positions(violations) == [(2, 0), (3, 12)]
    for _, _, message in violations:
        assert message.startswith("NC001 ")
        assert "encode the invariant in structure, naming, types, or tests" in message


def test_flake8_reports_nc001_on_forbidden_comment(tmp_path: Path) -> None:
    target = tmp_path / "forbidden.py"
    target.write_text("value = 1\n# explain why\n", encoding="utf-8")

    completed = run_flake8(target)

    assert completed.returncode == 1
    assert "NC001" in completed.stdout
    assert "2:1" in completed.stdout
    assert "encode the invariant in structure, naming, types, or tests" in completed.stdout


def test_flake8_reports_nc001_on_directive_with_trailing_prose(tmp_path: Path) -> None:
    target = tmp_path / "trailing.py"
    target.write_text("value = 42  # noqa: WPS432 - magic number\n", encoding="utf-8")

    completed = run_flake8(target)

    assert completed.returncode == 1
    assert "NC001" in completed.stdout


def test_flake8_accepts_clean_file_with_directives(tmp_path: Path) -> None:
    target = tmp_path / "clean.py"
    target.write_text(
        'MARKER = "# hash in string"\nLIMIT = 42  # noqa: WPS432\n',
        encoding="utf-8",
    )

    completed = run_flake8(target)

    assert completed.returncode == 0, completed.stdout + completed.stderr


def test_flake8_reports_nc001_on_docstring(tmp_path: Path) -> None:
    target = tmp_path / "doc.py"
    target.write_text('def greet() -> str:\n    """Return greeting."""\n    return "hi"\n', encoding="utf-8")

    completed = run_flake8(target)

    assert completed.returncode == 1
    assert "NC001" in completed.stdout
    assert "2:5" in completed.stdout


def run_ruff(target: Path) -> subprocess.CompletedProcess[str]:
    pytest.importorskip("ruff")
    return subprocess.run(  # noqa: S603
        [sys.executable, "-m", "ruff", "check", "--no-cache", str(target)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


def test_single_pass_lint_blocks_noqa_bypasses(tmp_path: Path) -> None:
    bare_noqa = tmp_path / "bare.py"
    bare_noqa.write_text("LIMIT = 1  # noqa  # explain why\n", encoding="utf-8")
    file_noqa = tmp_path / "whole.py"
    file_noqa.write_text("# flake8: noqa\n# explain why\nLIMIT = 1\n", encoding="utf-8")
    nc_noqa = tmp_path / "nc.py"
    nc_noqa.write_text("# explain why  # noqa: NC001\nLIMIT = 1\n", encoding="utf-8")

    assert run_flake8(bare_noqa).returncode == 1
    assert "PGH004" in run_ruff(file_noqa).stdout
    assert "RUF102" in run_ruff(nc_noqa).stdout


def test_flake8_reports_e902_on_missing_file(tmp_path: Path) -> None:
    missing = tmp_path / "missing.py"

    completed = run_flake8(missing)

    assert completed.returncode == 1
    assert "E902" in completed.stdout
