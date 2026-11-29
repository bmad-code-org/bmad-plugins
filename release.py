#!/usr/bin/env python3
"""Rebuild BMad plugin distributions and marketplaces from v7 source repos.

Clones (or reads locally via `--source`) each skill source repository, discovers
v7 modules from their `bmod.toml` records, copies each plugin's skill folders
with `update_source` / `[skill].source` rewritten to `plugin:<name>`, stamps
per-platform manifests (Claude Code, OpenAI Codex, Cursor, Antigravity), updates
the root marketplace indexes for the 7 modular plugins, and optionally exports
clean rootless `.zip` archives for OpenAI plugin portal uploads.

Stdlib only (Python 3.11+). Usage:
  python3 release.py [--source SLUG=URL_OR_PATH ...] [--zip] [--only NAME,...]
  python3 release.py --validate
"""

from __future__ import annotations

import argparse
import copy
import json
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import zipfile
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent
DIST_DIR = REPO_ROOT / "dist"
LICENSE_PATH = REPO_ROOT / "LICENSE"

AUTHOR_NAME = "Brian (BMad) Madison"
DEVELOPER_NAME = "BMad Code Open Source Team"
BMAD_HOMEPAGE = "https://github.com/bmad-code-org/BMAD-METHOD"
TEA_HOMEPAGE = "https://github.com/bmad-code-org/bmad-method-test-architecture-enterprise"
LOOP_HOMEPAGE = "https://github.com/bmad-code-org/bmad-loop"

CLAUDE_MARKETPLACE = REPO_ROOT / ".claude-plugin" / "marketplace.json"
CODEX_MARKETPLACE = REPO_ROOT / ".agents" / "plugins" / "marketplace.json"
CURSOR_MARKETPLACE = REPO_ROOT / ".cursor-plugin" / "marketplace.json"

COPY_IGNORE = shutil.ignore_patterns(
    "__pycache__",
    "*.pyc",
    "*.pyo",
    ".pytest_cache",
    ".eval-results",
    ".DS_Store",
)
ZIP_EXCLUDE_TOP_DIRS = frozenset({".claude-plugin", ".cursor-plugin", ".antigravity-plugin"})

TABLE_HEADER_RE = re.compile(r"^[ \t]*(\[\[?)([^\[\]\n]+?)(\]\]?)[ \t]*(?:#[^\n]*)?\r?\n?$")
UPDATE_SOURCE_RE = re.compile(
    r'^(?P<head>[ \t]*update_source[ \t]*=[ \t]*)(?:"[^"\n]*"|\'[^\'\n]*\')(?P<tail>[ \t]*(?:#[^\n]*)?\r?\n?)$'
)
SKILL_SOURCE_RE = re.compile(
    r'^(?P<head>[ \t]*source[ \t]*=[ \t]*)(?:"[^"\n]*"|\'[^\'\n]*\')(?P<tail>[ \t]*(?:#[^\n]*)?\r?\n?)$'
)


@dataclass(frozen=True)
class SourceSpec:
    slug: str
    modules: tuple[str, ...]
    grouped: bool


@dataclass(frozen=True)
class PluginSpec:
    dir_name: str
    name: str
    display_name: str
    description: str
    short_description: str
    long_description: str
    category: str
    keywords: tuple[str, ...]
    suggested_prompts: tuple[str, ...]
    homepage: str
    repository: str
    modules: tuple[str, ...]
    requires_note: str = ""
    marketplace: bool = True


@dataclass(frozen=True)
class DiscoveredModule:
    code: str
    version: str
    source_slug: str
    expected_source: str
    record_dir: Path
    skill_dirs: tuple[Path, ...]


SOURCES: tuple[SourceSpec, ...] = (
    SourceSpec(
        slug="bmad-code-org/BMAD-METHOD",
        modules=("core-tools", "method", "toolsmith", "founder", "creative"),
        grouped=True,
    ),
    SourceSpec(
        slug="bmad-code-org/bmad-method-test-architecture-enterprise",
        modules=("tea",),
        grouped=False,
    ),
    SourceSpec(
        slug="bmad-code-org/bmad-loop",
        modules=("bmad-loop",),
        grouped=False,
    ),
)

