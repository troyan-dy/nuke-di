from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import ModuleType

import pytest


def load() -> ModuleType:
    path = Path(__file__).resolve().parent.parent / "scripts" / "no_comments.py"
    spec = spec_from_file_location("no_comments_script", path)
    assert spec is not None and spec.loader is not None
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


no_comments = load()


@pytest.mark.parametrize(
    ("comment", "line", "column"),
    [
        ("#!/usr/bin/env python3", 1, 0),
        ("# -*- coding: utf-8 -*-", 1, 0),
        ("# coding=utf-8", 2, 0),
        ("# noqa", 10, 4),
        ("# noqa: WPS404", 10, 4),
        ("# noqa: B008, WPS404", 10, 4),
        ("# ruff: noqa: E501", 1, 0),
        ("# type: ignore", 10, 4),
        ("# type: ignore[attr-defined]", 10, 4),
        ("# type: ignore[attr-defined, unused-ignore]", 10, 4),
        ("# pyright: ignore[reportArgumentType]", 10, 4),
        ("# pyright: strict", 1, 0),
        ("# pragma: no cover", 10, 4),
        ("# pragma: no branch", 10, 4),
        ("# fmt: off", 10, 0),
        ("# fmt: on", 12, 0),
        ("# fmt: skip", 10, 4),
        ("# type: ignore[name-defined]  # noqa: F821", 10, 4),
        ("# type: ignore[type-var]  # pyright: ignore[reportArgumentType]", 10, 4),
    ],
)
def test_allowed_directives(comment: str, line: int, column: int) -> None:
    assert no_comments.is_allowed_comment(comment, line=line, column=column)


@pytest.mark.parametrize(
    ("comment", "line", "column"),
    [
        ("#", 10, 0),
        ("# explain why this works", 10, 0),
        ("#!/usr/bin/env python3", 2, 0),
        ("#!/usr/bin/env python3", 1, 4),
        ("# coding: utf-8", 3, 0),
        ("# noqa: WPS404 - FastMCP reads defaults", 10, 4),
        ("# pragma: no cover - exercised by CI", 10, 4),
        ("# type: ignore[nuke-di]  # prose after directive", 10, 4),
        ("# type: not a directive", 10, 4),
        ("# pragma: unknown", 10, 4),
        ("# fmt: something", 10, 4),
        ("# noqa: WPS404  #", 10, 4),
    ],
)
def test_disallowed_comments(comment: str, line: int, column: int) -> None:
    assert not no_comments.is_allowed_comment(comment, line=line, column=column)


def test_strings_and_docstrings_with_hashes_are_allowed(tmp_path: Path) -> None:
    sample = tmp_path / "sample.py"
    sample.write_text(
        '"""# not a comment in docstring."""\nMARKER = "# not a comment in string"\nVALUE = 1  # noqa: WPS432\n',
        encoding="utf-8",
    )

    assert no_comments.check_file(sample, root=tmp_path) == []


def test_reports_path_line_and_comment(tmp_path: Path) -> None:
    nested = tmp_path / "pkg"
    nested.mkdir()
    target = nested / "bad.py"
    target.write_text(
        "first = 1\n# section banner\nsecond = 2  # inline prose\nthird = 3  # pragma: no cover\n",
        encoding="utf-8",
    )

    violations = no_comments.check_file(target, root=tmp_path)

    assert violations == [
        no_comments.Violation("pkg/bad.py", 2, "# section banner"),
        no_comments.Violation("pkg/bad.py", 3, "# inline prose"),
    ]


def test_skips_excluded_directories(tmp_path: Path) -> None:
    ignored = tmp_path / ".venv" / "lib.py"
    ignored.parent.mkdir()
    ignored.write_text("# comment inside venv\n", encoding="utf-8")
    checked = tmp_path / "app.py"
    checked.write_text("value = 1\n", encoding="utf-8")

    assert no_comments.check_paths([tmp_path], root=tmp_path) == []


def test_cli_exits_nonzero_and_explains_why(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    target = tmp_path / "module.py"
    target.write_text("x = 1  # why\n", encoding="utf-8")

    code = no_comments.main([str(target)])
    captured = capsys.readouterr()

    assert code == 1
    assert f"{target.as_posix()}:1: forbidden comment: # why" in captured.err
    assert "make the invariant explicit through structure, naming, types, or tests" in captured.err


def test_cli_exits_zero_on_clean_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    target = tmp_path / "clean.py"
    target.write_text("x = 1\n", encoding="utf-8")

    code = no_comments.main([str(target)])
    captured = capsys.readouterr()

    assert code == 0
    assert captured.err == ""


def test_cli_exits_two_on_missing_path(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    missing = tmp_path / "missing.py"

    code = no_comments.main([str(missing)])
    captured = capsys.readouterr()

    assert code == 2
    assert "path does not exist" in captured.err


def test_malformed_python_file_reports_violation(tmp_path: Path) -> None:
    broken = tmp_path / "broken.py"
    broken.write_text('unterminated = "hello\n', encoding="utf-8")

    violations = no_comments.check_file(broken, root=tmp_path)

    assert len(violations) == 1
    assert violations[0].path == "broken.py"
    assert "tokenization failed" in violations[0].comment
