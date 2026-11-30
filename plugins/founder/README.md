# BMad Founder

Nadia coaches startup strategy, pricing, unit economics, market sizing, fundraising, and investor pitch rehearsal using deterministic Python math in one shared business record. Requires bmad-core-tools.

- **Plugin:** `bmad-founder` (`7.1.0`)
- **Modules bundled:** `founder`
- **Repository:** [https://github.com/bmad-code-org/BMAD-METHOD](https://github.com/bmad-code-org/BMAD-METHOD)

## Prerequisites

Requires **bmad-core-tools** (`bmad` and `bmad-facilitate`).

## Install

- **Claude Code:** `claude plugin install bmad-founder --marketplace bmad-code-org/bmad-plugins` (or `/plugin marketplace add bmad-code-org/bmad-plugins` then `/plugin install bmad-founder@bmad`)
- **GitHub Copilot CLI:** `copilot plugin marketplace add bmad-code-org/bmad-plugins` then `copilot plugin install bmad-founder@bmad`
- **OpenAI Codex:** `codex plugin marketplace add bmad-code-org/bmad-plugins`, then install `bmad-founder` via `/plugins` in Codex CLI / Codex App
- **Qwen Code:** `qwen extensions install bmad-code-org/bmad-plugins:bmad-founder`

In Claude Code, plugin skills are namespaced as `/<plugin>:<skill>` (for example, `/bmad-founder:...`), or invoke them naturally by describing what you want.

## Setup

Make sure [uv](https://docs.astral.sh/uv/) (Python 3.11+) is installed, then run BMad setup inside your project (ask your agent to set up BMad, or run `/bmad-core-tools:bmad setup` in Claude Code).

## Included Skills (1)

- `bmad-founder-agent-advisor`