PLUGINS: tuple[PluginSpec, ...] = (
    PluginSpec(
        dir_name="core-tools",
        name="bmad-core-tools",
        display_name="BMad Core Tools",
        description="BMad Agent (setup, updates, help), adaptive document facilitation, brainstorming, deep research, party mode, and multi-lens review.",
        short_description="The BMad Agent and shared facilitation, research, review, and ideation skills.",
        long_description=(
            "Required foundation for every BMad module: the BMad Agent (bmad) for setup, status, "
            "updates, migrations, and modular help, plus bmad-facilitate, bmad-customize, "
            "bmad-advanced-elicitation, bmad-brainstorming, bmad-deep-recon, bmad-forge-idea, "
            "bmad-ingest, bmad-party-mode, bmad-review, and bmad-shard-pro."
        ),
        category="Productivity",
        keywords=("bmad", "agents", "facilitation", "brainstorming", "research", "review", "skills"),
        suggested_prompts=(
            "Set up BMad in this project with /bmad setup",
            "Let's brainstorm and stress-test an idea with BMad",
        ),
        homepage=BMAD_HOMEPAGE,
        repository=BMAD_HOMEPAGE,
        modules=("core-tools",),
    ),
    PluginSpec(
        dir_name="method",
        name="bmad-method",
        display_name="BMad Method",
        description="AI software delivery from idea to release with Mary, John, Sally, Winston, Sofia, and Amelia, plus right-sized build and review workflows.",
        short_description="Full-lifecycle AI software delivery agents, specs, ticket trees, builds, and reviews.",
        long_description=(
            "The BMad Method software delivery suite: Mary (Analyst), John (PM), Sally (UX Designer), "
            "Winston (Architect), Sofia (Product Owner), and Amelia (Developer), together with "
            "bmad-build, bmad-build-auto, bmad-code-review, bmad-walkthrough, bmad-project-context, "
            "bmad-qa-generate-e2e-tests, and bmad-retrospective."
        ),
        category="Developer Tools",
        keywords=("bmad", "agile", "specs", "architecture", "ux", "tickets", "development"),
        suggested_prompts=(
            "Let's plan and build a new feature using BMad Method",
            "Run a multi-lens code review on my current branch",
        ),
        homepage=BMAD_HOMEPAGE,
        repository=BMAD_HOMEPAGE,
        modules=("method",),
        requires_note="Requires **bmad-core-tools** (`bmad` + `bmad-facilitate`).",
    ),
    PluginSpec(
        dir_name="toolsmith",
        name="bmad-toolsmith",
        display_name="BMad Toolsmith",
        description="Build, convert, review, package, migrate, and evaluate standalone or BMad skills, memory agents, and custom modules with Smithy and bmad-eval.",
        short_description="Author, optimize, migrate, and benchmark AI skills, memory agents, and modules.",
        long_description=(
            "Smithy (bmad-toolsmith) coaches and builds standalone or BMad skills, agents, memory agents, "
            "document templates, and shareable BMOD modules, while bmad-eval runs clean-room quality, "
            "baseline, variant, and trigger-matrix benchmarks."
        ),
        category="Developer Tools",
        keywords=("bmad", "toolsmith", "skills", "evals", "agents", "modules"),
        suggested_prompts=(
            "Help me build and evaluate a new custom skill with Smithy",
            "Convert these prompts into a reusable skill and run trigger evals",
        ),
        homepage=BMAD_HOMEPAGE,
        repository=BMAD_HOMEPAGE,
        modules=("toolsmith",),
        requires_note="Requires **bmad-core-tools** (`bmad` + `bmad-facilitate`).",
    ),
    PluginSpec(
        dir_name="founder",
        name="bmad-founder",
        display_name="BMad Founder",
        description="Nadia, the Founder Advisor: startup diagnostics, customer evidence, Python runway and cap-table math, pitch decks, and an investor Pitch Room.",
        short_description="Startup advisory, financial modeling, fundraising docs, and investor pitch rehearsal.",
        long_description=(
            "Nadia (bmad-founder-agent-advisor) coaches 17 business documents in one living business "
            "record, computes runway, unit economics, market sizing, and cap tables in Python, and "
            "hosts an investor Pitch Room in bmad-party-mode."
        ),
        category="Productivity",
        keywords=("bmad", "founder", "startup", "fundraising", "pitch", "pricing", "runway"),
        suggested_prompts=(
            "Ask Nadia to run a startup diagnostic and calculate our runway",
            "Help me craft our pitch deck and rehearse in the Pitch Room",
        ),
        homepage=BMAD_HOMEPAGE,
        repository=BMAD_HOMEPAGE,
        modules=("founder",),
        requires_note="Requires **bmad-core-tools** (`bmad` + `bmad-facilitate`).",
    ),
    PluginSpec(
        dir_name="creative",
        name="bmad-creative",
        display_name="BMad Creative",
        description="Clio, the Creative Director: voice-grounded talks, essays, scripts, stories, worlds, visual decks, and non-code creative problem solving.",
        short_description="Voice-grounded writing, keynote decks, worldbuilding, and creative studio rooms.",
        long_description=(
            "Clio (bmad-creative-agent-director) replaces the Creative Intelligence Suite with a "
            "persistent voice guide, anti-slop linter, eight coached creative document templates, and "
            "three multi-persona studio rooms."
        ),
        category="Productivity",
        keywords=("bmad", "creative", "writing", "storytelling", "talks", "presentations"),
        suggested_prompts=(
            "Ask Clio to help me outline a conference keynote in my own voice",
            "Convene the Creative Studio to crack a tough non-code problem",
        ),
        homepage=BMAD_HOMEPAGE,
        repository=BMAD_HOMEPAGE,
        modules=("creative",),
        requires_note="Requires **bmad-core-tools** (`bmad` + `bmad-facilitate`).",
    ),
    PluginSpec(
        dir_name="tea",
        name="bmad-tea",
        display_name="BMad Test Architect (TEA)",
        description="Murat, the Test Architect: risk-based test strategy, framework setup, automation, test review, NFR assessment, traceability, and release gates.",
        short_description="Enterprise risk-based test architecture, automation, traceability, and release gates.",
        long_description=(
            "Test Architect (TEA) adds Murat (bmad-tea) and eight testing workflows for test design, "
            "framework scaffolding, ATDD/automation, test review, NFR evaluation, and release-gate traceability."
        ),
        category="Developer Tools",
        keywords=("bmad", "testing", "qa", "automation", "traceability", "tea"),
        suggested_prompts=(
            "Ask Murat to design a risk-based test strategy for this repo",
            "Run test traceability and check our release gate readiness",
        ),
        homepage=TEA_HOMEPAGE,
        repository=TEA_HOMEPAGE,
        modules=("tea",),
        requires_note="Requires **bmad-core-tools** (`bmad` + `bmad-facilitate`).",
    ),
    PluginSpec(
        dir_name="bmad-loop",
        name="bmad-loop",
        display_name="BMad Loop",
        description="Unattended ticket-tree build orchestrator: wires and resolves autonomous implementation, verification, and commit loops across coding agents.",
        short_description="Setup, resolution, and epic sweep skills for the unattended bmad-loop orchestrator.",
        long_description=(
            "BMad Loop integrates the bmad-loop CLI/TUI orchestrator with your v7 ticket tree via "
            "bmad-loop-setup, bmad-loop-resolve, and bmad-loop-sweep."
        ),
        category="Developer Tools",
        keywords=("bmad", "automation", "orchestrator", "autonomous", "tickets", "loop"),
        suggested_prompts=(
            "Set up bmad-loop in this repository with /bmad-loop-setup",
            "Prepare an epic sweep for unattended ticket execution",
        ),
        homepage=LOOP_HOMEPAGE,
        repository=LOOP_HOMEPAGE,
        modules=("bmad-loop",),
        requires_note="Requires **bmad-core-tools** and **bmad-method**.",
    ),
)

