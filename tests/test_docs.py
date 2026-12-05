"""
Every link of the README and the guide pages of docs/guide/ lands on a file and a heading that exist.
"""

import re
import textwrap
from pathlib import Path
from typing import Final, NamedTuple

import pytest

ROOT = Path(__file__).resolve().parent.parent
BASE_URL = "https://github.com/troyan-dy/nuke-di/blob/master/"
RAW_URL = "https://raw.githubusercontent.com/troyan-dy/nuke-di/master/"
GUIDE = ROOT / "docs" / "guide"
PAGES = sorted(guide_page.stem for guide_page in GUIDE.glob("*.md"))
DOCUMENTS: Final = (None, *PAGES)


def path(page: str | None = None) -> str:
    return "README.md" if page is None else f"docs/guide/{page}.md"


def document(page: str | None = None) -> str:
    return (ROOT / path(page)).read_text(encoding="utf-8")


def split(text: str) -> tuple[str, list[str]]:
    """The prose outside code blocks and the code blocks themselves."""
    prose: list[str] = []
    blocks: list[str] = []
    current: list[str] | None = None
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            if current is None:
                current = [line]
            else:
                current.append(line)
                blocks.append("\n".join(current))
                current = None
        elif current is None:
            prose.append(line)
        else:
            current.append(line)
    assert current is None, "unclosed code block"
    return "\n".join(prose), blocks


class CodeBlock(NamedTuple):
    language: str
    body: str


def code_blocks(text: str) -> list[CodeBlock]:
    """Every fenced code block of a Markdown document, with its language tag and dedented body."""
    extracted = []
    for raw in split(text)[1]:
        lines = textwrap.dedent(raw).splitlines()
        language = lines[0].removeprefix("```").strip()
        body = "\n".join(lines[1:-1])
        extracted.append(CodeBlock(language, f"{body}\n" if body else ""))
    return extracted


def python_blocks(text: str) -> list[str]:
    """The Python code blocks of a Markdown document, without the fences."""
    return [block.body for block in code_blocks(text) if block.language == "python"]


def headings(prose: str) -> list[str]:
    found = re.findall(r"^#+ (.+)$", prose, flags=re.MULTILINE)
    return [heading for heading in found if heading != "nuke-di"]


def internal_links(prose: str) -> list[str]:
    return sorted(re.findall(r"\]\(#([^)]+)\)", prose))


def relative_links(prose: str) -> list[str]:
    return re.findall(r"\]\((?![a-z]+:|#)([^)\s]+)", prose)


def slug(heading: str) -> str:
    words = re.sub(r"[^\w\- ]", "", heading.strip().lower())
    return words.replace(" ", "-")


def explicit_anchor(heading: str) -> str | None:
    match = re.match(r'<a id="([^"]+)"></a>', heading)
    return match.group(1) if match else None


def anchors(text: str) -> list[str]:
    prose, _ = split(text)
    return [explicit_anchor(heading) or slug(heading) for heading in headings(prose)]


def landing(page: str | None, target: str) -> tuple[Path, str]:
    """The file a relative link of `page` lands on, and the anchor it names there ("" for none)."""
    holder = ROOT / path(page)
    filename, _, anchor = target.partition("#")
    return (holder.parent / filename).resolve(), anchor


def test_guide_exists() -> None:
    assert "clients" in PAGES
    assert "testing" in PAGES


@pytest.mark.parametrize("page", PAGES)
def test_guide_page_header(page: str) -> None:
    lines = document(page).splitlines()

    assert lines[0].startswith("# ")
    assert lines[1:4] == ["", "← [Documentation](../../README.md#documentation)", ""]


@pytest.mark.parametrize("page", DOCUMENTS)
def test_internal_links_resolve(page: str | None) -> None:
    prose, _ = split(document(page))
    known = set(anchors(document(page)))

    assert set(internal_links(prose)) - known == set()


@pytest.mark.parametrize("page", DOCUMENTS)
def test_relative_links_point_to_existing_files(page: str | None) -> None:
    prose, _ = split(document(page))
    targets = relative_links(prose)

    assert targets
    for target in targets:
        resolved, anchor = landing(page, target)
        assert resolved.is_file(), target
        if anchor and resolved.suffix == ".md":
            assert anchor in anchors(resolved.read_text(encoding="utf-8")), target


def test_readme_links_into_the_repository_are_absolute() -> None:
    prose, _ = split(document())
    bases = "|".join(map(re.escape, (BASE_URL, RAW_URL)))
    targets = re.findall(rf"\]\((?:{bases})([^)#\s]+)", prose)

    assert any(target.startswith("docs/guide/") for target in targets)
    for target in targets:
        assert (ROOT / target).is_file(), target
    into_docs = [link for link in relative_links(prose) if link.startswith("docs/")]
    assert not into_docs
