# BMad Test Architect (TEA)

Test Architect (TEA) adds Murat and workflows for risk-based test design, framework scaffolding, ATDD and automation, test review, NFR evaluation, and release-gate traceability. Requires bmad-core-tools.

- **Plugin:** `bmad-tea` (`4.10.1`)
- **Modules bundled:** `tea`
- **Repository:** [https://github.com/bmad-code-org/bmad-method-test-architecture-enterprise](https://github.com/bmad-code-org/bmad-method-test-architecture-enterprise)

## Prerequisites

Requires **bmad-core-tools** (`bmad`).

## Install

- **Claude Code:** `claude plugin install bmad-tea --marketplace bmad-code-org/bmad-plugins` (or `/plugin marketplace add bmad-code-org/bmad-plugins` then `/plugin install bmad-tea@bmad`)
- **GitHub Copilot CLI:** `copilot plugin marketplace add bmad-code-org/bmad-plugins` then `copilot plugin install bmad-tea@bmad`
- **OpenAI Codex:** `codex plugin marketplace add bmad-code-org/bmad-plugins`, then install `bmad-tea` via `/plugins` in Codex CLI / Codex App
- **Qwen Code:** `qwen extensions install bmad-code-org/bmad-plugins:bmad-tea`

In Claude Code, plugin skills are namespaced as `/<plugin>:<skill>` (for example, `/bmad-tea:...`), or invoke them naturally by describing what you want.

## Setup

Make sure [uv](https://docs.astral.sh/uv/) (Python 3.11+) is installed, then run BMad setup inside your project (ask your agent to set up BMad, or run `/bmad-core-tools:bmad setup` in Claude Code).

## Included Skills (10)

- `bmod-tea`
- `bmad-tea`
- `bmad-tea-teach-me-testing`
- `bmad-tea-automate`
- `bmad-tea-evaluate`
- `bmad-tea-framework`
- `bmad-tea-nfr`
- `bmad-tea-test-design`
- `bmad-tea-test-review`
- `bmad-tea-trace`