PORTAL_BUNDLES: tuple[PluginSpec, ...] = (
    PluginSpec(
        dir_name="bmad",
        name="bmad",
        display_name="BMad",
        description="Self-contained BMad bundle combining Core Tools, BMad Method, and Toolsmith for end-to-end AI software delivery and skill authoring.",
        short_description="Complete self-contained BMad bundle: Core Tools + BMad Method + Toolsmith.",
        long_description=(
            "Official portal distribution bundling Core Tools (bmad agent, facilitation, brainstorming, "
            "research, review, party mode), BMad Method (Mary, John, Sally, Winston, Sofia, Amelia, "
            "ticket trees, builds, code reviews, walkthroughs), and Toolsmith (Smithy + bmad-eval) "
            "in one dependency-free plugin."
        ),
        category="Developer Tools",
        keywords=("bmad", "agile", "agents", "specs", "architecture", "toolsmith", "skills"),
        suggested_prompts=(
            "Initialize BMad in this project with /bmad setup",
            "Plan and build a new feature end to end with BMad Method",
        ),
        homepage=BMAD_HOMEPAGE,
        repository=BMAD_HOMEPAGE,
        modules=("core-tools", "method", "toolsmith"),
        marketplace=False,
    ),
)

ALL_SPECS: tuple[PluginSpec, ...] = (*PLUGINS, *PORTAL_BUNDLES)


def fail(message: str) -> None:
    print(f"error: {message}", file=sys.stderr)
    sys.exit(1)


def clone_url(slug: str) -> str:
    return f"https://github.com/{slug}"


def _has_skill_marker(folder: Path) -> bool:
    return (folder / "SKILL.md").is_file() or (folder / "bmod.toml").is_file()


def _discover_skill_folders(skills_root: Path, *, grouped: bool) -> list[Path]:
    folders: list[Path] = []
    for top in sorted(p for p in skills_root.iterdir() if p.is_dir()):
        if _has_skill_marker(top):
            folders.append(top)
            continue
        if grouped:
            for child in sorted(p for p in top.iterdir() if p.is_dir()):
                if _has_skill_marker(child):
                    folders.append(child)
    return folders


def _load_toml(path: Path, label: str) -> dict:
    try:
        return tomllib.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, tomllib.TOMLDecodeError) as error:
        fail(f"{label}: cannot parse {path.name}: {error}")
        raise AssertionError("unreachable")


