# BMad Test Architect (TEA)

Test Architect (TEA) adds Murat (bmad-tea) and eight testing workflows for test design, framework scaffolding, ATDD/automation, test review, NFR evaluation, and release-gate traceability.

- **Plugin:** `bmad-tea` (`4.6.2`)
- **Modules bundled:** `tea`
- **Repository:** [https://github.com/bmad-code-org/bmad-method-test-architecture-enterprise](https://github.com/bmad-code-org/bmad-method-test-architecture-enterprise)

## Prerequisites

Requires **bmad-core-tools** (`bmad` + `bmad-facilitate`).

## Install

```bash
claude plugin install bmad-tea --marketplace bmad-code-org/bmad-plugins
```

Or inside Claude Code: `/plugin marketplace add bmad-code-org/bmad-plugins`, then `/plugin install bmad-tea@bmad`.

## Setup

Make sure [uv](https://docs.astral.sh/uv/) (Python 3.11+) is installed, then run `/bmad setup` in your project.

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
