import ast
import io
import subprocess
import sys
import tokenize
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "no_comments.py"


def load_plugin() -> type[Any]:
    spec = spec_from_file_location("no_comments_under_test", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    plugin_class: type[Any] = module.NoCommentsPlugin
    return plugin_class


PLUGIN_CLASS = load_plugin()


def run_plugin(source: str) -> list[tuple[int, int, str]]:
    tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))
    plugin = PLUGIN_CLASS(ast.parse(source), tokens)
    return [(line, col, message) for line, col, message, _ in plugin.run()]


def run_flake8(*targets: Path) -> subprocess.CompletedProcess[str]:
    pytest.importorskip("flake8")
    return subprocess.run(
        [sys.executable, "-m", "flake8", "--select=NC,E902,E999", *map(str, targets)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


def run_ruff(*targets: Path) -> subprocess.CompletedProcess[str]:
    pytest.importorskip("ruff")
    return subprocess.run(
        [sys.executable, "-m", "ruff", "check", "--ignore-noqa", "--no-cache", *map(str, targets)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


@pytest.mark.parametrize(
    "line",
    [
        "# explain why",
        "#",
        "#! /usr/bin/env python3",
        "# coding: utf-8",
        "# -*- coding: utf-8 -*-",
        "# vim: set fileencoding=utf-8 :",
        "value = 1  # inline comment",
        "value = 1  # noqa",
        "value = 1  # noqa: WPS432",
        "value = 1  # noqa: NC001",
        "# flake8: noqa",
        "# ruff: noqa: S101",
        "value = 1  # type: ignore",
        "value = 1  # type: ignore[arg-type]",
        "value = 1  # pyright: ignore[reportGeneralTypeIssues]",
        "# mypy: ignore-errors",
        "value = 1  # pragma: no cover",
        "value = 1  # fmt: skip",
    ],
)
def test_plugin_rejects_every_comment_and_inline_directive(line: str) -> None:
    errors = run_plugin(f"{line}\n")

    assert len(errors) == 1
    assert errors[0][0] == 1
    assert errors[0][2].startswith("NC001 ")


def test_plugin_ignores_hashes_inside_strings() -> None:
    source = 'URL = "https://example.com#section"\nTEMPLATE = f"{URL}#top"\nMULTILINE = """\n# not a comment\n"""\n'

    assert run_plugin(source) == []


@pytest.mark.parametrize(
    ("source", "expected_line"),
    [
        ('"""Module docstring."""\nVALUE = 1\n', 1),
        ('class Service:\n    """Class docstring."""\n\n    value = 1\n', 2),
        ('def greet() -> str:\n    """Function docstring."""\n    return "hi"\n', 2),
        ('async def fetch() -> str:\n    """Async docstring."""\n    return "ok"\n', 2),
        ('class Service:\n    value: int = 1\n    """Attribute docstring."""\n', 3),
        ('class Outer:\n    def method(self) -> None:\n        """Nested docstring."""\n        ...\n', 3),
        (
            "def check(flag: bool) -> int:\n"
            "    if flag:\n"
            '        """Nested in if."""\n'
            "        return 1\n"
            "    return 0\n",
            3,
        ),
        (
            "def check(value: int) -> int:\n"
            "    match value:\n"
            "        case 1:\n"
            '            "Nested in case."\n'
            "            return 1\n"
            "    return 0\n",
            4,
        ),
        (
            "def check(limit: int) -> int:\n"
            "    if limit > 0:\n"
            '        f"Explain {limit}."\n'
            "        return limit\n"
            "    return 0\n",
            3,
        ),
        ('def check(value: int) -> int:\n    f"Top-level f-string {value}."\n    return value\n', 2),
    ],
)
def test_plugin_rejects_docstrings(source: str, expected_line: int) -> None:
    errors = run_plugin(source)

    assert len(errors) == 1
    assert errors[0][0] == expected_line
    assert errors[0][2].startswith("NC001 Forbidden docstring:")


def test_plugin_allows_string_expressions_that_are_not_docstrings() -> None:
    source = 'MESSAGE = "hello"\ndef greet() -> str:\n    return "hello"\n'

    assert run_plugin(source) == []


def test_plugin_sorts_comment_and_docstring_errors_by_position() -> None:
    source = '"""Module doc."""\nVALUE = 1  # trailing\ndef run() -> None:\n    """Func doc."""\n    ...\n'
    lines = [line for line, _, _ in run_plugin(source)]

    assert lines == [1, 2, 4]


@pytest.mark.parametrize(
    "source",
    [
        "# explain why  # noqa: NC001\nVALUE = 1\n",
        "VALUE = 1  # noqa\n",
        "VALUE = 1  # noqa: WPS432\n",
        "# flake8: noqa\n# explain why\nVALUE = 1\n",
        "VALUE = 1  # type: ignore[assignment]\n",
        "VALUE = 1  # pragma: no cover\n",
        '"""Docstring."""  # noqa: NC001\nVALUE = 1\n',
    ],
)
def test_flake8_disable_noqa_blocks_every_suppression(tmp_path: Path, source: str) -> None:
    target = tmp_path / "suppressed.py"
    target.write_text(source, encoding="utf-8")

    completed = run_flake8(target)

    assert completed.returncode == 1
    assert "NC001" in completed.stdout


def test_flake8_accepts_clean_file(tmp_path: Path) -> None:
    target = tmp_path / "clean.py"
    target.write_text('MARKER = "# hash in string"\nLIMIT = 42\n', encoding="utf-8")

    completed = run_flake8(target)

    assert completed.returncode == 0, completed.stdout + completed.stderr


def test_ruff_ignore_noqa_blocks_noqa_suppression(tmp_path: Path) -> None:
    target = tmp_path / "unused.py"
    target.write_text("import os  # noqa: F401\n", encoding="utf-8")

    completed = run_ruff(target)

    assert completed.returncode == 1
    assert "F401" in completed.stdout


def test_flake8_reports_nc001_in_pyi_stub_directory(tmp_path: Path) -> None:
    stub = tmp_path / "sample.pyi"
    stub.write_text("# mypy: ignore-errors\ndef greet(name: str) -> str: ...\n", encoding="utf-8")

    completed = run_flake8(tmp_path)

    assert completed.returncode == 1
    assert "NC001" in completed.stdout


def test_flake8_reports_e902_on_missing_file(tmp_path: Path) -> None:
    missing = tmp_path / "does_not_exist.py"

    completed = run_flake8(missing)

    assert completed.returncode == 1
    assert "E902" in completed.stdout