def collect_modules(repo_root: Path, spec: SourceSpec) -> dict[str, DiscoveredModule]:
    """Discover and validate all expected v7 modules inside one source repository."""
    skills_root = repo_root / "skills"
    if not skills_root.is_dir():
        fail(f"{spec.slug}: missing skills/ directory")

    discovered = _discover_skill_folders(skills_root, grouped=spec.grouped)
    by_name: dict[str, Path] = {}
    parsed: dict[str, dict] = {}
    for folder in discovered:
        if folder.name in by_name:
            fail(f"{spec.slug}: duplicate skill folder name {folder.name!r}")
        manifest = folder / "bmod.toml"
        if not manifest.is_file():
            fail(f"{spec.slug}/{folder.relative_to(repo_root).as_posix()}: missing bmod.toml")
        if not (folder / "SKILL.md").is_file():
            fail(f"{spec.slug}/{folder.relative_to(repo_root).as_posix()}: missing SKILL.md")
        by_name[folder.name] = folder
        parsed[folder.name] = _load_toml(manifest, f"{spec.slug}/{folder.name}")

    modules: dict[str, DiscoveredModule] = {}
    for folder_name, folder in sorted(by_name.items()):
        data = parsed[folder_name]
        bmod = data.get("bmod")
        if not isinstance(bmod, dict):
            continue
        code = bmod.get("code")
        version = bmod.get("version")
        update_src = bmod.get("update_source")
        if not isinstance(code, str) or not code:
            fail(f"{spec.slug}/{folder_name}: [bmod].code must be a non-empty string")
        if not isinstance(version, str) or not version:
            fail(f"{spec.slug}/{folder_name}: [bmod].version must be a non-empty string")
        rel_parent = folder.parent.relative_to(repo_root).as_posix()
        expected_source = f"github:{spec.slug}/{rel_parent}"
        if update_src != expected_source:
            fail(
                f"{spec.slug}/{folder_name}: [bmod].update_source must be {expected_source!r}, got {update_src!r}"
            )
        if code not in spec.modules:
            fail(f"{spec.slug}/{folder_name}: unexpected module code {code!r}")
        if code in modules:
            fail(f"{spec.slug}: duplicate module code {code!r}")

        listed = bmod.get("skills")
        if listed is None:
            if "skill" not in data:
                fail(f"{spec.slug}/{folder_name}: [bmod] without skills list must also define [skill]")
            member_names = [folder_name]
        elif isinstance(listed, list) and all(isinstance(item, str) and item for item in listed):
            member_names = list(dict.fromkeys(listed))
        else:
            fail(f"{spec.slug}/{folder_name}: [bmod].skills must be a list of non-empty strings")

        skill_dirs: list[Path] = [folder]
        for member_name in member_names:
            member_dir = by_name.get(member_name)
            if member_dir is None:
                fail(f"{spec.slug}/{folder_name}: lists missing skill {member_name!r}")
            if member_name == folder_name:
                continue
            member_skill = parsed[member_name].get("skill")
            if not isinstance(member_skill, dict):
                fail(f"{spec.slug}/{member_name}: missing [skill] table")
            if member_skill.get("bmod") != folder_name:
                fail(
                    f"{spec.slug}/{member_name}: [skill].bmod must be {folder_name!r}, got {member_skill.get('bmod')!r}"
                )
            if member_skill.get("source") != expected_source:
                fail(
                    f"{spec.slug}/{member_name}: [skill].source must be {expected_source!r}, "
                    f"got {member_skill.get('source')!r}"
                )
            skill_dirs.append(member_dir)

        modules[code] = DiscoveredModule(
            code=code,
            version=version,
            source_slug=spec.slug,
            expected_source=expected_source,
            record_dir=folder,
            skill_dirs=tuple(skill_dirs),
        )

    missing = [code for code in spec.modules if code not in modules]
    if missing:
        fail(f"{spec.slug}: missing expected modules: {', '.join(missing)}")
    return modules


def _scan_toml_line_state(line: str, triple_quote: str | None, bracket_depth: int) -> tuple[str | None, int]:
    """Track multiline triple-quoted strings and array brackets outside strings."""
    i = 0
    n = len(line)
    in_single = False
    in_double = False
    while i < n:
        if triple_quote is not None:
            if line.startswith(triple_quote, i):
                if triple_quote == '"""' and i > 0 and line[i - 1] == "\\":
                    # Count consecutive backslashes to avoid misreading escaped quotes.
                    bs = 0
                    j = i - 1
                    while j >= 0 and line[j] == "\\":
                        bs += 1
                        j -= 1
                    if bs % 2 == 1:
                        i += 1
                        continue
                triple_quote = None
                i += 3
                continue
            i += 1
            continue

        ch = line[i]
        if in_double:
            if ch == "\\":
                i += 2
                continue
            if ch == '"':
                in_double = False
            i += 1
            continue
        if in_single:
            if ch == "'":
                in_single = False
            i += 1
            continue

        if ch == "#":
            break
        if line.startswith('"""', i):
            triple_quote = '"""'
            i += 3
            continue
        if line.startswith("'''", i):
            triple_quote = "'''"
            i += 3
            continue
        if ch == '"':
            in_double = True
        elif ch == "'":
            in_single = True
        elif ch == "[":
            bracket_depth += 1
        elif ch == "]" and bracket_depth > 0:
            bracket_depth -= 1
        i += 1
    return triple_quote, bracket_depth


