# BMad Method — Plugins

Multi-platform plugin distribution and marketplaces for [BMad Method v7](https://github.com/bmad-code-org/BMAD-METHOD) (Claude Code, GitHub Copilot CLI, Qwen Code, OpenAI Codex, and Cursor) plus standalone plugin bundles for Antigravity. For Skills CLI (`npx bmad-method` / `npx skills add`), install straight from [bmad-code-org/BMAD-METHOD](https://github.com/bmad-code-org/BMAD-METHOD).

> **Generated distribution repository:** Please star, file issues, and open pull requests in the upstream source repositories — [bmad-code-org/BMAD-METHOD](https://github.com/bmad-code-org/BMAD-METHOD), [bmad-method-test-architecture-enterprise](https://github.com/bmad-code-org/bmad-method-test-architecture-enterprise), and [bmad-loop](https://github.com/bmad-code-org/bmad-loop). Direct PRs to generated plugin directories here will be overwritten on release.

## Marketplace Plugins (Modular)

Self-hosted marketplaces expose 7 modular plugins with zero overlapping skills. Every add-on module requires **`bmad-core-tools`**:

| Plugin | Path | What it ships | Requires |
| --- | --- | --- | --- |
| **`bmad-core-tools`** | `plugins/core-tools/` | BMad Agent (`bmad`), facilitation, customization, brainstorming, deep research, party mode, review, ingest, sharding | — |
| **`bmad-method`** | `plugins/method/` | Mary, John, Sally, Winston, Sofia, Amelia, ticket trees, build, code review, walkthrough, retrospective | `bmad-core-tools` |
| **`bmad-toolsmith`** | `plugins/toolsmith/` | Smithy (`bmad-toolsmith`) and `bmad-eval` for building and evaluating skills, memory agents, and modules | `bmad-core-tools` |
| **`bmad-founder`** | `plugins/founder/` | Nadia (`bmad-founder-agent-advisor`) for startup diagnostics, Python financial math, fundraising, and pitch rehearsal | `bmad-core-tools` |
| **`bmad-creative`** | `plugins/creative/` | Clio (`bmad-creative-agent-director`) for voice-grounded writing, talks, decks, and creative studio rooms | `bmad-core-tools` |
| **`bmad-tea`** | `plugins/tea/` | Murat (`bmad-tea`) and test-architecture workflows | `bmad-core-tools` |
| **`bmad-loop`** | `plugins/bmad-loop/` | Skills for the unattended `bmad-loop` ticket-tree orchestrator | `bmad-core-tools`, `bmad-method` |

## Self-Contained Portal Bundle

`plugins/bmad/` (`bmad`) bundles **`core-tools` + `method` + `toolsmith`** into one dependency-free plugin for official directories (Anthropic Developer Portal subdirectory `plugins/bmad/`, OpenAI Plugin Portal rootless `.zip` via `release.py --zip`, and standalone Antigravity or Cursor installs). It is intentionally omitted from the self-hosted `marketplace.json` catalogs so marketplace users do not hit duplicate skill copies alongside `bmad-core-tools`.

## Install

Make sure [uv](https://docs.astral.sh/uv/) (Python 3.11+) is installed, then initialize `_bmad/` in your project after installing your plugins.

### Claude Code

In an active session:

```text
/plugin marketplace add bmad-code-org/bmad-plugins
/plugin install bmad-core-tools@bmad
/plugin install bmad-method@bmad
```

Or from your terminal:

```bash
claude plugin install bmad-core-tools --marketplace bmad-code-org/bmad-plugins
claude plugin install bmad-method --marketplace bmad-code-org/bmad-plugins
```

Claude Code namespaces plugin slash commands as `/<plugin>:<skill>`. After installing modular plugins, run `/bmad-core-tools:bmad setup` (or `/bmad:bmad setup` when using the self-contained `bmad` bundle), or simply ask Claude to run BMad setup in natural language.

Optional add-ons: `bmad-toolsmith@bmad`, `bmad-founder@bmad`, `bmad-creative@bmad`, `bmad-tea@bmad`, `bmad-loop@bmad`.

### GitHub Copilot CLI

```bash
copilot plugin marketplace add bmad-code-org/bmad-plugins
copilot plugin install bmad-core-tools@bmad
copilot plugin install bmad-method@bmad
```

### Qwen Code

```bash
qwen extensions install bmad-code-org/bmad-plugins:bmad-core-tools
qwen extensions install bmad-code-org/bmad-plugins:bmad-method
```

Or run `qwen extensions install bmad-code-org/bmad-plugins` to pick plugins interactively.

### OpenAI Codex

```bash
codex plugin marketplace add bmad-code-org/bmad-plugins
```

Then run `/plugins` in Codex CLI or open the plugin browser in the Codex App to install `bmad-core-tools` and any add-on plugins (`bmad-method`, `bmad-toolsmith`, `bmad-founder`, `bmad-creative`, `bmad-tea`, `bmad-loop`). Start a new session after installing.

### Cursor

Register this repository's `.cursor-plugin/marketplace.json` in Cursor (`Settings -> Plugins / Marketplaces` or workspace plugin config) to pick from the 7 modular plugins, or load a plugin folder directly (`plugins/<module>/` or the self-contained `plugins/bmad/` bundle).

### Antigravity

Clone this repository locally and install either the self-contained `plugins/bmad` bundle or individual plugin directories under `plugins/`:

```bash
git clone --depth 1 https://github.com/bmad-code-org/bmad-plugins.git
agy plugin install ./bmad-plugins/plugins/bmad
```

## Maintainers

Requires Python 3.11+ (stdlib only); metadata lives in `catalog.toml`. The build rewrites each skill's own `bmod.toml` sources to `plugin:<name>`, and each `required_skills` / `recommended_skills` source and each entry's `source` in the BMad Agent's module catalog (`skills/bmad/assets/modules.toml`) to the marketplace plugin that ships that skill or module, the same name in every built plugin including `plugins/bmad`. A catalog module that no plugin in `catalog.toml` ships fails the build; `--validate` enforces all three:

```bash
# Rebuild all 7 modular plugins + portal bundle from upstream default branches (main)
python3 release.py

# Rebuild and export validated rootless OpenAI/Codex portal .zip packages into dist/
python3 release.py --zip

# Rehearse against a local checkout before pushing upstream main
python3 release.py --source bmad-code-org/BMAD-METHOD=/path/to/BMAD-METHOD --zip

# Rebuild a subset of plugins cleanly (keeping marketplace metadata valid)
python3 release.py --only bmad-tea

# Offline checks (run automatically by CI)
python3 release.py --validate
python3 release.py --zip-existing
python3 -m unittest -v test_release.py
```

### Automated Upstream Sync

`.github/workflows/sync.yml` runs against `main` on a 6-hour schedule, manual **Actions -> Sync Upstream Plugins -> Run workflow** (`workflow_dispatch`), or `repository_dispatch` (`upstream-release`). It rebuilds plugins from upstream default branches, runs unit tests plus `--validate` / `--zip-existing`, uploads `dist/*.zip` portal artifacts (`bmad-plugins-zips`) whenever a sync PR is created or updated (or on manual dispatch with `upload_zips` enabled), and opens or updates a PR on `chore/sync-upstream-plugins` (skipping redundant commits/pushes if the open PR already matches upstream, closing an obsolete sync PR if upstream matches `main` again, and never pushing directly to `main`).

For repository permissions:

- Enable **Settings -> Actions -> General -> Workflow permissions -> Allow GitHub Actions to create and approve pull requests** if using the default `GITHUB_TOKEN` (note: `pull_request` workflow runs for PRs opened or updated by `GITHUB_TOKEN` require approval from a maintainer with write access before running, while `sync.yml` already runs every check before opening or updating the PR).
- Or configure a **`PLUGINS_SYNC_TOKEN`** secret (`contents: write` and `pull-requests: write`) so `Validate Plugins` CI runs automatically on generated sync PRs without manual approval. Cross-repo `repository_dispatch` (`upstream-release`) triggers from upstream repos likewise require an appropriately scoped token in those repos.

## License & Trademarks

MIT — see [LICENSE](LICENSE) and [TRADEMARK.md](TRADEMARK.md). See [Contributors](https://github.com/bmad-code-org/BMAD-METHOD/blob/main/CONTRIBUTORS.md) in [BMAD-METHOD](https://github.com/bmad-code-org/BMAD-METHOD).
