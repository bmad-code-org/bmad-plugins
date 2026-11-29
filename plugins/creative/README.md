# BMad Creative

Clio replaces the Creative Intelligence Suite with a persistent voice guide, anti-slop prose linter, coached creative writing workflows, and collaborative studio rooms. Requires bmad-core-tools.

- **Plugin:** `bmad-creative` (`7.0.0`)
- **Modules bundled:** `creative`
- **Repository:** [https://github.com/bmad-code-org/BMAD-METHOD](https://github.com/bmad-code-org/BMAD-METHOD)

## Prerequisites

Requires **bmad-core-tools** (`bmad` and `bmad-facilitate`).

## Install

- **Claude Code:** `claude plugin install bmad-creative --marketplace bmad-code-org/bmad-plugins` (or `/plugin marketplace add bmad-code-org/bmad-plugins` then `/plugin install bmad-creative@bmad`)
- **GitHub Copilot CLI:** `copilot plugin marketplace add bmad-code-org/bmad-plugins` then `copilot plugin install bmad-creative@bmad`
- **OpenAI Codex:** `codex plugin marketplace add bmad-code-org/bmad-plugins`, then install `bmad-creative` via `/plugins` in Codex CLI / Codex App
- **Qwen Code:** `qwen extensions install bmad-code-org/bmad-plugins:bmad-creative`

In Claude Code, plugin skills are namespaced as `/<plugin>:<skill>` (for example, `/bmad-creative:...`), or invoke them naturally by describing what you want.

## Setup

Make sure [uv](https://docs.astral.sh/uv/) (Python 3.11+) is installed, then run BMad setup inside your project (ask your agent to set up BMad, or run `/bmad-core-tools:bmad setup` in Claude Code).

## Included Skills (1)

- `bmad-creative-agent-director`
