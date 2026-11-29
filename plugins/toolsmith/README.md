# BMad Toolsmith

Smithy (bmad-toolsmith) coaches and builds standalone or BMad skills, agents, memory agents, templates, and BMOD modules, paired with bmad-eval for clean-room quality and trigger benchmarks. Requires bmad-core-tools.

- **Plugin:** `bmad-toolsmith` (`7.0.0`)
- **Modules bundled:** `toolsmith`
- **Repository:** [https://github.com/bmad-code-org/BMAD-METHOD](https://github.com/bmad-code-org/BMAD-METHOD)

## Prerequisites

Requires **bmad-core-tools** (`bmad` and `bmad-facilitate`).

## Install

- **Claude Code:** `claude plugin install bmad-toolsmith --marketplace bmad-code-org/bmad-plugins` (or `/plugin marketplace add bmad-code-org/bmad-plugins` then `/plugin install bmad-toolsmith@bmad`)
- **GitHub Copilot CLI:** `copilot plugin marketplace add bmad-code-org/bmad-plugins` then `copilot plugin install bmad-toolsmith@bmad`
- **OpenAI Codex:** `codex plugin marketplace add bmad-code-org/bmad-plugins`, then install `bmad-toolsmith` via `/plugins` in Codex CLI / Codex App
- **Qwen Code:** `qwen extensions install bmad-code-org/bmad-plugins:bmad-toolsmith`

In Claude Code, plugin skills are namespaced as `/<plugin>:<skill>` (for example, `/bmad-toolsmith:...`), or invoke them naturally by describing what you want.

## Setup

Make sure [uv](https://docs.astral.sh/uv/) (Python 3.11+) is installed, then run BMad setup inside your project (ask your agent to set up BMad, or run `/bmad-core-tools:bmad setup` in Claude Code).

## Included Skills (3)

- `bmod-toolsmith`
- `bmad-toolsmith`
- `bmad-eval`
