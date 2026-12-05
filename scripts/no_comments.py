import ast
import operator
import tokenize
from collections.abc import Iterator, Sequence
from typing import Any, Final, TypeAlias

_PluginError: TypeAlias = tuple[int, int, str, type[Any]]
_ERROR_CODE: Final = "NC001"
_COMMENT_MESSAGE: Final = (
    "Forbidden comment or inline directive: encode invariants in structure, naming, types, or tests "
    "instead of comments or linter suppressions"
)
_DOCSTRING_MESSAGE: Final = (
    "Forbidden docstring: encode invariants in structure, naming, types, or tests instead of a docstring"
)
_DOCSTRING_OWNERS: Final = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)


def _is_string_expr(statement: ast.stmt) -> bool:
    if not isinstance(statement, ast.Expr):
        return False
    return isinstance(statement.value, ast.Constant) and isinstance(statement.value.value, str)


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
        for token in self._tokens:
            if token.type == tokenize.COMMENT:
                line, column = token.start
                yield (line, column, f"{_ERROR_CODE} {_COMMENT_MESSAGE}", NoCommentsPlugin)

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
