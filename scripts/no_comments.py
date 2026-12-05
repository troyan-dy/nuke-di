"""
Flake8 local plugin (`NC001`) that forbids non-directive `#` comments in Python files.

Configured in `setup.cfg` under `[flake8:local-plugins]` (`NC = no_comments:NoCommentsPlugin`).
Allows only explicit tool directives (`# noqa`, `# flake8: noqa`, `# ruff: noqa`, `# type: ignore`,
`# mypy:`, `# pyright:`, `# pragma:`, `# fmt:`), a line-1 shebang (`#!`), and a PEP 263 encoding
cookie on line 1 or 2 before any code tokens.
"""

import ast
import re
import tokenize
from collections.abc import Iterator, Sequence
from typing import Any, Final, TypeAlias

_PluginError: TypeAlias = tuple[int, int, str, type[Any]]

_ERROR_CODE: Final = "NC001"
_MESSAGE: Final = (
    "Forbidden code comment: if code is non-obvious, encode the invariant in structure, "
    "naming, types, or tests instead of a comment"
)
_ENCODING_MAX_LINE: Final = 2
_NON_CODE_TOKENS: Final = frozenset(
    (
        tokenize.COMMENT,
        tokenize.NL,
        tokenize.NEWLINE,
        tokenize.ENDMARKER,
        tokenize.ENCODING,
    )
)
_ENCODING_COOKIE: Final = re.compile(
    r"^#(?:\s*(?:-\*-\s*)?(?:en)?coding[:=][ \t]*[-\w.]+(?:\s*-\*-)?\s*"
    r"|\s*vim:\s*set\s+fileencoding=[-\w.]+(?:\s*:)?\s*)$"
)
_PYRIGHT_ITEM: Final = r"(?:strict|basic|standard|report[A-Za-z]+=\w+)"
_MYPY_BOOL_FLAG: Final = (
    r"(?:ignore-errors|ignore-missing-imports|strict|strict-equality|strict-optional|no-strict-optional|"
    r"check-untyped-defs|(?:allow|disallow|warn|no-warn|show|hide|implicit|no-implicit)-[a-z0-9-]+)"
)
_MYPY_ITEM: Final = rf"(?:[a-z][a-z0-9_-]*\s*=\s*[\w.,\"'-]+|{_MYPY_BOOL_FLAG})"
_DIRECTIVE_PATTERNS: Final = (
    re.compile(r"^noqa(?:\s*:\s*[A-Za-z0-9_]+(?:\s*,\s*[A-Za-z0-9_]+)*)?$", re.IGNORECASE),
    re.compile(r"^(?:flake8|ruff):\s*noqa(?:\s*:\s*[A-Za-z0-9_]+(?:\s*,\s*[A-Za-z0-9_]+)*)?$", re.IGNORECASE),
    re.compile(r"^type:\s*ignore(?:\[[A-Za-z0-9_-]+(?:\s*,\s*[A-Za-z0-9_-]+)*\])?$", re.IGNORECASE),
    re.compile(
        rf"^pyright:\s*(?:ignore(?:\s*\[[A-Za-z0-9_-]+(?:\s*,\s*[A-Za-z0-9_-]+)*\])?"
        rf"|{_PYRIGHT_ITEM}(?:\s*,\s*{_PYRIGHT_ITEM})*)$",
        re.IGNORECASE,
    ),
    re.compile(rf"^mypy:\s*{_MYPY_ITEM}(?:\s*,\s*{_MYPY_ITEM})*$", re.IGNORECASE),
    re.compile(r"^pragma:\s*no\s+(?:cover|branch)$", re.IGNORECASE),
    re.compile(r"^fmt:\s*(?:off|on|skip)$", re.IGNORECASE),
)


def is_allowed_comment(
    comment: str,
    line: int = 1,
    column: int = 0,
    *,
    allow_encoding: bool = False,
) -> bool:
    """Return True when `comment` is a shebang, valid PEP 263 cookie, or pure tool directive."""
    if line == 1 and column == 0 and comment.startswith("#!"):
        return True
    if allow_encoding and line <= _ENCODING_MAX_LINE and _ENCODING_COOKIE.fullmatch(comment) is not None:
        return True
    for raw_segment in comment[1:].split("#"):
        segment = raw_segment.strip()
        if not segment:
            return False
        if not any(pattern.fullmatch(segment) for pattern in _DIRECTIVE_PATTERNS):
            return False
    return True


class NoCommentsPlugin:
    """Flake8 AST/token plugin reporting `NC001` on any non-directive `#` comment."""

    name = "no-comments"
    version = "1.0.0"

    def __init__(self, tree: ast.AST, file_tokens: Sequence[tokenize.TokenInfo]) -> None:
        self._tree = tree
        self._tokens = file_tokens

    def run(self) -> Iterator[_PluginError]:
        code_seen = False
        for token in self._tokens:
            if token.type == tokenize.COMMENT:
                line, column = token.start
                if not is_allowed_comment(token.string, line, column, allow_encoding=not code_seen):
                    yield (line, column, f"{_ERROR_CODE} {_MESSAGE}", NoCommentsPlugin)
            elif token.type not in _NON_CODE_TOKENS:
                code_seen = True
