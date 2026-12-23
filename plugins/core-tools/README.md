# BMad Core Tools

Required foundation for every BMad module: the BMad Agent (bmad) for project setup, status, updates, migrations, and modular help, alongside shared facilitation, research, review, and ideation skills.

- **Plugin:** `bmad-core-tools` (`7.3.0`)
- **Modules bundled:** `core-tools`
- **Repository:** [https://github.com/bmad-code-org/BMAD-METHOD](https://github.com/bmad-code-org/BMAD-METHOD)

## Install

- **Claude Code:** `claude plugin install bmad-core-tools --marketplace bmad-code-org/bmad-plugins` (or `/plugin marketplace add bmad-code-org/bmad-plugins` then `/plugin install bmad-core-tools@bmad`)
- **GitHub Copilot CLI:** `copilot plugin marketplace add bmad-code-org/bmad-plugins` then `copilot plugin install bmad-core-tools@bmad`
- **OpenAI Codex:** `codex plugin marketplace add bmad-code-org/bmad-plugins`, then install `bmad-core-tools` via `/plugins` in Codex CLI / Codex App
- **Qwen Code:** `qwen extensions install bmad-code-org/bmad-plugins:bmad-core-tools`

In Claude Code, plugin skills are namespaced as `/<plugin>:<skill>` (for example, `/bmad-core-tools:...`), or invoke them naturally by describing what you want.

## Setup

Make sure [uv](https://docs.astral.sh/uv/) (Python 3.11+) is installed, then run BMad setup inside your project (ask your agent to set up BMad, or run `/bmad-core-tools:bmad setup` in Claude Code).

## Included Skills (12)

- `bmod-core-tools`
- `bmad`
- `bmad-advanced-elicitation`
- `bmad-brainstorming`
- `bmad-customize`
- `bmad-deep-recon`
- `bmad-distill`
- `bmad-facilitate`
- `bmad-forge-idea`
- `bmad-party-mode`
- `bmad-review`
- `bmad-shard-pro`