def rewrite_bmod_toml(original: str, plugin_name: str, expected_source: str, label: str = "bmod.toml") -> str:
    """Rewrite [bmod].update_source and top-level [skill].source to plugin:<plugin_name>."""
    orig_data = tomllib.loads(original)
    target = f"plugin:{plugin_name}"

    lines = original.splitlines(keepends=True)
    out: list[str] = []
    current_table: str | None = None
    triple_quote: str | None = None
    bracket_depth = 0
    bmod_updates = 0
    skill_updates = 0

    for line in lines:
        if triple_quote is None and bracket_depth == 0:
            header_match = TABLE_HEADER_RE.match(line)
            if header_match:
                current_table = header_match.group(2).strip()
                out.append(line)
                continue
            if current_table == "bmod":
                m = UPDATE_SOURCE_RE.match(line)
                if m:
                    out.append(f'{m.group("head")}"{target}"{m.group("tail")}')
                    bmod_updates += 1
                    continue
            elif current_table == "skill":
                m = SKILL_SOURCE_RE.match(line)
                if m:
                    out.append(f'{m.group("head")}"{target}"{m.group("tail")}')
                    skill_updates += 1
                    continue
        triple_quote, bracket_depth = _scan_toml_line_state(line, triple_quote, bracket_depth)
        out.append(line)

    rewritten = "".join(out)
    new_data = tomllib.loads(rewritten)

    expected = copy.deepcopy(orig_data)
    if isinstance(expected.get("bmod"), dict) and "update_source" in expected["bmod"]:
        if orig_data["bmod"]["update_source"] != expected_source or bmod_updates != 1:
            fail(f"{label}: expected exactly one [bmod].update_source = {expected_source!r}")
        expected["bmod"]["update_source"] = target
    if isinstance(expected.get("skill"), dict) and "source" in expected["skill"]:
        if orig_data["skill"]["source"] != expected_source or skill_updates != 1:
            fail(f"{label}: expected exactly one [skill].source = {expected_source!r}")
        expected["skill"]["source"] = target

    if new_data != expected:
        fail(f"{label}: rewriting bmod.toml changed unexpected keys")
    return rewritten


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _render_plugin_readme(spec: PluginSpec, version: str, skill_names: list[str]) -> str:
    lines = [
        f"# {spec.display_name}",
        "",
        f"{spec.long_description}",
        "",
        f"- **Plugin:** `{spec.name}` (`{version}`)",
        f"- **Modules bundled:** {', '.join(f'`{m}`' for m in spec.modules)}",
        f"- **Repository:** [{spec.repository}]({spec.repository})",
        "",
    ]
    if spec.requires_note:
        lines.extend(["## Prerequisites", "", spec.requires_note, ""])
    if spec.marketplace:
        lines.extend([
            "## Install",
            "",
            "```bash",
            f"claude plugin install {spec.name} --marketplace bmad-code-org/bmad-plugins",
            "```",
            "",
            "Or inside Claude Code: `/plugin marketplace add bmad-code-org/bmad-plugins`, then `/plugin install "
            f"{spec.name}@bmad`.",
            "",
        ])
    lines.extend([
        "## Setup",
        "",
        "Make sure [uv](https://docs.astral.sh/uv/) (Python 3.11+) is installed, then run `/bmad setup` in your project.",
        "",
        f"## Included Skills ({len(skill_names)})",
        "",
        *[f"- `{name}`" for name in skill_names],
        "",
    ])
    return "\n".join(lines)


def _bundle_version(discovered_modules: list[DiscoveredModule], spec: PluginSpec) -> str:
    versions = {mod.version for mod in discovered_modules}
    if len(versions) != 1:
        detail = ", ".join(f"{mod.code}={mod.version!r}" for mod in discovered_modules)
        fail(f"plugin {spec.name!r} modules disagree on version: {detail}")
    return discovered_modules[0].version


def _write_plugin_manifests(
    plugin_root: Path,
    spec: PluginSpec,
    version: str,
    skill_names: list[str],
    *,
    has_icon: bool,
) -> None:
    author = {"name": AUTHOR_NAME}

    # Claude Code & Anthropic Official Directory (.claude-plugin/plugin.json)
    # Claude directory auto-discovers `assets/icon.png` without needing extra manifest keys.
    _write_json(
        plugin_root / ".claude-plugin" / "plugin.json",
        {
            "name": spec.name,
            "description": spec.description,
            "version": version,
            "author": author,
            "homepage": spec.homepage,
            "repository": spec.repository,
            "license": "MIT",
            "keywords": list(spec.keywords),
        },
    )

    # OpenAI Codex / ChatGPT Portal (.codex-plugin/plugin.json)
    codex_interface: dict[str, object] = {
        "displayName": spec.display_name,
        "shortDescription": spec.short_description,
        "longDescription": spec.long_description,
        "developerName": DEVELOPER_NAME,
        "category": spec.category,
        "websiteURL": spec.homepage,
    }
    if has_icon:
        codex_interface["logo"] = "./assets/icon.png"
    _write_json(
        plugin_root / ".codex-plugin" / "plugin.json",
        {
            "name": spec.name,
            "version": version,
            "description": spec.description,
            "author": author,
            "homepage": spec.homepage,
            "repository": spec.repository,
            "license": "MIT",
            "keywords": list(spec.keywords),
            "interface": codex_interface,
            "skills": "./skills/",
        },
    )

    # Cursor (.cursor-plugin/plugin.json)
    cursor_manifest: dict[str, object] = {
        "name": spec.name,
        "displayName": spec.display_name,
        "description": spec.description,
        "version": version,
        "author": author,
        "homepage": spec.homepage,
        "repository": spec.repository,
        "license": "MIT",
        "keywords": list(spec.keywords),
        "skills": "./skills/",
    }
    if has_icon:
        cursor_manifest["logo"] = "./assets/icon.png"
    _write_json(plugin_root / ".cursor-plugin" / "plugin.json", cursor_manifest)

    # Antigravity (.antigravity-plugin/plugin.json)
    agy_manifest: dict[str, object] = {
        "name": spec.name,
        "displayName": spec.display_name,
        "version": version,
        "description": spec.description,
        "suggestedPrompts": list(spec.suggested_prompts),
        "category": spec.category,
        "keywords": list(spec.keywords),
        "author": author,
        "homepage": spec.homepage,
        "repository": spec.repository,
        "license": "MIT",
    }
    if has_icon:
        agy_manifest["logo"] = "assets/icon.png"
    _write_json(plugin_root / ".antigravity-plugin" / "plugin.json", agy_manifest)

    (plugin_root / "README.md").write_text(
        _render_plugin_readme(spec, version, skill_names),
        encoding="utf-8",
    )


