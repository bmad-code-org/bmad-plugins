# BMad Method

The BMad Method software delivery suite: Mary (Analyst), John (PM), Sally (UX Designer), Winston (Architect), Sofia (Product Owner), and Amelia (Developer), together with bmad-build, bmad-build-auto, bmad-code-review, bmad-walkthrough, bmad-project-context, bmad-qa-generate-e2e-tests, and bmad-retrospective.

- **Plugin:** `bmad-method` (`7.0.0`)
- **Modules bundled:** `method`
- **Repository:** [https://github.com/bmad-code-org/BMAD-METHOD](https://github.com/bmad-code-org/BMAD-METHOD)

## Prerequisites

Requires **bmad-core-tools** (`bmad` + `bmad-facilitate`).

## Install

```bash
claude plugin install bmad-method --marketplace bmad-code-org/bmad-plugins
```

Or inside Claude Code: `/plugin marketplace add bmad-code-org/bmad-plugins`, then `/plugin install bmad-method@bmad`.

## Setup

Make sure [uv](https://docs.astral.sh/uv/) (Python 3.11+) is installed, then run `/bmad setup` in your project.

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
