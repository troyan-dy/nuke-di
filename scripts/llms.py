import sys
from pathlib import Path
from typing import Final

from llms_pages import BLOB_URL, RAW_URL, README, ROOT, documentation, full_page, page_text, without_navigation
from llms_rules import (
    AGENTS_GUIDE,
    CONTEXT7_PATH,
    SKILL_PATH,
    agents_guide_text,
    canonical_rules,
    context7_text,
    llms_intro,
)

GUIDE: Final = (
    "clients",
    "container",
    "lifecycle",
    "recipes",
    "fastapi",
    "testing",
    "configuration",
    "errors",
    "agents",
    "development",
)

SOURCES: Final = (README, *(f"docs/guide/{page}.md" for page in GUIDE))
OPTIONAL: Final = (
    ("The whole documentation in one file", "llms-full.txt", "the README and the guide above, concatenated"),
    ("Agent Skill", SKILL_PATH, "the model, the recipes and what not to write, on one page"),
    ("Examples", "examples/README.md", "runnable applications, each with its output and tests"),
    ("Changelog", "CHANGELOG.md", ""),
)


def full(overrides: dict[str, str] | None = None) -> str:
    header = (
        "# nuke-di: the full documentation\n\n"
        "The README and every page of the guide, generated from the pages by scripts/llms.py.\n"
        f"Index: {RAW_URL}llms.txt\n"
    )
    pages = overrides or {}
    sections = []
    for source in SOURCES:
        text = pages.get(source)
        sections.append(f"<!-- Source: {BLOB_URL}{source} -->\n\n{full_page(source, text)}")
    return "\n".join([header, *sections])


def index(rules: list[str]) -> str:
    lines = without_navigation(README, page_text(README))
    summary = next(filter(None, lines[1:]))
    return "\n".join(
        [
            "# nuke-di",
            "",
            f"> {summary}",
            "",
            llms_intro(rules),
            "",
            "## Docs",
            "",
            *_docs(),
            "",
            "## Optional",
            "",
            *(_entry(*entry) for entry in OPTIONAL),
            "",
        ]
    )


def _docs() -> list[str]:
    descriptions = documentation()
    docs = [_entry("README", README, "the pitch, the Quick start, the principles and FastAPI example")]
    for source in SOURCES[1:]:
        title = page_text(source).splitlines()[0].removeprefix("# ")
        description = descriptions.get(Path(source).stem, "")
        docs.append(_entry(title, source, description))
    return docs


def _entry(title: str, path: str, description: str = "") -> str:
    link = f"- [{title}]({RAW_URL}{path})"
    return f"{link}: {description}" if description else link


def outputs() -> dict[str, str]:
    rules = canonical_rules()
    agents = agents_guide_text(rules)
    return {
        CONTEXT7_PATH: context7_text(rules),
        AGENTS_GUIDE: agents,
        "llms.txt": index(rules),
        "llms-full.txt": full({AGENTS_GUIDE: agents}),
    }


def _stale(generated: dict[str, str]) -> list[str]:
    stale = []
    for name, text in generated.items():
        path = ROOT / name
        if not path.is_file() or path.read_text(encoding="utf-8") != text:
            stale.append(name)
    return stale


def main(argv: list[str]) -> int:
    generated = outputs()
    if argv == ["--check"]:
        stale = _stale(generated)
        for name in stale:
            sys.stderr.write(f"error: {name} is out of date, run `python scripts/llms.py`\n")
        return 1 if stale else 0
    for name, text in generated.items():
        (ROOT / name).write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