def rebuild_plugin(repo_root: Path, spec: PluginSpec, all_modules: dict[str, DiscoveredModule]) -> str:
    discovered = [all_modules[code] for code in spec.modules]
    version = _bundle_version(discovered, spec)

    plugin_root = repo_root / "plugins" / spec.dir_name
    if plugin_root.exists():
        shutil.rmtree(plugin_root)
    plugin_root.mkdir(parents=True)

    skills_dest = plugin_root / "skills"
    skills_dest.mkdir()

    copied_names: list[str] = []
    seen: set[str] = set()
    for mod in discovered:
        for skill_dir in mod.skill_dirs:
            if skill_dir.name in seen:
                fail(f"plugin {spec.name!r}: duplicate skill {skill_dir.name!r}")
            seen.add(skill_dir.name)
            dest_skill = skills_dest / skill_dir.name
            shutil.copytree(skill_dir, dest_skill, ignore=COPY_IGNORE)
            bmod_path = dest_skill / "bmod.toml"
            raw = bmod_path.read_text(encoding="utf-8-sig")
            rewritten = rewrite_bmod_toml(
                raw,
                spec.name,
                mod.expected_source,
                label=f"plugins/{spec.dir_name}/skills/{skill_dir.name}/bmod.toml",
            )
            bmod_path.write_text(rewritten, encoding="utf-8")
            copied_names.append(skill_dir.name)

    icon_src = repo_root / "assets" / "icon.png"
    has_icon = icon_src.is_file()
    if has_icon:
        icon_dest = plugin_root / "assets" / "icon.png"
        icon_dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(icon_src, icon_dest)

    _write_plugin_manifests(plugin_root, spec, version, copied_names, has_icon=has_icon)
    sources_str = ", ".join(dict.fromkeys(mod.source_slug for mod in discovered))
    print(f"plugins/{spec.dir_name}: {len(copied_names)} skills ({sources_str}), version {version}")
    return version


def write_marketplaces(repo_root: Path, versions: dict[str, str]) -> None:
    marketplace_specs = [spec for spec in PLUGINS if spec.marketplace]

    # Claude Code / Copilot CLI / Qwen (.claude-plugin/marketplace.json)
    # Keep top-level fields strictly to schema-recognized keys so `claude plugin validate --strict` passes.
    claude_payload = {
        "name": "bmad",
        "owner": {"name": AUTHOR_NAME},
        "metadata": {
            "description": (
                "Breakthrough Method of Agile Ai Driven Development — modular BMad v7 skills "
                "for software delivery, facilitation, toolsmithing, startups, creative work, and QA."
            ),
        },
        "plugins": [
            {
                "name": spec.name,
                "source": f"./plugins/{spec.dir_name}",
                "description": spec.description,
                "version": versions[spec.name],
                "author": {"name": AUTHOR_NAME},
                "homepage": spec.homepage,
                "repository": spec.repository,
                "license": "MIT",
                "keywords": list(spec.keywords),
                "category": spec.category,
                "strict": True,
            }
            for spec in marketplace_specs
        ],
    }
    _write_json(repo_root / ".claude-plugin" / "marketplace.json", claude_payload)

    # OpenAI Codex (.agents/plugins/marketplace.json)
    codex_payload = {
        "name": "bmad",
        "interface": {"displayName": "BMad"},
        "plugins": [
            {
                "name": spec.name,
                "source": {"source": "local", "path": f"./plugins/{spec.dir_name}"},
                "policy": {"installation": "AVAILABLE", "authentication": "ON_INSTALL"},
                "category": spec.category,
            }
            for spec in marketplace_specs
        ],
    }
    _write_json(repo_root / ".agents" / "plugins" / "marketplace.json", codex_payload)

    # Cursor (.cursor-plugin/marketplace.json)
    cursor_payload = {
        "name": "bmad",
        "owner": {"name": AUTHOR_NAME},
        "plugins": [
            {
                "name": spec.name,
                "source": f"plugins/{spec.dir_name}",
                "description": spec.description,
            }
            for spec in marketplace_specs
        ],
    }
    _write_json(repo_root / ".cursor-plugin" / "marketplace.json", cursor_payload)

    summary = ", ".join(f"{spec.name} {versions[spec.name]}" for spec in marketplace_specs)
    print(f"marketplaces updated: {summary}")


def export_codex_zip(repo_root: Path, spec: PluginSpec, version: str, out_dir: Path) -> Path:
    """Package a rootless Codex/OpenAI portal .zip containing .codex-plugin/, skills/, README.md, LICENSE."""
    plugin_root = repo_root / "plugins" / spec.dir_name
    out_dir.mkdir(parents=True, exist_ok=True)
    zip_path = out_dir / f"{spec.name}-{version}.zip"
    license_file = repo_root / "LICENSE"

    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for file_path in sorted(plugin_root.rglob("*")):
            if not file_path.is_file():
                continue
            rel = file_path.relative_to(plugin_root)
            if rel.parts[0] in ZIP_EXCLUDE_TOP_DIRS:
                continue
            if any(part in {"__pycache__", ".pytest_cache", ".eval-results"} for part in rel.parts):
                continue
            if rel.name == ".DS_Store" or rel.suffix in {".pyc", ".pyo"}:
                continue
            zf.write(file_path, arcname=rel.as_posix())
        if license_file.is_file():
            zf.write(license_file, arcname="LICENSE")

    print(f"zip: {zip_path.relative_to(repo_root) if zip_path.is_relative_to(repo_root) else zip_path}")
    return zip_path


