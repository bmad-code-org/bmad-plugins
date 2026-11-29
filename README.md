# BMad Method — Plugins

Multi-platform plugin distribution and marketplace for [BMad Method v7](https://github.com/bmad-code-org/BMAD-METHOD) across Claude Code, OpenAI Codex, Cursor, Antigravity, GitHub Copilot CLI, and Qwen Code. For Skills CLI (`npx bmad-method` / `npx skills add`), install straight from [bmad-code-org/BMAD-METHOD](https://github.com/bmad-code-org/BMAD-METHOD).

> **Generated distribution repository:** Please star, file issues, and open pull requests in the upstream source repositories — [bmad-code-org/BMAD-METHOD](https://github.com/bmad-code-org/BMAD-METHOD) (plus [bmad-method-test-architecture-enterprise](https://github.com/bmad-code-org/bmad-method-test-architecture-enterprise) and [bmad-loop](https://github.com/bmad-code-org/bmad-loop)). Direct PRs to generated skill trees here will be overwritten on release.

## Marketplace Plugins (Modular)

Self-hosted marketplaces expose 7 modular plugins with zero overlapping skills. Every add-on module requires **`bmad-core-tools`**:

| Plugin | Path | What it ships | Requires |
| --- | --- | --- | --- |
| **`bmad-core-tools`** | `plugins/core-tools/` | BMad Agent (`bmad`), `bmad-facilitate`, `bmad-customize`, brainstorming, deep research, party mode, review, ingest, shard-pro | — |
| **`bmad-method`** | `plugins/method/` | Mary, John, Sally, Winston, Sofia, Amelia, ticket trees, `bmad-build`, `bmad-code-review`, `bmad-walkthrough`, `bmad-retrospective` | `bmad-core-tools` |
| **`bmad-toolsmith`** | `plugins/toolsmith/` | Smithy (`bmad-toolsmith`) and `bmad-eval` for building and evaluating skills, memory agents, and modules | `bmad-core-tools` |
| **`bmad-founder`** | `plugins/founder/` | Nadia (`bmad-founder-agent-advisor`) for startup diagnostics, financial math, fundraising, and pitch rehearsal | `bmad-core-tools` |
| **`bmad-creative`** | `plugins/creative/` | Clio (`bmad-creative-agent-director`) for voice-grounded writing, talks, decks, and creative studio rooms | `bmad-core-tools` |
| **`bmad-tea`** | `plugins/tea/` | Murat (`bmad-tea`) and test-architecture workflows | `bmad-core-tools` |
| **`bmad-loop`** | `plugins/bmad-loop/` | Skills for the unattended `bmad-loop` ticket-tree orchestrator | `bmad-core-tools`, `bmad-method` |

## Self-Contained Portal Bundle

`plugins/bmad/` (`bmad`) bundles **`core-tools` + `method` + `toolsmith`** into one dependency-free plugin for official directories (Anthropic Developer Portal subdirectory `plugins/bmad`, OpenAI Plugin Portal rootless `.zip` via `release.py --zip`, and standalone Antigravity or Cursor installs). It is intentionally omitted from the self-hosted `marketplace.json` indexes so marketplace users do not hit duplicate skill copies alongside `bmad-core-tools`.

## Install

Make sure [uv](https://docs.astral.sh/uv/) (Python 3.11+) is installed, then run `/bmad setup` inside your project after installing the plugin(s).

### Claude Code / GitHub Copilot CLI / Qwen

Add the marketplace and install plugins inside your session:

```text
/plugin marketplace add bmad-code-org/bmad-plugins
/plugin install bmad-core-tools@bmad
/plugin install bmad-method@bmad
```

Or install directly from your terminal with the Claude CLI:

```bash
claude plugin install bmad-core-tools --marketplace bmad-code-org/bmad-plugins
claude plugin install bmad-method --marketplace bmad-code-org/bmad-plugins
```

Add any other module plugins you want (`bmad-toolsmith@bmad`, `bmad-founder@bmad`, `bmad-creative@bmad`, `bmad-tea@bmad`, `bmad-loop@bmad`).

### OpenAI Codex

```bash
codex plugin marketplace add bmad-code-org/bmad-plugins
```

Or select `bmad-core-tools` and add-on plugins via `/plugins` in Codex CLI / Codex App.

### Cursor

Register this repository's `.cursor-plugin/marketplace.json` in Cursor or install `bmad-core-tools` and add-on plugins from `plugins/<module>/`.

### Antigravity

Clone this repository locally and install either the self-contained bundle or individual plugin directories under `plugins/`:

```bash
git clone --depth 1 https://github.com/bmad-code-org/bmad-plugins.git
agy plugin install ./bmad-plugins/plugins/bmad
```

## Maintainers

Requires Python 3.11+ (stdlib only):

```bash
# Rebuild all 7 modular plugins + the portal bundle from upstream main branches
python3 release.py

# Also export clean rootless Codex/OpenAI portal .zip packages into dist/
python3 release.py --zip

# Validate checked-in plugins, manifests, and marketplaces offline
python3 release.py --validate

# Run generator and validator unit tests
python3 -m unittest -v test_release.py
```
