import ast
import operator
import re
import tokenize
from collections.abc import Iterator, Sequence
from typing import Any, Final, TypeAlias

_PluginError: TypeAlias = tuple[int, int, str, type[Any]]
_ERROR_CODE: Final = "NC001"
_COMMENT_MESSAGE: Final = (
    "Forbidden code comment: if code is non-obvious, encode the invariant in structure, "
    "naming, types, or tests instead of a comment"
)
_DOCSTRING_MESSAGE: Final = (
    "Forbidden docstring: if code is non-obvious, encode the invariant in structure, "
    "naming, types, or tests instead of a docstring"
)
_ENCODING_MAX_LINE: Final = 2
_DOCSTRING_OWNERS: Final = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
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


def _is_string_expr(statement: ast.stmt) -> bool:
    if not isinstance(statement, ast.Expr):
        return False
    return isinstance(statement.value, ast.Constant) and isinstance(statement.value.value, str)


def is_allowed_comment(
    comment: str,
    line: int = 1,
    column: int = 0,
    *,
    allow_encoding: bool = False,
) -> bool:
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
    name = "no-comments"
    version = "1.0.0"

    def __init__(self, tree: ast.AST, file_tokens: Sequence[tokenize.TokenInfo]) -> None:
        self._tree = tree
        self._tokens = file_tokens

    def run(self) -> Iterator[_PluginError]:
        errors = [*self._comment_errors(), *self._docstring_errors()]
        yield from sorted(errors, key=operator.itemgetter(0, 1))

    def _comment_errors(self) -> Iterator[_PluginError]:
        code_seen = False
        for token in self._tokens:
            if token.type == tokenize.COMMENT:
                line, column = token.start
                if not is_allowed_comment(token.string, line, column, allow_encoding=not code_seen):
                    yield (line, column, f"{_ERROR_CODE} {_COMMENT_MESSAGE}", NoCommentsPlugin)
            elif token.type not in _NON_CODE_TOKENS:
                code_seen = True

    def _docstring_errors(self) -> Iterator[_PluginError]:
        for node in ast.walk(self._tree):
            if not isinstance(node, _DOCSTRING_OWNERS):
                continue
            for statement in node.body:
                if _is_string_expr(statement):
                    yield (
                        statement.lineno,
                        statement.col_offset,
                        f"{_ERROR_CODE} {_DOCSTRING_MESSAGE}",
                        NoCommentsPlugin,
                    )