def _load_json(path: Path) -> dict:
    if not path.is_file():
        fail(f"missing {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        fail(f"{path}: invalid JSON: {error}")
        raise AssertionError("unreachable")
    if not isinstance(data, dict):
        fail(f"{path}: expected JSON object")
    return data


def _validate_marketplace_entries(
    path: Path,
    expected_names: list[str],
    source_checker,
) -> dict[str, dict]:
    data = _load_json(path)
    raw_plugins = data.get("plugins")
    if not isinstance(raw_plugins, list):
        fail(f"{path}: plugins must be a list")

    by_name: dict[str, dict] = {}
    for entry in raw_plugins:
        if not isinstance(entry, dict) or not isinstance(entry.get("name"), str) or not entry["name"]:
            fail(f"{path}: each marketplace entry must have a non-empty string name")
        name = entry["name"]
        if name in by_name:
            fail(f"{path}: duplicate marketplace entry {name!r}")
        by_name[name] = entry

    if "bmad" in by_name:
        fail(f"{path}: portal bundle 'bmad' must not appear in marketplace catalog")
    if list(by_name) != expected_names:
        fail(
            f"{path}: plugin entries must be exactly {', '.join(expected_names)}; "
            f"found {', '.join(by_name) or 'none'}"
        )

    specs_by_name = {spec.name: spec for spec in PLUGINS}
    for name, entry in by_name.items():
        source_checker(path, specs_by_name[name], entry)
    return by_name


def validate_repo(repo_root: Path) -> None:
    """Validate checked-in assets, manifests, skill bmod.toml rewrites, and marketplaces offline."""
    if not (repo_root / "LICENSE").is_file():
        fail(f"missing {repo_root / 'LICENSE'}")
    if not (repo_root / "assets" / "icon.png").is_file():
        fail(f"missing {repo_root / 'assets' / 'icon.png'}")

    expected_names = [spec.name for spec in PLUGINS if spec.marketplace]

    def _check_claude_entry(path: Path, spec: PluginSpec, entry: dict) -> None:
        expected_src = f"./plugins/{spec.dir_name}"
        if entry.get("source") != expected_src:
            fail(f"{path}: {spec.name} source must be {expected_src!r}, got {entry.get('source')!r}")

    def _check_codex_entry(path: Path, spec: PluginSpec, entry: dict) -> None:
        expected_src = {"source": "local", "path": f"./plugins/{spec.dir_name}"}
        if entry.get("source") != expected_src:
            fail(f"{path}: {spec.name} source must be {expected_src!r}, got {entry.get('source')!r}")

    def _check_cursor_entry(path: Path, spec: PluginSpec, entry: dict) -> None:
        expected_src = f"plugins/{spec.dir_name}"
        if entry.get("source") != expected_src:
            fail(f"{path}: {spec.name} source must be {expected_src!r}, got {entry.get('source')!r}")

    claude_entries = _validate_marketplace_entries(
        repo_root / ".claude-plugin" / "marketplace.json",
        expected_names,
        _check_claude_entry,
    )
    _validate_marketplace_entries(
        repo_root / ".agents" / "plugins" / "marketplace.json",
        expected_names,
        _check_codex_entry,
    )
    _validate_marketplace_entries(
        repo_root / ".cursor-plugin" / "marketplace.json",
        expected_names,
        _check_cursor_entry,
    )

    seen_marketplace_skills: dict[str, str] = {}
    manifest_relpaths = (
        ".claude-plugin/plugin.json",
        ".codex-plugin/plugin.json",
        ".cursor-plugin/plugin.json",
        ".antigravity-plugin/plugin.json",
    )

    for spec in ALL_SPECS:
        plugin_root = repo_root / "plugins" / spec.dir_name
        if not plugin_root.is_dir():
            fail(f"missing plugin directory {plugin_root}")
        for required_file in ("README.md", "assets/icon.png"):
            if not (plugin_root / required_file).is_file():
                fail(f"plugins/{spec.dir_name}: missing {required_file}")

        versions_seen: dict[str, str] = {}
        for relpath in manifest_relpaths:
            mpath = plugin_root / relpath
            mdata = _load_json(mpath)
            if mdata.get("name") != spec.name:
                fail(f"{mpath}: name must be {spec.name!r}, got {mdata.get('name')!r}")
            version = mdata.get("version")
            if not isinstance(version, str) or not version.strip():
                fail(f"{mpath}: version must be a non-empty string")
            if mdata.get("homepage") != spec.homepage:
                fail(f"{mpath}: homepage must be {spec.homepage!r}, got {mdata.get('homepage')!r}")
            if mdata.get("repository") != spec.repository:
                fail(f"{mpath}: repository must be {spec.repository!r}, got {mdata.get('repository')!r}")
            versions_seen[relpath] = version

        if len(set(versions_seen.values())) != 1:
            detail = ", ".join(f"{k}={v!r}" for k, v in versions_seen.items())
            fail(f"plugins/{spec.dir_name}: manifests disagree on version: {detail}")
        plugin_version = next(iter(versions_seen.values()))

        if spec.marketplace:
            mp_version = claude_entries[spec.name].get("version")
            if mp_version != plugin_version:
                fail(
                    f".claude-plugin/marketplace.json: {spec.name} version {mp_version!r} "
                    f"does not match plugin version {plugin_version!r}"
                )

        skills_dir = plugin_root / "skills"
        if not skills_dir.is_dir():
            fail(f"plugins/{spec.dir_name}: missing skills/ directory")
        skill_folders = sorted(p for p in skills_dir.iterdir() if p.is_dir())
        if not skill_folders:
            fail(f"plugins/{spec.dir_name}: skills/ directory is empty")

        expected_plugin_source = f"plugin:{spec.name}"
        for skill_dir in skill_folders:
            if not (skill_dir / "SKILL.md").is_file():
                fail(f"plugins/{spec.dir_name}/skills/{skill_dir.name}: missing SKILL.md")
            bmod_path = skill_dir / "bmod.toml"
            if not bmod_path.is_file():
                fail(f"plugins/{spec.dir_name}/skills/{skill_dir.name}: missing bmod.toml")
            bmod_data = _load_toml(bmod_path, f"plugins/{spec.dir_name}/skills/{skill_dir.name}")
            bmod_tbl = bmod_data.get("bmod")
            skill_tbl = bmod_data.get("skill")
            if not isinstance(bmod_tbl, dict) and not isinstance(skill_tbl, dict):
                fail(f"{bmod_path}: must contain [bmod] and/or [skill]")
            if isinstance(bmod_tbl, dict) and bmod_tbl.get("update_source") != expected_plugin_source:
                fail(
                    f"{bmod_path}: [bmod].update_source must be {expected_plugin_source!r}, "
                    f"got {bmod_tbl.get('update_source')!r}"
                )
            if isinstance(skill_tbl, dict) and ("source" in skill_tbl or not isinstance(bmod_tbl, dict)):
                if skill_tbl.get("source") != expected_plugin_source:
                    fail(
                        f"{bmod_path}: [skill].source must be {expected_plugin_source!r}, "
                        f"got {skill_tbl.get('source')!r}"
                    )

            if spec.marketplace:
                prior = seen_marketplace_skills.get(skill_dir.name)
                if prior is not None:
                    fail(
                        f"duplicate skill {skill_dir.name!r} across marketplace plugins "
                        f"{prior!r} and {spec.name!r}"
                    )
                seen_marketplace_skills[skill_dir.name] = spec.name

    print(
        f"validated {len(ALL_SPECS)} plugins ({len(seen_marketplace_skills)} modular skills, "
        "0 marketplace overlaps) and 3 marketplaces"
    )


def _resolve_source_repo(tmp_dir: Path, slug: str, override: str | None) -> Path:
    if override is not None:
        candidate = Path(override).expanduser()
        if candidate.is_dir():
            return candidate.resolve()
    url = override or clone_url(slug)
    dest = tmp_dir / slug.replace("/", "_")
    clone = subprocess.run(
        ["git", "clone", "--quiet", "--depth", "1", url, str(dest)],
        capture_output=True,
        text=True,
    )
    if clone.returncode != 0:
        fail(f"git clone {url} failed: {clone.stderr.strip()}")
    return dest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--source",
        action="append",
        default=[],
        metavar="SLUG=URL_OR_PATH",
        help="use a local directory or alternate git URL for SLUG instead of GitHub main (repeatable)",
    )
    parser.add_argument(
        "--zip",
        action="store_true",
        help="also build clean rootless Codex/OpenAI portal .zip packages under dist/",
    )
    parser.add_argument(
        "--only",
        default="",
        help="comma-separated plugin names or dirs to rebuild (skips rewriting root marketplace manifests)",
    )
    parser.add_argument(
        "--validate",
        action="store_true",
        help="validate checked-in plugins, manifests, and marketplaces offline without cloning",
    )
    args = parser.parse_args(argv)

    if args.validate:
        validate_repo(REPO_ROOT)
        return 0

    source_map = {spec.slug: spec for spec in SOURCES}
    overrides: dict[str, str] = {}
    for item in args.source:
        slug, sep, url = item.partition("=")
        if not sep or slug not in source_map:
            fail(f"--source wants SLUG=URL_OR_PATH with SLUG in {', '.join(source_map)}; got {item!r}")
        overrides[slug] = url

    selected: tuple[PluginSpec, ...] = ALL_SPECS
    partial = bool(args.only.strip())
    if partial:
        wanted = {item.strip() for item in args.only.split(",") if item.strip()}
        selected = tuple(spec for spec in ALL_SPECS if spec.name in wanted or spec.dir_name in wanted)
        missing = wanted - {s.name for s in selected} - {s.dir_name for s in selected}
        if missing:
            fail(f"unknown --only entries: {', '.join(sorted(missing))}")

    needed_modules = {code for spec in selected for code in spec.modules}
    needed_sources = [spec for spec in SOURCES if any(m in needed_modules for m in spec.modules)]

    all_modules: dict[str, DiscoveredModule] = {}
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        for src_spec in needed_sources:
            checkout = _resolve_source_repo(tmp_dir, src_spec.slug, overrides.get(src_spec.slug))
            all_modules.update(collect_modules(checkout, src_spec))

        versions: dict[str, str] = {}
        for spec in selected:
            versions[spec.name] = rebuild_plugin(REPO_ROOT, spec, all_modules)

        if not partial:
            write_marketplaces(REPO_ROOT, versions)

        if args.zip:
            for spec in selected:
                export_codex_zip(REPO_ROOT, spec, versions[spec.name], DIST_DIR)

    return 0


if __name__ == "__main__":
    sys.exit(main())
