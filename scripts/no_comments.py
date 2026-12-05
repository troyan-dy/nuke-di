"""
Project linter that rejects non-directive `#` comments in Python files.

    python scripts/no_comments.py [PATH ...]

Parses Python sources with the standard-library `tokenize` module and allows only explicit tool
directives (`# noqa`, `# ruff: noqa`, `# type: ignore`, `# pyright:`, `# pragma:`, `# fmt:`),
a line-1 shebang (`#!`), and a PEP 263 encoding cookie on line 1 or 2.

Only the standard library: CI runs it in the lint job.
"""

import io
import re
import sys
import tokenize
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Final, NamedTuple

ROOT: Final = Path(__file__).resolve().parent.parent
EXCLUDED_DIRS: Final = frozenset(
    (
        ".claude",
        ".git",
        ".mypy_cache",
        ".pytest_cache",
        ".ruff_cache",
        ".venv",
        "__pycache__",
        "build",
        "dist",
        "htmlcov",
    )
)
_ENCODING_MAX_LINE: Final = 2
_ENCODING_COOKIE: Final = re.compile(r"^#.*?coding[:=][ \t]*[-\w.]+")
_DIRECTIVE_PATTERNS: Final = (
    re.compile(r"^noqa(?:\s*:\s*[A-Za-z0-9_]+(?:\s*,\s*[A-Za-z0-9_]+)*)?$", re.IGNORECASE),
    re.compile(r"^ruff:\s*noqa(?:\s*:\s*[A-Za-z0-9_]+(?:\s*,\s*[A-Za-z0-9_]+)*)?$", re.IGNORECASE),
    re.compile(r"^type:\s*ignore(?:\[[A-Za-z0-9_-]+(?:\s*,\s*[A-Za-z0-9_-]+)*\])?$", re.IGNORECASE),
    re.compile(
        r"^pyright:\s*(?:ignore(?:\[[A-Za-z0-9_-]+(?:\s*,\s*[A-Za-z0-9_-]+)*\])?"
        r"|(?:strict|basic|standard|report[A-Za-z]+=\w+)(?:\s*,\s*report[A-Za-z]+=\w+)*)$",
        re.IGNORECASE,
    ),
    re.compile(r"^pragma:\s*no\s+(?:cover|branch)$", re.IGNORECASE),
    re.compile(r"^fmt:\s*(?:off|on|skip)$", re.IGNORECASE),
)
EXPLANATION: Final = (
    "Code comments are forbidden in this repository: if a piece of code is non-obvious, make the invariant "
    "explicit through structure, naming, types, or tests rather than explaining it with a comment. "
    "Only explicit tool directives are allowed (# noqa, # type: ignore, # pyright:, # pragma:, # fmt:)."
)


class Violation(NamedTuple):
    path: str
    line: int
    comment: str


def is_allowed_comment(comment: str, line: int = 1, column: int = 0) -> bool:
    """Return True when `comment` is a shebang, PEP 263 cookie, or pure tool directive."""
    if line == 1 and column == 0 and comment.startswith("#!"):
        return True
    if line <= _ENCODING_MAX_LINE and _ENCODING_COOKIE.match(comment) is not None:
        return True
    for raw_segment in comment[1:].split("#"):
        segment = raw_segment.strip()
        if not segment:
            return False
        if not any(pattern.fullmatch(segment) for pattern in _DIRECTIVE_PATTERNS):
            return False
    return True


def _relative_label(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def check_file(path: Path, *, root: Path = ROOT) -> list[Violation]:
    """Scan one Python file and return a `Violation` for every disallowed `#` comment."""
    label = _relative_label(path, root)
    try:
        tokens = list(tokenize.tokenize(io.BytesIO(path.read_bytes()).readline))
    except (tokenize.TokenError, SyntaxError, UnicodeDecodeError) as exc:
        return [Violation(label, 1, f"<tokenization failed: {exc}>")]
    comments = (token for token in tokens if token.type == tokenize.COMMENT)
    return [
        Violation(label, token.start[0], token.string)
        for token in comments
        if not is_allowed_comment(token.string, *token.start)
    ]


def iter_python_files(paths: Iterable[Path]) -> Iterator[Path]:
    """Yield sorted `.py` files from `paths`, pruning excluded build, cache, and environment directories."""
    for target in paths:
        if target.is_file() and target.suffix == ".py":
            yield target
        elif target.is_dir():
            yield from (
                candidate
                for candidate in sorted(target.rglob("*.py"))
                if EXCLUDED_DIRS.isdisjoint(candidate.relative_to(target).parts)
            )


def check_paths(paths: Iterable[Path], *, root: Path = ROOT) -> list[Violation]:
    """Scan all Python files under `paths` and return every violation in deterministic order."""
    return [violation for path in iter_python_files(paths) for violation in check_file(path, root=root)]


def main(argv: list[str]) -> int:  # pragma: no cover
    targets = [Path(arg) for arg in argv] if argv else [ROOT]
    missing = [target for target in targets if not target.exists()]
    if missing:
        for target in missing:
            sys.stderr.write(f"error: path does not exist: {target}\n")
        return 2

    violations = check_paths(targets)
    if not violations:
        return 0
    for violation in violations:
        sys.stderr.write(f"{violation.path}:{violation.line}: forbidden comment: {violation.comment}\n")
    sys.stderr.write(f"\n{EXPLANATION}\n")
    return 1


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main(sys.argv[1:]))
