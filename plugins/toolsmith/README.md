# BMad Toolsmith

Smithy (bmad-toolsmith) coaches and builds standalone or BMad skills, agents, memory agents, document templates, and shareable BMOD modules, while bmad-eval runs clean-room quality, baseline, variant, and trigger-matrix benchmarks.

- **Plugin:** `bmad-toolsmith` (`7.0.0`)
- **Modules bundled:** `toolsmith`
- **Repository:** [https://github.com/bmad-code-org/BMAD-METHOD](https://github.com/bmad-code-org/BMAD-METHOD)

## Prerequisites

Requires **bmad-core-tools** (`bmad` + `bmad-facilitate`).

## Install

```bash
claude plugin install bmad-toolsmith --marketplace bmad-code-org/bmad-plugins
```

Or inside Claude Code: `/plugin marketplace add bmad-code-org/bmad-plugins`, then `/plugin install bmad-toolsmith@bmad`.

## Setup

Make sure [uv](https://docs.astral.sh/uv/) (Python 3.11+) is installed, then run `/bmad setup` in your project.

## Included Skills (3)

- `bmod-toolsmith`
- `bmad-toolsmith`
- `bmad-eval`
