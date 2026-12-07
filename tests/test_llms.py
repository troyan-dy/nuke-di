import json
import re
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import ModuleType

import pytest

from tests.sequences import single
from tests.test_docs import anchors, split

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
SKILL = ROOT / "skills" / "nuke-di" / "SKILL.md"


@contextmanager
def importable(directory: Path) -> Iterator[None]:
    sys.path.insert(0, str(directory))
    try:
        yield
    finally:
        sys.path.remove(str(directory))


def load() -> ModuleType:
    spec = spec_from_file_location("llms_script", SCRIPTS / "llms.py")
    assert spec is not None and spec.loader is not None
    module = module_from_spec(spec)
    with importable(SCRIPTS):
        spec.loader.exec_module(module)
    return module


llms = load()
BLOB_URL, RAW_URL = llms.BLOB_URL, llms.RAW_URL


@pytest.mark.parametrize("name", ["llms.txt", "llms-full.txt", "context7.json", "docs/guide/agents.md"])
def test_generated_files_are_up_to_date(name: str) -> None:
    generated = llms.outputs()[name]
    assert (ROOT / name).read_text(encoding="utf-8") == generated, (
        f"{name} is out of date: run `uv run python scripts/llms.py`"
    )


def test_every_guide_page_is_in_the_full_text() -> None:
    pages = (ROOT / "docs" / "guide").glob("*.md")
    assert sorted(llms.GUIDE) == sorted(path.stem for path in pages)


def repository_files(text: str) -> list[tuple[str, str]]:
    prefixes = f"{re.escape(BLOB_URL)}|{re.escape(RAW_URL)}"
    found = re.findall(rf"(?:{prefixes})([^)#\s>`,]+)(?:#([^)\s>`,]+))?", text)
    return [(path, anchor) for path, anchor in found]


@pytest.mark.parametrize("path", ["llms.txt", "llms-full.txt", "skills/nuke-di/SKILL.md"])
def test_links_land_on_files_and_headings(path: str) -> None:
    prose, _ = split((ROOT / path).read_text(encoding="utf-8"))
    targets = repository_files(prose)

    assert targets
    for target, anchor in targets:
        assert (ROOT / target).is_file(), target
        if anchor and target.endswith(".md"):
            headings = anchors((ROOT / target).read_text(encoding="utf-8"))
            assert anchor in headings, f"{target}#{anchor}"


def test_full_text_has_no_relative_links() -> None:
    prose, _ = split((ROOT / "llms-full.txt").read_text(encoding="utf-8"))

    assert not re.findall(r"\]\((?![a-z]+:)([^)\s]+)\)", prose)


@pytest.mark.parametrize(
    ("target", "source", "url"),
    [
        ("./", "README.md", BLOB_URL),
        (".", "README.md", BLOB_URL),
        ("../../README.md#quick-start", "docs/guide/recipes.md", f"{BLOB_URL}README.md#quick-start"),
        ("./a/../b.md", "docs/guide/recipes.md", f"{BLOB_URL}docs/guide/b.md"),
        ("#install", "README.md", f"{BLOB_URL}README.md#install"),
        ("https://example.com/", "README.md", "https://example.com/"),
    ],
)
def test_relative_links_resolve_against_their_page(target: str, source: str, url: str) -> None:
    assert sys.modules["llms_pages"].absolute(target, source) == url


def test_full_text_drops_the_navigation() -> None:
    text = (ROOT / "llms-full.txt").read_text(encoding="utf-8")

    assert "← [Documentation]" not in text
    assert "img.shields.io" not in text


def frontmatter(text: str) -> dict[str, str]:
    match = re.match(r"---\n(.*?)\n---\n", text, flags=re.DOTALL)
    assert match, "SKILL.md starts with a frontmatter block"
    lines = match.group(1).splitlines()
    return dict(line.split(": ", 1) for line in lines)


def test_skill_frontmatter_follows_the_agent_skills_format() -> None:
    fields = frontmatter(SKILL.read_text(encoding="utf-8"))

    assert fields["name"] == SKILL.parent.name
    assert re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", fields["name"])
    assert 0 < len(fields["description"]) <= 1024
    assert "nuke-di" in fields["description"]
    assert "nuke_di" in fields["description"]


def test_skill_names_every_rejected_design() -> None:
    text = SKILL.read_text(encoding="utf-8")

    for adr in ("0005", "0006", "0008", "0009"):
        assert f"docs/adr/{adr}-" in text, adr


def test_plugin_marketplace_serves_the_skill() -> None:
    marketplace = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
    plugin = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))

    assert marketplace["name"] == "nuke-di"
    entry = single(marketplace["plugins"])
    assert entry["name"] == plugin["name"] == "nuke-di"
    assert entry["source"] == "./"
    assert SKILL.is_file()
    assert "/plugin install nuke-di@nuke-di" in (ROOT / "docs" / "guide" / "agents.md").read_text(encoding="utf-8")


def test_context7_indexes_existing_folders() -> None:
    config = json.loads((ROOT / "context7.json").read_text(encoding="utf-8"))

    for folder in config["folders"]:
        assert (ROOT / folder).is_dir(), folder
    assert len(config["description"]) <= 500


def test_parse_rules_joins_wrapped_bullets_and_rejects_non_bullets() -> None:
    rules_module = sys.modules["llms_rules"]
    sample = "## Canonical rules\n\n- First rule\n  continued on next line.\n- Second rule.\n\n## The model\n"
    assert rules_module.parse_rules(sample) == [
        "First rule continued on next line.",
        "Second rule.",
    ]

    invalid = "## Canonical rules\n\nPlain paragraph.\n"
    with pytest.raises(ValueError, match="unexpected line"):
        rules_module.parse_rules(invalid)


def test_agents_guide_text_preserves_backslashes_literally() -> None:
    rules_module = sys.modules["llms_rules"]
    rendered = rules_module.agents_guide_text([r"Keep C:\work\app and \b literal."])
    assert r"- Keep C:\work\app and \b literal." in rendered
