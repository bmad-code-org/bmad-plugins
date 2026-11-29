# BMad Loop

BMad Loop integrates the bmad-loop CLI/TUI orchestrator with your v7 ticket tree via bmad-loop-setup, bmad-loop-resolve, and bmad-loop-sweep.

- **Plugin:** `bmad-loop` (`0.13.2`)
- **Modules bundled:** `bmad-loop`
- **Repository:** [https://github.com/bmad-code-org/bmad-loop](https://github.com/bmad-code-org/bmad-loop)

## Prerequisites

Requires **bmad-core-tools** and **bmad-method**.

## Install

```bash
claude plugin install bmad-loop --marketplace bmad-code-org/bmad-plugins
```

Or inside Claude Code: `/plugin marketplace add bmad-code-org/bmad-plugins`, then `/plugin install bmad-loop@bmad`.

## Setup

Make sure [uv](https://docs.astral.sh/uv/) (Python 3.11+) is installed, then run `/bmad setup` in your project.

## Included Skills (4)

- `bmod-bmad-loop`
- `bmad-loop-setup`
- `bmad-loop-resolve`
- `bmad-loop-sweep`
