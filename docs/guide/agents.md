# Coding agents

← [Documentation](../../README.md#documentation)

A coding agent (Claude Code, Codex, Cursor, Copilot, Gemini CLI) that has not read about `nuke-di`
writes it in the shape of other DI libraries: provider functions, `bind(Protocol, Impl)`, request
scopes, retries in `connect()`. None of them exist here, on purpose. Give the agent one of the
pages below, and it writes clients instead.

| What                                  | For                                                         |
|---------------------------------------|-------------------------------------------------------------|
| [The Agent Skill](#the-agent-skill)   | Claude Code as a plugin; Codex, Cursor, Copilot and Gemini CLI as a file |
| [A block for AGENTS.md](#a-block-for-agentsmd) | Any agent that reads `AGENTS.md` or `CLAUDE.md` |
| [llms.txt](#llmstxt)                  | An agent that fetches documentation by URL                  |
| [Context7](#context7)                 | An agent with the Context7 MCP server                       |

## The Agent Skill

[`skills/nuke-di/SKILL.md`](../../skills/nuke-di/SKILL.md) is the model on one page: what a client
is, the recipes for the common tasks, a table of what not to write with the reason for each, and
how to check the result. The agent loads it when a task touches `nuke_di`.

In the [2026-10-09 evaluation](https://github.com/troyan-dy/nuke-di/blob/26e13c658131e13871f0a1470761f998b424d1bb/benchmarks/agents/README.md)
of nuke-di 1.12.1, Claude Code with Sonnet passed 12 of 18 runs without guidance and 18 of 18
with the skill. The evaluation covered the 1.x API.

In Claude Code, the repository is a plugin marketplace:

```text
/plugin marketplace add troyan-dy/nuke-di
/plugin install nuke-di@nuke-di
```

Codex, Cursor, GitHub Copilot and Gemini CLI read skills in the [Agent Skills](https://agentskills.io)
format from `.agents/skills/` of the project; Claude Code without the plugin reads `.claude/skills/`:

```bash
mkdir -p .agents/skills/nuke-di
curl -fsSL https://raw.githubusercontent.com/troyan-dy/nuke-di/master/skills/nuke-di/SKILL.md \
  -o .agents/skills/nuke-di/SKILL.md
```

## A block for AGENTS.md

An agent without skills still reads the instructions of the project. Paste this into its
`AGENTS.md` (Codex, Cursor, Copilot) or `CLAUDE.md` (Claude Code):

```markdown
## Dependency injection: nuke-di

This project uses nuke-di. Follow these canonical rules:

- A dependency is a `nuke_di.Client` subclass whose `__init__` takes its dependencies as type-hinted arguments; the type hint is the only registration.
- Do I/O in `async def connect()` and release it in `async def disconnect()`; `__init__` only stores its arguments.
- Wrap a third-party object (an httpx client, a database pool) in a `Client` subclass that creates it in `connect()`; there are no provider or factory functions (ADR-0005).
- Depend on concrete `Client` subclasses: there is no `bind(Protocol, Impl)`, no qualifiers, and no multibinding; swap clients in tests with `mock()` (ADR-0008).
- A client lives as long as its container: there are no per-request or per-message scopes; open per-request state through a method on a client (ADR-0006).
- Build new clients (`resolve()`) and bind callables (`inject()`) before connecting. Call `inject()`-bound callables that capture clients only inside `async with container:` (while connected), and re-bind after a flush or disconnect.
- Never retry or wait in `connect()`: it fails fast and the orchestrator restarts the process (ADR-0009).
- The application or framework owns CLI arguments, signals, and task supervision. Use `nuke_di.fastapi` (`setup()`, `ClientRouter`, `ClientRoute`) for FastAPI, and native framework lifespans with `async with deps:` for scripts, Starlette, Litestar, FastStream, aiogram, MCP, and taskiq.
- Prefer a fresh `Dependencies()` per test (or the `di` / `global_di` pytest fixtures) and register `mock()` before anything is resolved; verify wiring with a test calling `Dependencies().inject(...)`.

Manual: https://raw.githubusercontent.com/troyan-dy/nuke-di/master/llms-full.txt
```

## llms.txt

Two files at the root of the repository, generated from the English pages:

| File | Contents |
|------|----------|
| [`llms.txt`](../../llms.txt) | An index in the [llms.txt](https://llmstxt.org) format: what `nuke-di` is and does not do, a link to every page |
| [`llms-full.txt`](../../llms-full.txt) | The README and the whole guide in one file |

Give an agent the raw URL, `https://raw.githubusercontent.com/troyan-dy/nuke-di/master/llms-full.txt`,
and it reads the whole manual with one fetch.

## Context7

[Context7](https://context7.com) serves the documentation of a library to an agent through its MCP
server. `context7.json` at the root of the repository tells it what to index: the README, the guide
and the examples. With the server installed, ask for it by name:
"use context7 for nuke-di".
