import json
import re
from typing import Final

from llms_pages import RAW_URL, ROOT

SKILL_PATH: Final = "skills/nuke-di/SKILL.md"
AGENTS_GUIDE: Final = "docs/guide/agents.md"
CONTEXT7_PATH: Final = "context7.json"
CONTEXT7_DESC: Final = (
    "Type-hint based dependency injection for async Python: a dependency is a Client class with "
    "connect() / disconnect(); first-party FastAPI integration, native framework recipes, "
    "and pytest fixtures."
)
_RULES_SECTION: Final = re.compile(r"^## Canonical rules\n+(.*?)(?:\n## |\Z)", flags=re.MULTILINE | re.DOTALL)
_AGENT_BLOCK: Final = re.compile(r"(## A block for AGENTS\.md.*?\n```markdown\n)(.*?)(\n```)", flags=re.DOTALL)


def canonical_rules() -> list[str]:
    text = (ROOT / SKILL_PATH).read_text(encoding="utf-8")
    match = _RULES_SECTION.search(text)
    if match is None:
        raise LookupError(f"missing '## Canonical rules' section in {SKILL_PATH}")
    raw_lines = match.group(1).splitlines()
    return [line.removeprefix("- ").strip() for line in raw_lines if line.startswith("- ")]


def llms_intro(rules: list[str]) -> str:
    bullets = "\n".join(f"- {rule}" for rule in rules)
    return f"Before writing code with nuke-di, follow its model and rejected designs:\n\n{bullets}"


def context7_text(rules: list[str]) -> str:
    payload = {
        "$schema": "https://context7.com/schema/context7.json",
        "projectTitle": "nuke-di",
        "description": CONTEXT7_DESC,
        "folders": ["docs/guide", "examples"],
        "excludeFiles": ["AGENTS.md", "CHANGELOG.md", "llms.txt", "llms-full.txt"],
        "rules": rules,
    }
    return f"{json.dumps(payload, indent=2)}\n"


def agents_guide_text(rules: list[str]) -> str:
    current = (ROOT / AGENTS_GUIDE).read_text(encoding="utf-8")
    bullets = "\n".join(f"- {rule}" for rule in rules)
    block = (
        "## Dependency injection: nuke-di\n\n"
        "This project uses nuke-di. Follow these canonical rules:\n\n"
        f"{bullets}\n\n"
        f"Manual: {RAW_URL}llms-full.txt"
    )
    updated, count = _AGENT_BLOCK.subn(rf"\g<1>{block}\g<3>", current, count=1)
    if count != 1:
        raise LookupError(f"missing markdown block under '## A block for AGENTS.md' in {AGENTS_GUIDE}")
    return updated
