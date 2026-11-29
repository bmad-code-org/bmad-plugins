# BMad Loop

BMad Loop integrates the unattended bmad-loop CLI/TUI orchestrator with your v7 ticket tree for autonomous multi-agent execution, verification, and deferred work sweeps. Requires bmad-core-tools and bmad-method.

- **Plugin:** `bmad-loop` (`0.13.2`)
- **Modules bundled:** `bmad-loop`
- **Repository:** [https://github.com/bmad-code-org/bmad-loop](https://github.com/bmad-code-org/bmad-loop)

## Prerequisites

Requires **bmad-core-tools** and **bmad-method**.

## Install

- **Claude Code:** `claude plugin install bmad-loop --marketplace bmad-code-org/bmad-plugins` (or `/plugin marketplace add bmad-code-org/bmad-plugins` then `/plugin install bmad-loop@bmad`)
- **GitHub Copilot CLI:** `copilot plugin marketplace add bmad-code-org/bmad-plugins` then `copilot plugin install bmad-loop@bmad`
- **OpenAI Codex:** `codex plugin marketplace add bmad-code-org/bmad-plugins`, then install `bmad-loop` via `/plugins` in Codex CLI / Codex App
- **Qwen Code:** `qwen extensions install bmad-code-org/bmad-plugins:bmad-loop`

In Claude Code, plugin skills are namespaced as `/<plugin>:<skill>` (for example, `/bmad-loop:...`), or invoke them naturally by describing what you want.

## Setup

Make sure [uv](https://docs.astral.sh/uv/) (Python 3.11+) is installed, then run BMad setup inside your project (ask your agent to set up BMad, or run `/bmad-core-tools:bmad setup` in Claude Code).

## Included Skills (4)

- `bmod-bmad-loop`
- `bmad-loop-setup`
- `bmad-loop-resolve`
- `bmad-loop-sweep`
