import json
import re
from functools import partial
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


def _append_rule(rules: list[str], raw_line: str) -> None:
    stripped = raw_line.strip()
    if not stripped:
        return
    if raw_line.startswith("- "):
        rules.append(raw_line.removeprefix("- ").strip())
        return
    if rules and raw_line[:1].isspace():
        rules[-1] = " ".join((rules[-1], stripped))
        return
    raise ValueError(f"unexpected line in '## Canonical rules' of {SKILL_PATH}: {raw_line!r}")


def parse_rules(text: str) -> list[str]:
    match = _RULES_SECTION.search(text)
    if match is None:
        raise LookupError(f"missing '## Canonical rules' section in {SKILL_PATH}")
    rules: list[str] = []
    for raw_line in match.group(1).splitlines():
        _append_rule(rules, raw_line)
    return rules


def canonical_rules() -> list[str]:
    return parse_rules((ROOT / SKILL_PATH).read_text(encoding="utf-8"))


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


def _insert_block(match: re.Match[str], *, block: str) -> str:
    return f"{match.group(1)}{block}{match.group(3)}"


def agents_guide_text(rules: list[str]) -> str:
    current = (ROOT / AGENTS_GUIDE).read_text(encoding="utf-8")
    block = "\n".join(
        (
            "## Dependency injection: nuke-di\n",
            "This project uses nuke-di. Follow these canonical rules:\n",
            *(f"- {rule}" for rule in rules),
            f"\nManual: {RAW_URL}llms-full.txt",
        )
    )
    replace = partial(_insert_block, block=block)
    updated, count = _AGENT_BLOCK.subn(replace, current, count=1)
    if count != 1:
        raise LookupError(f"missing markdown block under '## A block for AGENTS.md' in {AGENTS_GUIDE}")
    return updated
