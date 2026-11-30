# BMad Method

Full-lifecycle AI software delivery suite featuring Analyst, PM, UX Designer, Architect, Product Owner, and Developer personas plus specs, fractal ticket trees, builds, code reviews, walkthroughs, and retrospectives. Requires bmad-core-tools.

- **Plugin:** `bmad-method` (`7.1.0`)
- **Modules bundled:** `method`
- **Repository:** [https://github.com/bmad-code-org/BMAD-METHOD](https://github.com/bmad-code-org/BMAD-METHOD)

## Prerequisites

Requires **bmad-core-tools** (`bmad` and `bmad-facilitate`).

## Install

- **Claude Code:** `claude plugin install bmad-method --marketplace bmad-code-org/bmad-plugins` (or `/plugin marketplace add bmad-code-org/bmad-plugins` then `/plugin install bmad-method@bmad`)
- **GitHub Copilot CLI:** `copilot plugin marketplace add bmad-code-org/bmad-plugins` then `copilot plugin install bmad-method@bmad`
- **OpenAI Codex:** `codex plugin marketplace add bmad-code-org/bmad-plugins`, then install `bmad-method` via `/plugins` in Codex CLI / Codex App
- **Qwen Code:** `qwen extensions install bmad-code-org/bmad-plugins:bmad-method`

In Claude Code, plugin skills are namespaced as `/<plugin>:<skill>` (for example, `/bmad-method:...`), or invoke them naturally by describing what you want.

## Setup

Make sure [uv](https://docs.astral.sh/uv/) (Python 3.11+) is installed, then run BMad setup inside your project (ask your agent to set up BMad, or run `/bmad-core-tools:bmad setup` in Claude Code).

## Included Skills (14)

- `bmod-method`
- `bmad-agent-analyst`
- `bmad-agent-architect`
- `bmad-agent-dev`
- `bmad-agent-pm`
- `bmad-agent-po`
- `bmad-agent-ux-designer`
- `bmad-build`
- `bmad-build-auto`
- `bmad-code-review`
- `bmad-project-context`
- `bmad-qa-generate-e2e-tests`
- `bmad-retrospective`
- `bmad-walkthrough`
