#!/usr/bin/env python3
"""Rebuild, package, and validate BMad multi-platform plugins from v7 source repos.

Clones (or reads locally via `--source`) each skill source repository, discovers
v7 modules from their `bmod.toml` records, copies each plugin's skill folders
with `[bmod].update_source` and `[skill].source` rewritten to `plugin:<name>`
and each `required_skills` / `recommended_skills` source rewritten to the
marketplace plugin that ships that skill, rewrites each module catalog entry's
`source` to the marketplace plugin that ships that module, stamps per-platform manifests
(Claude Code, OpenAI Codex, Cursor, Antigravity),
updates the three root marketplace indexes, and optionally exports and validates
clean rootless `.zip` archives under `dist/` for OpenAI Plugin Portal uploads.

Stdlib only (Python 3.11+). Usage:
  python3 release.py [--source SLUG=URL_OR_PATH ...] [--zip] [--only NAME,...]
  python3 release.py --validate
  python3 release.py --zip-existing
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
from typing import Any, NoReturn

REPO_ROOT = Path(__file__).resolve().parent
CATALOG_REL = Path("catalog.toml")
LICENSE_REL = Path("LICENSE")
TRADEMARK_REL = Path("TRADEMARK.md")
ICON_REL = Path("assets/icon.png")
DIST_REL = Path("dist")
# Module catalog the BMad Agent offers modules from (`modules.py catalog`), relative to a plugin root.
MODULE_CATALOG_REL = Path("skills/bmad/assets/modules.toml")

CLAUDE_MP_REL = Path(".claude-plugin/marketplace.json")
CODEX_MP_REL = Path(".agents/plugins/marketplace.json")
CURSOR_MP_REL = Path(".cursor-plugin/marketplace.json")

ROOT_PLUGIN_REL = Path("plugin.json")
CLAUDE_PLUGIN_REL = Path(".claude-plugin/plugin.json")
CODEX_PLUGIN_REL = Path(".codex-plugin/plugin.json")
CURSOR_PLUGIN_REL = Path(".cursor-plugin/plugin.json")
AGY_PLUGIN_REL = Path(".antigravity-plugin/plugin.json")

IGNORED_DIR_NAMES = frozenset({
    "__pycache__",
    ".pytest_cache",
    ".eval-results",
    ".ruff_cache",
    ".venv",
    "node_modules",
    ".git",
})
IGNORED_FILE_NAMES = frozenset({".DS_Store"})
IGNORED_SUFFIXES = frozenset({".pyc", ".pyo"})
ZIP_EXCLUDE_TOP_DIRS = frozenset({".claude-plugin", ".cursor-plugin", ".antigravity-plugin"})
ZIP_FIXED_DT = (2026, 1, 1, 0, 0, 0)

OPENAI_SCHEMA = "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json"
AGENT_PLUGINS_ROOT_KEYS = frozenset({
    "$schema",
    "name",
    "version",
    "description",
    "author",
    "homepage",
    "repository",
    "license",
    "keywords",
    "extensions",
})
MAX_DISPLAY_NAME = 30
MAX_SHORT_DESCRIPTION = 30
MAX_LONG_DESCRIPTION = 4000
MAX_PROMPT_LEN = 128
MAX_PROMPTS = 3

REQUIREMENT_TABLES = ("bmod", "skill")
REQUIREMENT_FIELDS = ("required_skills", "recommended_skills")
_REQUIREMENT_KEY_RE = re.compile(r"(required_skills|recommended_skills)[ \t]*=")
_ROOT_REQUIREMENT_KEY_RE = re.compile(r"(bmod|skill)[ \t]*\.[ \t]*(required_skills|recommended_skills)[ \t]*=")
_SOURCE_KEY_RE = re.compile(r"(?<![A-Za-z0-9_.-])source[ \t]*=[ \t]*")
_GITHUB_SLUG_RE = re.compile(r"^github:([^/]+/[^/]+)")

IDENT_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
SEMVER_RE = re.compile(
    r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-([0-9A-Za-z.-]+))?(?:\+[0-9A-Za-z.-]+)?$"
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
    short_description: str
    description: str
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
class Catalog:
    meta: dict[str, str]
    sources: tuple[SourceSpec, ...]
    plugins: tuple[PluginSpec, ...]
    portal_bundles: tuple[PluginSpec, ...]

    @property
    def all_specs(self) -> tuple[PluginSpec, ...]:
        return (*self.plugins, *self.portal_bundles)


@dataclass(frozen=True)
class DiscoveredModule:
    code: str
    version: str
    source_slug: str
    expected_source: str
    record_dir: Path
    skill_dirs: tuple[Path, ...]


def fail(message: str) -> NoReturn:
    """Print error message to stderr and exit non-zero."""
    print(f"error: {message}", file=sys.stderr)
    sys.exit(1)


def is_ignored_relpath(rel: Path) -> bool:
    """Return True for cache, VCS, virtualenv, or OS junk paths."""
    return (
        any(part in IGNORED_DIR_NAMES for part in rel.parts[:-1])
        or rel.name in IGNORED_DIR_NAMES
        or rel.name in IGNORED_FILE_NAMES
        or rel.suffix in IGNORED_SUFFIXES
    )


def _copytree_ignore(_directory: str, names: list[str]) -> set[str]:
    return {
        name
        for name in names
        if name in IGNORED_DIR_NAMES or name in IGNORED_FILE_NAMES or Path(name).suffix in IGNORED_SUFFIXES
    }


def _load_toml(path: Path, label: str) -> dict[str, Any]:
    if not path.is_file():
        fail(f"missing {path}")
    try:
        return tomllib.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, tomllib.TOMLDecodeError) as error:
        fail(f"{label}: cannot parse {path.name}: {error}")


def _load_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        fail(f"missing {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        fail(f"{path}: invalid JSON: {error}")
    if not isinstance(data, dict):
        fail(f"{path}: expected JSON object")
    return data


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _require_str(raw: dict[str, Any], key: str, label: str) -> str:
    val = raw.get(key)
    if not isinstance(val, str) or not val.strip():
        fail(f"{label}: {key!r} must be a non-empty string")
    return val


def _require_str_list(raw: dict[str, Any], key: str, label: str) -> tuple[str, ...]:
    val = raw.get(key)
    if not isinstance(val, list) or not val or not all(isinstance(x, str) and x.strip() for x in val):
        fail(f"{label}: {key!r} must be a non-empty list of strings")
    return tuple(val)


def _parse_plugin_spec(raw: dict[str, Any], *, marketplace: bool, label: str) -> PluginSpec:
    if not isinstance(raw, dict):
        fail(f"{label}: plugin entry must be a TOML table")
    spec = PluginSpec(
        dir_name=_require_str(raw, "dir_name", label),
        name=_require_str(raw, "name", label),
        display_name=_require_str(raw, "display_name", label),
        short_description=_require_str(raw, "short_description", label),
        description=_require_str(raw, "description", label),
        long_description=_require_str(raw, "long_description", label),
        category=_require_str(raw, "category", label),
        keywords=_require_str_list(raw, "keywords", label),
        suggested_prompts=_require_str_list(raw, "suggested_prompts", label),
        homepage=_require_str(raw, "homepage", label),
        repository=_require_str(raw, "repository", label),
        modules=_require_str_list(raw, "modules", label),
        requires_note=str(raw.get("requires_note", "")),
        marketplace=marketplace,
    )
    for ident_key, ident_val in (("dir_name", spec.dir_name), ("name", spec.name)):
        if not IDENT_RE.match(ident_val):
            fail(f"{label} ({spec.name}): invalid {ident_key} {ident_val!r}")
    if len(spec.display_name) > MAX_DISPLAY_NAME:
        fail(f"{label} ({spec.name}): display_name exceeds {MAX_DISPLAY_NAME} chars")
    if len(spec.short_description) > MAX_SHORT_DESCRIPTION:
        fail(f"{label} ({spec.name}): short_description must be <= {MAX_SHORT_DESCRIPTION} chars")
    if len(spec.long_description) > MAX_LONG_DESCRIPTION:
        fail(f"{label} ({spec.name}): long_description exceeds {MAX_LONG_DESCRIPTION} chars")
    if len(spec.suggested_prompts) > MAX_PROMPTS:
        fail(f"{label} ({spec.name}): suggested_prompts must have <= {MAX_PROMPTS} entries")
    for prompt in spec.suggested_prompts:
        if len(prompt) > MAX_PROMPT_LEN or "@" in prompt:
            fail(f"{label} ({spec.name}): invalid prompt {prompt!r}")
    return spec


def load_catalog(catalog_path: Path | None = None) -> Catalog:
    """Load and validate catalog.toml."""
    path = catalog_path or (REPO_ROOT / CATALOG_REL)
    data = _load_toml(path, str(path))
    raw_meta = data.get("meta")
    if not isinstance(raw_meta, dict):
        fail(f"{path}: missing [meta] table")
    required_meta = (
        "author_name",
        "developer_name",
        "license",
        "marketplace_name",
        "marketplace_display_name",
        "marketplace_description",
    )
    meta = {k: _require_str(raw_meta, k, f"{path}:[meta]") for k in required_meta}

    raw_sources = data.get("sources")
    if not isinstance(raw_sources, list) or not raw_sources:
        fail(f"{path}: missing [[sources]] list")
    sources: list[SourceSpec] = []
    for idx, raw in enumerate(raw_sources):
        if not isinstance(raw, dict) or not isinstance(raw.get("grouped"), bool):
            fail(f"{path}: [[sources]][{idx}] requires table with boolean 'grouped'")
        sources.append(
            SourceSpec(
                slug=_require_str(raw, "slug", f"{path}:sources[{idx}]"),
                modules=_require_str_list(raw, "modules", f"{path}:sources[{idx}]"),
                grouped=raw["grouped"],
            )
        )

    plugins = tuple(_parse_plugin_spec(p, marketplace=True, label=f"{path}:plugins") for p in data.get("plugins", []))
    bundles = tuple(_parse_plugin_spec(p, marketplace=False, label=f"{path}:portal_bundles") for p in data.get("portal_bundles", []))
    if not plugins or not bundles:
        fail(f"{path}: expected non-empty plugins and portal_bundles tables")

    all_specs = (*plugins, *bundles)
    if len({s.name for s in all_specs}) != len(all_specs):
        fail(f"{path}: duplicate plugin 'name' entries")
    if len({s.dir_name for s in all_specs}) != len(all_specs):
        fail(f"{path}: duplicate plugin 'dir_name' entries")

    source_modules = {m for s in sources for m in s.modules}
    for spec in all_specs:
        unknown = [m for m in spec.modules if m not in source_modules]
        if unknown:
            fail(f"{path} ({spec.name}): unknown module(s): {', '.join(unknown)}")
    for bundle in bundles:
        for mod_code in bundle.modules:
            if not any(p.modules == (mod_code,) for p in plugins):
                fail(f"{path} ({bundle.name}): bundled module {mod_code!r} lacks a modular plugin")

    return Catalog(meta=meta, sources=tuple(sources), plugins=plugins, portal_bundles=bundles)


def _has_skill_marker(folder: Path) -> bool:
    return (folder / "SKILL.md").is_file() or (folder / "bmod.toml").is_file()


def _discover_skill_folders(skills_root: Path, *, grouped: bool) -> list[Path]:
    folders: list[Path] = []
    for top in sorted(p for p in skills_root.iterdir() if p.is_dir()):
        if _has_skill_marker(top):
            folders.append(top)
        elif grouped:
            folders.extend(child for child in sorted(p for p in top.iterdir() if p.is_dir()) if _has_skill_marker(child))
    return folders


def collect_modules(repo_root: Path, spec: SourceSpec) -> dict[str, DiscoveredModule]:
    """Discover and validate all expected v7 modules inside one source repository."""
    skills_root = repo_root / "skills"
    if not skills_root.is_dir():
        fail(f"{spec.slug}: missing skills/ directory")

    discovered = _discover_skill_folders(skills_root, grouped=spec.grouped)
    by_name: dict[str, Path] = {}
    parsed: dict[str, dict[str, Any]] = {}
    for folder in discovered:
        if folder.name in by_name:
            fail(f"{spec.slug}: duplicate skill folder name {folder.name!r}")
        if not (folder / "SKILL.md").is_file():
            fail(f"{spec.slug}/{folder.relative_to(repo_root).as_posix()}: missing SKILL.md")
        parsed[folder.name] = _load_toml(folder / "bmod.toml", f"{spec.slug}/{folder.name}")
        by_name[folder.name] = folder

    modules: dict[str, DiscoveredModule] = {}
    claimed: set[str] = set()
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
        if not isinstance(version, str) or not SEMVER_RE.match(version.strip()):
            fail(f"{spec.slug}/{folder_name}: [bmod].version must be SemVer, got {version!r}")
        rel_parent = folder.parent.relative_to(repo_root).as_posix()
        expected_source = f"github:{spec.slug}/{rel_parent}"
        if update_src != expected_source:
            fail(f"{spec.slug}/{folder_name}: [bmod].update_source must be {expected_source!r}, got {update_src!r}")
        if code not in spec.modules:
            fail(f"{spec.slug}/{folder_name}: unexpected module code {code!r}")
        if code in modules:
            fail(f"{spec.slug}: duplicate module code {code!r}")

        listed = bmod.get("skills")
        if listed is None:
            if not isinstance(data.get("skill"), dict):
                fail(f"{spec.slug}/{folder_name}: [bmod] without skills list must also define [skill]")
            member_names = [folder_name]
        elif isinstance(listed, list) and listed and all(isinstance(item, str) and item for item in listed):
            member_names = list(dict.fromkeys(listed))
        else:
            fail(f"{spec.slug}/{folder_name}: [bmod].skills must be a non-empty list of non-empty strings")

        skill_dirs: list[Path] = [folder]
        claimed.add(folder_name)
        for member_name in member_names:
            member_dir = by_name.get(member_name)
            if member_dir is None:
                fail(f"{spec.slug}/{folder_name}: lists missing skill {member_name!r}")
            if spec.grouped and member_dir.parent != folder.parent:
                fail(f"{spec.slug}/{folder_name}: member {member_name!r} is outside group {folder.parent.name!r}")
            claimed.add(member_name)
            if member_name == folder_name:
                continue
            member_skill = parsed[member_name].get("skill")
            if not isinstance(member_skill, dict):
                fail(f"{spec.slug}/{member_name}: missing [skill] table")
            if member_skill.get("bmod") != folder_name:
                fail(f"{spec.slug}/{member_name}: [skill].bmod must be {folder_name!r}, got {member_skill.get('bmod')!r}")
            if member_skill.get("source") != expected_source:
                fail(f"{spec.slug}/{member_name}: [skill].source must be {expected_source!r}, got {member_skill.get('source')!r}")
            skill_dirs.append(member_dir)

        modules[code] = DiscoveredModule(
            code=code,
            version=version,
            source_slug=spec.slug,
            expected_source=expected_source,
            record_dir=folder,
            skill_dirs=tuple(skill_dirs),
        )

    orphans = sorted(set(by_name) - claimed)
    if orphans:
        fail(f"{spec.slug}: orphan skill folder(s) not listed by any [bmod]: {', '.join(orphans)}")
    missing = [code for code in spec.modules if code not in modules]
    if missing:
        fail(f"{spec.slug}: missing expected modules: {', '.join(missing)}")
    return modules


def _scan_toml_line_state(line: str, triple_quote: str | None, bracket_depth: int) -> tuple[str | None, int]:
    """Track multiline triple-quoted strings (including 4/5-quote closers) and brackets."""
    i = 0
    n = len(line)
    in_single = False
    in_double = False
    while i < n:
        ch = line[i]
        if triple_quote is not None:
            if triple_quote == '"""' and ch == "\\":
                i += 2
                continue
            if ch == triple_quote[0]:
                run = 1
                while i + run < n and line[i + run] == ch:
                    run += 1
                if run >= 3:
                    triple_quote = None
                i += run
                continue
            i += 1
            continue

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


def _decode_table_header(line: str) -> str | None:
    """Return top-level single table name (`'bmod'` or `'skill'`) or None for others / [[arrays]]."""
    if line.lstrip(" \t").startswith("[["):
        return None
    try:
        probe = tomllib.loads(f"{line.rstrip()}\n__k__ = 1\n")
    except tomllib.TOMLDecodeError:
        return None
    if len(probe) == 1:
        key, child = next(iter(probe.items()))
        if child == {"__k__": 1}:
            return key
    return None


def _string_literal_end(rhs: str) -> int | None:
    """Return index immediately after a single-line TOML string literal at start of `rhs`."""
    n = len(rhs)
    if rhs.startswith('"""') or rhs.startswith("'''"):
        quote = rhs[0]
        i = 3
        while i < n:
            if quote == '"' and rhs[i] == "\\":
                i += 2
                continue
            if rhs[i] == quote:
                run = 1
                while i + run < n and rhs[i + run] == quote:
                    run += 1
                i += run
                if run >= 3:
                    return i
                continue
            i += 1
        return None
    if rhs.startswith('"'):
        i = 1
        while i < n:
            if rhs[i] == "\\":
                i += 2
                continue
            if rhs[i] == '"':
                return i + 1
            i += 1
        return None
    if rhs.startswith("'"):
        end = rhs.find("'", 1)
        return end + 1 if end != -1 else None
    return None


def _rewrite_source_assignment(
    line: str, current_table: str | None, *, at_root: bool, target: str
) -> tuple[str, str] | None:
    """If `line` assigns `[bmod].update_source` or `[skill].source`, return `(kind, rewritten_line)`."""
    stripped = line.lstrip(" \t")
    if not stripped or stripped[0] in {"#", "["} or "=" not in stripped:
        return None
    try:
        parsed_line = tomllib.loads(line)
    except tomllib.TOMLDecodeError:
        return None

    kind: str | None = None
    if current_table == "bmod" and set(parsed_line) == {"update_source"}:
        kind = "bmod"
    elif current_table == "skill" and set(parsed_line) == {"source"}:
        kind = "skill"
    elif at_root:
        if isinstance(parsed_line.get("bmod"), dict) and set(parsed_line["bmod"]) == {"update_source"}:
            kind = "bmod"
        elif isinstance(parsed_line.get("skill"), dict) and set(parsed_line["skill"]) == {"source"}:
            kind = "skill"
    if kind is None:
        return None
    new_line = _replace_assigned_string(line, target)
    return None if new_line is None else (kind, new_line)


def _replace_assigned_string(line: str, target: str) -> str | None:
    """Replace the single-line string literal assigned on `line` with `"<target>"`, keeping the rest."""
    eq_idx = line.find("=")
    ws_end = eq_idx + 1
    while ws_end < len(line) and line[ws_end] in " \t":
        ws_end += 1
    rhs = line[ws_end:]
    lit_end = _string_literal_end(rhs)
    if lit_end is None:
        return None
    return f'{line[:ws_end]}"{target}"{rhs[lit_end:]}'


def _starts_requirement_array(line: str, current_table: str | None, *, at_root: bool) -> bool:
    """True when `line` assigns `required_skills` or `recommended_skills` of `[bmod]` or `[skill]`."""
    stripped = line.lstrip(" \t")
    if current_table in REQUIREMENT_TABLES and _REQUIREMENT_KEY_RE.match(stripped):
        return True
    return at_root and _ROOT_REQUIREMENT_KEY_RE.match(stripped) is not None


def _rewrite_requirement_sources(line: str, targets: dict[str, str]) -> tuple[str, int]:
    """Rewrite each bare `source = "<mapped>"` key outside strings and comments in one line of a requirement array."""
    out: list[str] = []
    rewrites = 0
    i = 0
    n = len(line)
    while i < n:
        ch = line[i]
        if ch == "#" or line.startswith('"""', i) or line.startswith("'''", i):
            # Comments and multiline strings run past this line; leave the remainder untouched.
            out.append(line[i:])
            break
        if ch in "\"'":
            end = _string_literal_end(line[i:])
            if end is None:
                out.append(line[i:])
                break
            out.append(line[i : i + end])
            i += end
            continue
        match = _SOURCE_KEY_RE.match(line, i)
        if match is not None:
            value_start = match.end()
            end = _string_literal_end(line[value_start:])
            if end is not None:
                literal = line[value_start : value_start + end]
                value = tomllib.loads(f"v = {literal}\n")["v"]
                out.append(line[i:value_start])
                if value in targets:
                    out.append(f'"plugin:{targets[value]}"')
                    rewrites += 1
                else:
                    out.append(literal)
                i = value_start + end
                continue
        out.append(ch)
        i += 1
    return "".join(out), rewrites


def requirement_entries(data: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """Every `required_skills` / `recommended_skills` inline table that carries a `source`, with its field path."""
    entries: list[tuple[str, dict[str, Any]]] = []
    for table_name in REQUIREMENT_TABLES:
        table = data.get(table_name)
        if not isinstance(table, dict):
            continue
        for field in REQUIREMENT_FIELDS:
            value = table.get(field)
            if not isinstance(value, list):
                continue
            for index, entry in enumerate(value):
                if isinstance(entry, dict) and "source" in entry:
                    entries.append((f"[{table_name}].{field}[{index}]", entry))
    return entries


def rewrite_bmod_toml(
    original: str,
    plugin_name: str,
    expected_source: str,
    label: str = "bmod.toml",
    requirement_targets: dict[str, str] | None = None,
) -> str:
    """Rewrite own sources to `plugin:<plugin_name>` and requirement sources via `requirement_targets`.

    `[bmod].update_source` and `[skill].source` become `plugin:<plugin_name>`. Each
    `required_skills` / `recommended_skills` entry source becomes `plugin:<name>` for the
    plugin `requirement_targets` maps it to; a source it does not map fails the build.
    Comments and layout are preserved, and the result is proven to change nothing else.
    """
    targets = requirement_targets or {}
    original = original.removeprefix("\ufeff")
    try:
        orig_data = tomllib.loads(original)
    except tomllib.TOMLDecodeError as error:
        fail(f"{label}: invalid TOML: {error}")

    target = f"plugin:{plugin_name}"
    out: list[str] = []
    current_table: str | None = None
    at_root = True
    triple_quote: str | None = None
    bracket_depth = 0
    counts = {"bmod": 0, "skill": 0, "requirement": 0}
    in_requirements = False

    for line in original.splitlines(keepends=True):
        if in_requirements and triple_quote is None:
            line, rewrites = _rewrite_requirement_sources(line, targets)
            counts["requirement"] += rewrites
            triple_quote, bracket_depth = _scan_toml_line_state(line, triple_quote, bracket_depth)
            in_requirements = bracket_depth > 0
            out.append(line)
            continue
        if triple_quote is None and bracket_depth == 0:
            if _starts_requirement_array(line, current_table, at_root=at_root):
                eq_idx = line.find("=")
                head, rewrites = _rewrite_requirement_sources(line[eq_idx + 1 :], targets)
                line = line[: eq_idx + 1] + head
                counts["requirement"] += rewrites
                triple_quote, bracket_depth = _scan_toml_line_state(line, triple_quote, bracket_depth)
                in_requirements = bracket_depth > 0
                out.append(line)
                continue
            if line.lstrip(" \t").startswith("["):
                at_root = False
                current_table = _decode_table_header(line)
                out.append(line)
                triple_quote, bracket_depth = _scan_toml_line_state(line, triple_quote, bracket_depth)
                continue
            rewritten_line = _rewrite_source_assignment(line, current_table, at_root=at_root, target=target)
            if rewritten_line is not None:
                kind, new_line = rewritten_line
                counts[kind] += 1
                out.append(new_line)
                continue
        triple_quote, bracket_depth = _scan_toml_line_state(line, triple_quote, bracket_depth)
        out.append(line)

    rewritten = "".join(out)
    try:
        new_data = tomllib.loads(rewritten)
    except tomllib.TOMLDecodeError as error:
        fail(f"{label}: rewritten TOML invalid: {error}")

    expected = copy.deepcopy(orig_data)
    if isinstance(expected.get("bmod"), dict) and "update_source" in expected["bmod"]:
        if orig_data["bmod"]["update_source"] != expected_source or counts["bmod"] != 1:
            fail(f"{label}: expected exactly one [bmod].update_source = {expected_source!r}")
        expected["bmod"]["update_source"] = target
    if isinstance(expected.get("skill"), dict) and "source" in expected["skill"]:
        if orig_data["skill"]["source"] != expected_source or counts["skill"] != 1:
            fail(f"{label}: expected exactly one [skill].source = {expected_source!r}")
        expected["skill"]["source"] = target
    expected_rewrites = 0
    for where, entry in requirement_entries(expected):
        source = entry["source"]
        mapped = targets.get(source) if isinstance(source, str) else None
        if mapped is None:
            fail(f"{label}: {where} source {source!r} is not shipped by any plugin in catalog.toml")
        entry["source"] = f"plugin:{mapped}"
        expected_rewrites += 1
    if counts["requirement"] != expected_rewrites:
        fail(f"{label}: rewrote {counts['requirement']} requirement source(s), expected {expected_rewrites}")

    if new_data != expected:
        fail(f"{label}: rewriting bmod.toml changed unexpected keys")
    return rewritten


def _is_modules_entry_header(line: str) -> bool:
    """True when `line` is the `[[modules]]` array-of-tables header that opens a catalog entry."""
    if not line.lstrip(" \t").startswith("[["):
        return False
    try:
        probe = tomllib.loads(f"{line.rstrip()}\n")
    except tomllib.TOMLDecodeError:
        return False
    return probe == {"modules": [{}]}


def module_plugins(catalog: Catalog) -> dict[str, str]:
    """Map each module code to the marketplace plugin that ships it, the one name every built plugin uses."""
    return {code: plugin.name for plugin in catalog.plugins for code in plugin.modules}


def rewrite_module_catalog(original: str, targets: dict[str, str], label: str = "modules.toml") -> str:
    """Rewrite each `[[modules]]` entry's `source` to `plugin:<name>` for the plugin `targets` maps its code to.

    Every entry must carry a string `code` that `targets` maps and a string `source`;
    anything else fails the build. Comments and layout are preserved, and the result
    is proven to change nothing but those `source` values.
    """
    original = original.removeprefix("\ufeff")
    try:
        orig_data = tomllib.loads(original)
    except tomllib.TOMLDecodeError as error:
        fail(f"{label}: invalid TOML: {error}")
    entries = orig_data.get("modules")
    if not isinstance(entries, list) or not entries:
        fail(f"{label}: must define a non-empty [[modules]] list")

    expected = copy.deepcopy(orig_data)
    entry_targets: list[str] = []
    for index, entry in enumerate(expected["modules"]):
        code = entry.get("code")
        if not isinstance(code, str) or not isinstance(entry.get("source"), str):
            fail(f"{label}: modules[{index}] must have a string code and source")
        if code not in targets:
            fail(f"{label}: module {code!r} is not shipped by any plugin in catalog.toml")
        entry_targets.append(f"plugin:{targets[code]}")
        entry["source"] = entry_targets[-1]

    out: list[str] = []
    entry_index = -1
    in_entry = False
    triple_quote: str | None = None
    bracket_depth = 0
    rewrites = [0] * len(entry_targets)
    for line in original.splitlines(keepends=True):
        if triple_quote is None and bracket_depth == 0:
            if line.lstrip(" \t").startswith("["):
                in_entry = _is_modules_entry_header(line)
                if in_entry:
                    entry_index += 1
            elif in_entry and "=" in line:
                try:
                    parsed_line = tomllib.loads(line)
                except tomllib.TOMLDecodeError:
                    parsed_line = {}
                if set(parsed_line) == {"source"} and 0 <= entry_index < len(entry_targets):
                    new_line = _replace_assigned_string(line, entry_targets[entry_index])
                    if new_line is not None:
                        rewrites[entry_index] += 1
                        out.append(new_line)
                        continue
        triple_quote, bracket_depth = _scan_toml_line_state(line, triple_quote, bracket_depth)
        out.append(line)

    if rewrites != [1] * len(entry_targets):
        fail(f"{label}: expected exactly one rewritable source line per [[modules]] entry, found {rewrites}")
    rewritten = "".join(out)
    try:
        new_data = tomllib.loads(rewritten)
    except tomllib.TOMLDecodeError as error:
        fail(f"{label}: rewritten TOML invalid: {error}")
    if new_data != expected:
        fail(f"{label}: rewriting the module catalog changed unexpected keys")
    return rewritten


def _semver_key(version: str) -> tuple[int, int, int, int, tuple[tuple[int, int | str], ...]]:
    match = SEMVER_RE.match(version.strip())
    if not match:
        fail(f"invalid SemVer version {version!r}")
    major, minor, patch, pre = match.groups()
    if pre is None:
        return (int(major), int(minor), int(patch), 1, ())
    pre_parts = tuple((0, int(seg)) if seg.isdigit() else (1, seg) for seg in pre.split("."))
    return (int(major), int(minor), int(patch), 0, pre_parts)


def _resolve_bundle_version(discovered_modules: list[DiscoveredModule]) -> str:
    """Return highest semantic version across bundled modules."""
    if not discovered_modules:
        fail("plugin must bundle at least one module")
    return max((mod.version for mod in discovered_modules), key=_semver_key)


def _render_repo_plugin_readme(spec: PluginSpec, version: str, skill_names: list[str]) -> str:
    lines = [
        f"# {spec.display_name}",
        "",
        spec.long_description,
        "",
        f"- **Plugin:** `{spec.name}` (`{version}`)",
        f"- **Modules bundled:** {', '.join(f'`{m}`' for m in spec.modules)}",
        f"- **Repository:** [{spec.repository}]({spec.repository})",
        "",
    ]
    if spec.requires_note:
        lines.extend(["## Prerequisites", "", spec.requires_note, ""])
    if spec.marketplace:
        setup_cmd = f"`/{spec.name}:bmad setup`" if spec.name == "bmad-core-tools" else "`/bmad-core-tools:bmad setup`"
        lines.extend([
            "## Install",
            "",
            f"- **Claude Code:** `claude plugin install {spec.name} --marketplace bmad-code-org/bmad-plugins` "
            f"(or `/plugin marketplace add bmad-code-org/bmad-plugins` then `/plugin install {spec.name}@bmad`)",
            f"- **GitHub Copilot CLI:** `copilot plugin marketplace add bmad-code-org/bmad-plugins` "
            f"then `copilot plugin install {spec.name}@bmad`",
            "- **OpenAI Codex:** `codex plugin marketplace add bmad-code-org/bmad-plugins`, "
            f"then install `{spec.name}` via `/plugins` in Codex CLI / Codex App",
            f"- **Qwen Code:** `qwen extensions install bmad-code-org/bmad-plugins:{spec.name}`",
            "",
            f"In Claude Code, plugin skills are namespaced as `/<plugin>:<skill>` (for example, `/{spec.name}:...`), "
            "or invoke them naturally by describing what you want.",
            "",
        ])
    else:
        setup_cmd = "`/bmad:bmad setup`"
        lines.extend([
            "## Standalone Install",
            "",
            "This self-contained bundle is intended for official plugin directories and local directory installs "
            "(`agy plugin install ./bmad-plugins/plugins/bmad`, Cursor directory install, or OpenAI portal upload).",
            "",
        ])
    lines.extend([
        "## Setup",
        "",
        "Make sure [uv](https://docs.astral.sh/uv/) (Python 3.11+) is installed, then run BMad setup inside your project "
        f"(ask your agent to set up BMad, or run {setup_cmd} in Claude Code).",
        "",
        f"## Included Skills ({len(skill_names)})",
        "",
        *[f"- `{name}`" for name in skill_names],
        "",
    ])
    return "\n".join(lines)


def _render_portal_zip_readme(spec: PluginSpec, version: str, skill_names: list[str]) -> str:
    """Platform-neutral README packaged inside OpenAI/Codex portal `.zip` archives."""
    lines = [
        f"# {spec.display_name}",
        "",
        spec.long_description,
        "",
        f"- **Plugin:** `{spec.name}` (`{version}`)",
        f"- **Modules bundled:** {', '.join(f'`{m}`' for m in spec.modules)}",
        f"- **Source Repository:** [{spec.repository}]({spec.repository})",
        "",
    ]
    if spec.requires_note:
        lines.extend(["## Prerequisites", "", spec.requires_note, ""])
    lines.extend([
        "## Setup",
        "",
        "Make sure [uv](https://docs.astral.sh/uv/) (Python 3.11+) is installed, then invoke the BMad Agent "
        "(`bmad` setup) in your workspace.",
        "",
        f"## Included Skills ({len(skill_names)})",
        "",
        *[f"- `{name}`" for name in skill_names],
        "",
    ])
    return "\n".join(lines)


def _common_manifest(spec: PluginSpec, version: str, meta: dict[str, str]) -> dict[str, Any]:
    return {
        "name": spec.name,
        "version": version,
        "description": spec.description,
        "author": {"name": meta["author_name"]},
        "homepage": spec.homepage,
        "repository": spec.repository,
        "license": meta["license"],
        "keywords": list(spec.keywords),
    }


def _openai_interface(spec: PluginSpec, meta: dict[str, str]) -> dict[str, Any]:
    return {
        "displayName": spec.display_name,
        "shortDescription": spec.short_description,
        "longDescription": spec.long_description,
        "developerName": meta["developer_name"],
        "category": spec.category,
        "capabilities": ["Interactive"],
        "websiteURL": spec.homepage,
        "defaultPrompt": list(spec.suggested_prompts),
        "logo": "./assets/icon.png",
        "composerIcon": "./assets/icon.png",
    }


def _write_plugin_manifests(
    plugin_root: Path,
    spec: PluginSpec,
    version: str,
    skill_names: list[str],
    meta: dict[str, str],
) -> None:
    common = _common_manifest(spec, version, meta)
    _write_json(plugin_root / CLAUDE_PLUGIN_REL, common)
    _write_json(
        plugin_root / CODEX_PLUGIN_REL,
        {**common, "interface": _openai_interface(spec, meta), "skills": "./skills/"},
    )
    _write_json(
        plugin_root / CURSOR_PLUGIN_REL,
        {**common, "displayName": spec.display_name, "skills": "./skills/", "logo": "./assets/icon.png"},
    )
    _write_json(
        plugin_root / AGY_PLUGIN_REL,
        {
            **common,
            "displayName": spec.display_name,
            "category": spec.category,
            "suggestedPrompts": list(spec.suggested_prompts),
            "logo": "assets/icon.png",
        },
    )
    (plugin_root / "README.md").write_text(_render_repo_plugin_readme(spec, version, skill_names), encoding="utf-8")


def requirement_targets(catalog: Catalog, all_modules: dict[str, DiscoveredModule]) -> dict[str, str]:
    """Map each discovered module's GitHub source to the marketplace plugin that ships that module."""
    owners = module_plugins(catalog)
    targets: dict[str, str] = {}
    for code, mod in sorted(all_modules.items()):
        target = owners.get(code)
        if target is None:
            continue
        prior = targets.setdefault(mod.expected_source, target)
        if prior != target:
            fail(f"source {mod.expected_source!r} is shipped by both {prior!r} and {target!r}")
    return targets


def requirement_source_slugs(modules: list[DiscoveredModule]) -> set[str]:
    """GitHub `owner/repo` slugs named by requirement sources in these modules' skills."""
    slugs: set[str] = set()
    for mod in modules:
        for skill_dir in mod.skill_dirs:
            data = _load_toml(skill_dir / "bmod.toml", f"{mod.source_slug}/{skill_dir.name}")
            for _, entry in requirement_entries(data):
                match = _GITHUB_SLUG_RE.match(str(entry["source"]))
                if match:
                    slugs.add(match.group(1))
    return slugs


def _stage_plugin(
    dest_dir: Path,
    repo_root: Path,
    spec: PluginSpec,
    all_modules: dict[str, DiscoveredModule],
    meta: dict[str, str],
    catalog: Catalog,
) -> str:
    icon_src = repo_root / ICON_REL
    license_src = repo_root / LICENSE_REL
    trademark_src = repo_root / TRADEMARK_REL
    if not icon_src.is_file():
        fail(f"missing {icon_src}")
    if not license_src.is_file():
        fail(f"missing {license_src}")
    if not trademark_src.is_file():
        fail(f"missing {trademark_src}")

    missing_mods = [code for code in spec.modules if code not in all_modules]
    if missing_mods:
        fail(f"plugin {spec.name!r}: missing discovered module(s): {', '.join(missing_mods)}")
    discovered = [all_modules[code] for code in spec.modules]
    version = _resolve_bundle_version(discovered)

    targets = requirement_targets(catalog, all_modules)

    dest_dir.mkdir(parents=True)
    skills_dest = dest_dir / "skills"
    skills_dest.mkdir()

    copied_names: list[str] = []
    seen: set[str] = set()
    for mod in discovered:
        for skill_dir in mod.skill_dirs:
            if skill_dir.name in seen:
                fail(f"plugin {spec.name!r}: duplicate skill {skill_dir.name!r}")
            seen.add(skill_dir.name)
            dest_skill = skills_dest / skill_dir.name
            shutil.copytree(skill_dir, dest_skill, ignore=_copytree_ignore)
            bmod_path = dest_skill / "bmod.toml"
            rewritten = rewrite_bmod_toml(
                bmod_path.read_text(encoding="utf-8-sig"),
                spec.name,
                mod.expected_source,
                label=f"plugins/{spec.dir_name}/skills/{skill_dir.name}/bmod.toml",
                requirement_targets=targets,
            )
            bmod_path.write_text(rewritten, encoding="utf-8")
            copied_names.append(skill_dir.name)

    module_catalog = dest_dir / MODULE_CATALOG_REL
    if module_catalog.is_file():
        module_catalog.write_text(
            rewrite_module_catalog(
                module_catalog.read_text(encoding="utf-8-sig"),
                module_plugins(catalog),
                label=f"plugins/{spec.dir_name}/{MODULE_CATALOG_REL.as_posix()}",
            ),
            encoding="utf-8",
        )

    icon_dest = dest_dir / ICON_REL
    icon_dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(icon_src, icon_dest)
    shutil.copy2(license_src, dest_dir / LICENSE_REL)
    shutil.copy2(trademark_src, dest_dir / TRADEMARK_REL)
    _write_plugin_manifests(dest_dir, spec, version, copied_names, meta)

    sources_str = ", ".join(dict.fromkeys(mod.source_slug for mod in discovered))
    print(f"plugins/{spec.dir_name}: {len(copied_names)} skills ({sources_str}), version {version}")
    return version


def write_marketplaces(repo_root: Path, catalog: Catalog, versions: dict[str, str]) -> None:
    """Write `.claude-plugin`, `.agents/plugins`, and `.cursor-plugin` marketplace indexes."""
    meta = catalog.meta
    specs = catalog.plugins

    claude_payload = {
        "name": meta["marketplace_name"],
        "owner": {"name": meta["author_name"]},
        "metadata": {"description": meta["marketplace_description"]},
        "plugins": [
            {
                **_common_manifest(spec, versions[spec.name], meta),
                "source": f"./plugins/{spec.dir_name}",
                "category": spec.category,
                "strict": True,
            }
            for spec in specs
        ],
    }
    _write_json(repo_root / CLAUDE_MP_REL, claude_payload)

    codex_payload = {
        "name": meta["marketplace_name"],
        "interface": {"displayName": meta["marketplace_display_name"]},
        "plugins": [
            {
                "name": spec.name,
                "source": {"source": "local", "path": f"./plugins/{spec.dir_name}"},
                "policy": {"installation": "AVAILABLE", "authentication": "ON_INSTALL"},
                "category": spec.category,
            }
            for spec in specs
        ],
    }
    _write_json(repo_root / CODEX_MP_REL, codex_payload)

    cursor_payload = {
        "name": meta["marketplace_name"],
        "owner": {"name": meta["author_name"]},
        "plugins": [
            {"name": spec.name, "source": f"plugins/{spec.dir_name}", "description": spec.description}
            for spec in specs
        ],
    }
    _write_json(repo_root / CURSOR_MP_REL, cursor_payload)

    summary = ", ".join(f"{spec.name} {versions[spec.name]}" for spec in specs)
    print(f"marketplaces updated: {summary}")


def _zip_writestr(zf: zipfile.ZipFile, arcname: str, data: bytes, mode: int = 0o644) -> None:
    info = zipfile.ZipInfo(arcname, date_time=ZIP_FIXED_DT)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = mode << 16
    zf.writestr(info, data)


def export_codex_zip(
    repo_root: Path,
    spec: PluginSpec,
    version: str,
    out_dir: Path,
    meta: dict[str, str],
) -> Path:
    """Export a deterministic rootless `.zip` for OpenAI Plugin Portal and Codex uploads."""
    plugin_root = repo_root / "plugins" / spec.dir_name
    license_file = repo_root / LICENSE_REL
    trademark_file = repo_root / TRADEMARK_REL
    if not license_file.is_file():
        fail(f"missing {license_file}")
    if not trademark_file.is_file():
        fail(f"missing {trademark_file}")
    if not plugin_root.is_dir():
        fail(f"missing plugin directory {plugin_root}")

    skills_dir = plugin_root / "skills"
    skill_names = sorted(p.name for p in skills_dir.iterdir() if p.is_dir()) if skills_dir.is_dir() else []

    out_dir.mkdir(parents=True, exist_ok=True)
    zip_path = out_dir / f"{spec.name}-{version}.zip"

    common = _common_manifest(spec, version, meta)
    root_manifest = {
        "$schema": OPENAI_SCHEMA,
        **common,
        "extensions": {"com.openai": {"interface": _openai_interface(spec, meta)}},
    }
    neutral_readme = _render_portal_zip_readme(spec, version, skill_names).encode("utf-8")

    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        _zip_writestr(zf, ROOT_PLUGIN_REL.as_posix(), (json.dumps(root_manifest, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
        _zip_writestr(zf, "README.md", neutral_readme)
        _zip_writestr(zf, "LICENSE", license_file.read_bytes())
        _zip_writestr(zf, TRADEMARK_REL.as_posix(), trademark_file.read_bytes())

        for file_path in sorted(plugin_root.rglob("*")):
            if not file_path.is_file():
                continue
            rel = file_path.relative_to(plugin_root)
            if (
                not rel.parts
                or rel.parts[0] in ZIP_EXCLUDE_TOP_DIRS
                or rel.as_posix() in {"README.md", "LICENSE", TRADEMARK_REL.as_posix(), ROOT_PLUGIN_REL.as_posix()}
            ):
                continue
            if is_ignored_relpath(rel):
                continue
            mode = 0o755 if (file_path.stat().st_mode & 0o111) else 0o644
            _zip_writestr(zf, rel.as_posix(), file_path.read_bytes(), mode=mode)

    validate_zip(zip_path, spec, version, meta)
    print(f"zip: {zip_path.relative_to(repo_root) if zip_path.is_relative_to(repo_root) else zip_path}")
    return zip_path


def _validate_openai_interface(iface: dict[str, Any], spec: PluginSpec, existing_paths: set[str], *, label: str) -> None:
    if iface.get("displayName") != spec.display_name or len(spec.display_name) > MAX_DISPLAY_NAME:
        fail(f"{label}: interface.displayName mismatch or > {MAX_DISPLAY_NAME} chars")
    short = iface.get("shortDescription")
    if not isinstance(short, str) or not short or len(short) > MAX_SHORT_DESCRIPTION:
        fail(f"{label}: interface.shortDescription must be 1..{MAX_SHORT_DESCRIPTION} chars, got {len(str(short))}")
    long_desc = iface.get("longDescription")
    if not isinstance(long_desc, str) or not long_desc or len(long_desc) > MAX_LONG_DESCRIPTION:
        fail(f"{label}: interface.longDescription must be 1..{MAX_LONG_DESCRIPTION} chars")
    prompts = iface.get("defaultPrompt")
    if not isinstance(prompts, list) or not 1 <= len(prompts) <= MAX_PROMPTS or len(set(prompts)) != len(prompts):
        fail(f"{label}: interface.defaultPrompt must contain 1..{MAX_PROMPTS} unique items")
    for p in prompts:
        if not isinstance(p, str) or not p or len(p) > MAX_PROMPT_LEN or "@" in p:
            fail(f"{label}: invalid defaultPrompt entry {p!r}")
    for icon_key in ("logo", "composerIcon"):
        icon_ref = iface.get(icon_key)
        if not isinstance(icon_ref, str) or icon_ref.removeprefix("./") not in existing_paths:
            fail(f"{label}: interface.{icon_key} {icon_ref!r} missing in plugin")


def validate_zip(zip_path: Path, spec: PluginSpec, version: str, meta: dict[str, str]) -> None:
    """Verify Agent Plugins 1.0 schema, Codex fallback, license, README, and hygiene inside `.zip`."""
    if not zip_path.is_file():
        fail(f"missing zip archive {zip_path}")
    with zipfile.ZipFile(zip_path) as zf:
        names = zf.namelist()
        if len(names) != len(set(names)):
            fail(f"{zip_path}: contains duplicate zip entries")
        name_set = set(names)
        for req in (
            ROOT_PLUGIN_REL.as_posix(),
            CODEX_PLUGIN_REL.as_posix(),
            ICON_REL.as_posix(),
            "README.md",
            "LICENSE",
            TRADEMARK_REL.as_posix(),
        ):
            if req not in name_set:
                fail(f"{zip_path}: missing {req}")
        for entry in names:
            rel = Path(entry)
            if not rel.parts or entry.startswith(("./", "/")):
                fail(f"{zip_path}: invalid archive path {entry!r}")
            if rel.parts[0] in ZIP_EXCLUDE_TOP_DIRS:
                fail(f"{zip_path}: forbidden directory entry {entry}")
            if is_ignored_relpath(rel):
                fail(f"{zip_path}: junk/cache entry {entry}")
        if not any(n.startswith("skills/") and n.endswith("/SKILL.md") for n in names):
            fail(f"{zip_path}: missing bundled skills/*/SKILL.md")

        root_json = json.loads(zf.read(ROOT_PLUGIN_REL.as_posix()).decode("utf-8"))
        if set(root_json) != AGENT_PLUGINS_ROOT_KEYS:
            fail(f"{zip_path}: root plugin.json keys mismatch Agent Plugins 1.0 schema: {sorted(set(root_json) ^ AGENT_PLUGINS_ROOT_KEYS)}")
        if root_json.get("$schema") != OPENAI_SCHEMA:
            fail(f"{zip_path}: unexpected root plugin.json $schema")
        expected_common = _common_manifest(spec, version, meta)
        for key, expected_val in expected_common.items():
            if root_json.get(key) != expected_val:
                fail(f"{zip_path}: root plugin.json {key!r} mismatch")

        iface = root_json.get("extensions", {}).get("com.openai", {}).get("interface")
        if not isinstance(iface, dict):
            fail(f"{zip_path}: missing extensions.com.openai.interface")
        _validate_openai_interface(iface, spec, name_set, label=f"{zip_path}:root:plugin.json")

        codex_json = json.loads(zf.read(CODEX_PLUGIN_REL.as_posix()).decode("utf-8"))
        if codex_json.get("skills") != "./skills/" or codex_json.get("version") != version:
            fail(f"{zip_path}: {CODEX_PLUGIN_REL} skills or version mismatch")
        if not isinstance(codex_json.get("interface"), dict):
            fail(f"{zip_path}: {CODEX_PLUGIN_REL} missing interface")
        _validate_openai_interface(codex_json["interface"], spec, name_set, label=f"{zip_path}:{CODEX_PLUGIN_REL}")

        readme_text = zf.read("README.md").decode("utf-8")
        for forbidden in ("claude plugin install", "/plugin marketplace add", "copilot plugin", "qwen extensions"):
            if forbidden in readme_text:
                fail(f"{zip_path}: README.md contains marketplace CLI instructions ({forbidden!r})")


def _validate_marketplace_catalogs(repo_root: Path, catalog: Catalog) -> dict[str, dict[str, Any]]:
    """Validate `.claude-plugin`, `.agents/plugins`, and `.cursor-plugin` marketplace catalogs."""
    meta = catalog.meta
    specs = catalog.plugins
    expected_names = [s.name for s in specs]
    specs_by_name = {s.name: s for s in specs}

    def _index_entries(path: Path, data: dict[str, Any]) -> dict[str, dict[str, Any]]:
        raw = data.get("plugins")
        if not isinstance(raw, list):
            fail(f"{path}: plugins must be a list")
        entries: dict[str, dict[str, Any]] = {}
        for item in raw:
            if not isinstance(item, dict) or not isinstance(item.get("name"), str) or not item["name"]:
                fail(f"{path}: each entry must have a non-empty string name")
            if item["name"] in entries:
                fail(f"{path}: duplicate entry {item['name']!r}")
            entries[item["name"]] = item
        if list(entries) != expected_names:
            fail(f"{path}: entries must be {', '.join(expected_names)}; found {', '.join(entries) or 'none'}")
        return entries

    # Claude marketplace
    claude_path = repo_root / CLAUDE_MP_REL
    claude_data = _load_json(claude_path)
    if (
        claude_data.get("name") != meta["marketplace_name"]
        or claude_data.get("owner") != {"name": meta["author_name"]}
        or claude_data.get("metadata") != {"description": meta["marketplace_description"]}
    ):
        fail(f"{claude_path}: top-level marketplace metadata mismatch")
    claude_entries = _index_entries(claude_path, claude_data)
    for name, entry in claude_entries.items():
        spec = specs_by_name[name]
        if (
            entry.get("source") != f"./plugins/{spec.dir_name}"
            or entry.get("category") != spec.category
            or entry.get("strict") is not True
            or entry.get("description") != spec.description
            or entry.get("license") != meta["license"]
        ):
            fail(f"{claude_path}: entry {name!r} metadata/source/strict mismatch")

    # Codex marketplace
    codex_path = repo_root / CODEX_MP_REL
    codex_data = _load_json(codex_path)
    if (
        codex_data.get("name") != meta["marketplace_name"]
        or codex_data.get("interface") != {"displayName": meta["marketplace_display_name"]}
    ):
        fail(f"{codex_path}: top-level marketplace metadata mismatch")
    for name, entry in _index_entries(codex_path, codex_data).items():
        spec = specs_by_name[name]
        if (
            entry.get("source") != {"source": "local", "path": f"./plugins/{spec.dir_name}"}
            or entry.get("policy") != {"installation": "AVAILABLE", "authentication": "ON_INSTALL"}
            or entry.get("category") != spec.category
        ):
            fail(f"{codex_path}: entry {name!r} metadata/policy/source mismatch")

    # Cursor marketplace
    cursor_path = repo_root / CURSOR_MP_REL
    cursor_data = _load_json(cursor_path)
    if cursor_data.get("name") != meta["marketplace_name"] or cursor_data.get("owner") != {"name": meta["author_name"]}:
        fail(f"{cursor_path}: top-level marketplace metadata mismatch")
    for name, entry in _index_entries(cursor_path, cursor_data).items():
        spec = specs_by_name[name]
        if entry.get("source") != f"plugins/{spec.dir_name}" or entry.get("description") != spec.description:
            fail(f"{cursor_path}: entry {name!r} source/description mismatch")

    return claude_entries


def _validate_skill_frontmatter(skill_md: Path, expected_name: str) -> None:
    lines = skill_md.read_text(encoding="utf-8-sig").splitlines()
    if not lines or lines[0].strip() != "---":
        fail(f"{skill_md}: missing YAML frontmatter")
    end_idx = next((idx for idx, line in enumerate(lines[1:], 1) if line.strip() == "---"), -1)
    if end_idx == -1:
        fail(f"{skill_md}: unterminated YAML frontmatter")

    fm_lines = lines[1:end_idx]
    name_val: str | None = None
    has_desc = False
    for idx, line in enumerate(fm_lines):
        if line.startswith("name:"):
            name_val = line[5:].strip().strip('"').strip("'")
        elif line.startswith("description:"):
            rest = line[12:].strip()
            if rest and rest not in {"|", "|-", "|+", ">", ">-", ">+"}:
                has_desc = True
            else:
                for nxt in fm_lines[idx + 1 :]:
                    if not nxt.strip():
                        continue
                    if not nxt[0].isspace():
                        break
                    has_desc = True
                    break
    if name_val != expected_name:
        fail(f"{skill_md}: frontmatter name {name_val!r} != folder {expected_name!r}")
    if not has_desc:
        fail(f"{skill_md}: frontmatter missing non-empty description")
    if not any(line.strip() for line in lines[end_idx + 1 :]):
        fail(f"{skill_md}: empty skill instruction body")


def _validate_plugin_manifests(
    plugin_root: Path,
    spec: PluginSpec,
    meta: dict[str, str],
    mp_version: str | None,
) -> str:
    manifest_rels = (CLAUDE_PLUGIN_REL, CODEX_PLUGIN_REL, CURSOR_PLUGIN_REL, AGY_PLUGIN_REL)
    loaded: dict[Path, dict[str, Any]] = {}
    versions: set[str] = set()
    existing_paths = {p.relative_to(plugin_root).as_posix() for p in plugin_root.rglob("*") if p.is_file()}

    for rel in manifest_rels:
        mpath = plugin_root / rel
        mdata = _load_json(mpath)
        for key, expected_val in (
            ("name", spec.name),
            ("homepage", spec.homepage),
            ("repository", spec.repository),
            ("license", meta["license"]),
            ("author", {"name": meta["author_name"]}),
            ("description", spec.description),
            ("keywords", list(spec.keywords)),
        ):
            if mdata.get(key) != expected_val:
                fail(f"{mpath}: {key!r} mismatch")
        version = mdata.get("version")
        if not isinstance(version, str) or not SEMVER_RE.match(version.strip()):
            fail(f"{mpath}: invalid SemVer version {version!r}")
        versions.add(version)
        loaded[rel] = mdata

    if len(versions) != 1:
        fail(f"plugins/{spec.dir_name}: platform manifests disagree on version")
    plugin_version = next(iter(versions))
    if mp_version is not None and mp_version != plugin_version:
        fail(f"{CLAUDE_MP_REL}: {spec.name} version {mp_version!r} != plugin version {plugin_version!r}")

    codex_m = loaded[CODEX_PLUGIN_REL]
    if codex_m.get("skills") != "./skills/" or not isinstance(codex_m.get("interface"), dict):
        fail(f"{plugin_root / CODEX_PLUGIN_REL}: invalid skills or interface")
    _validate_openai_interface(codex_m["interface"], spec, existing_paths, label=str(plugin_root / CODEX_PLUGIN_REL))

    cursor_m = loaded[CURSOR_PLUGIN_REL]
    if cursor_m.get("skills") != "./skills/" or cursor_m.get("displayName") != spec.display_name:
        fail(f"{plugin_root / CURSOR_PLUGIN_REL}: invalid skills or displayName")
    if str(cursor_m.get("logo", "")).removeprefix("./") not in existing_paths:
        fail(f"{plugin_root / CURSOR_PLUGIN_REL}: logo missing")

    agy_m = loaded[AGY_PLUGIN_REL]
    if agy_m.get("displayName") != spec.display_name or agy_m.get("suggestedPrompts") != list(spec.suggested_prompts):
        fail(f"{plugin_root / AGY_PLUGIN_REL}: invalid displayName or suggestedPrompts")
    if str(agy_m.get("logo", "")).removeprefix("./") not in existing_paths:
        fail(f"{plugin_root / AGY_PLUGIN_REL}: logo missing")

    return plugin_version


def _validate_requirement_sources(
    refs: list[tuple[Path, str, dict[str, Any]]],
    cat: Catalog,
    plugin_skill_sets: dict[str, set[str]],
) -> None:
    """Each requirement source must be `plugin:<name>` for the one marketplace plugin that ships the skill."""
    marketplace_names = {p.name for p in cat.plugins}
    for skill_dir, where, entry in refs:
        label = f"{skill_dir / 'bmod.toml'}: {where}"
        skill = entry.get("skill")
        source = entry.get("source")
        if not isinstance(source, str) or not source.startswith("plugin:"):
            fail(f"{label} source must be a plugin: source, got {source!r}")
        named = source.removeprefix("plugin:")
        owners = [name for name in sorted(marketplace_names) if skill in plugin_skill_sets.get(name, set())]
        if len(owners) != 1:
            fail(f"{label} skill {skill!r} is shipped by no marketplace plugin")
        expected = owners[0]
        if named != expected:
            fail(f"{label} source must be 'plugin:{expected}' (the plugin that ships {skill!r}), got {source!r}")


def _validate_module_catalog(plugin_root: Path, spec: PluginSpec, cat: Catalog, skill_names: set[str]) -> None:
    """A plugin shipping the BMad Agent must ship its module catalog with every source pointing at a plugin.

    Each entry's source must be `plugin:<name>` for the marketplace plugin that ships that module.
    """
    path = plugin_root / MODULE_CATALOG_REL
    label = f"plugins/{spec.dir_name}/{MODULE_CATALOG_REL.as_posix()}"
    if not path.is_file():
        if MODULE_CATALOG_REL.parts[1] in skill_names:
            fail(f"{label}: missing")
        return
    data = _load_toml(path, label)
    entries = data.get("modules")
    if not isinstance(entries, list) or not entries:
        fail(f"{label}: must define a non-empty [[modules]] list")
    targets = module_plugins(cat)
    for index, entry in enumerate(entries):
        code = entry.get("code") if isinstance(entry, dict) else None
        if code not in targets:
            fail(f"{label}: modules[{index}] code {code!r} is not shipped by any plugin in catalog.toml")
        expected = f"plugin:{targets[code]}"
        if entry.get("source") != expected:
            fail(f"{label}: module {code!r} source must be {expected!r}, got {entry.get('source')!r}")


def validate_repo(repo_root: Path, catalog: Catalog | None = None) -> None:
    """Validate assets, directory hygiene, manifests, skill records, and marketplaces offline."""
    cat = catalog or load_catalog(repo_root / CATALOG_REL)
    if not (repo_root / LICENSE_REL).is_file():
        fail(f"missing {repo_root / LICENSE_REL}")
    if not (repo_root / TRADEMARK_REL).is_file():
        fail(f"missing {repo_root / TRADEMARK_REL}")
    if not (repo_root / ICON_REL).is_file():
        fail(f"missing {repo_root / ICON_REL}")

    plugins_dir = repo_root / "plugins"
    if not plugins_dir.is_dir():
        fail(f"missing {plugins_dir}")
    actual_dirs = {p.name for p in plugins_dir.iterdir() if p.is_dir()}
    expected_dirs = {spec.dir_name for spec in cat.all_specs}
    if actual_dirs != expected_dirs:
        fail(f"plugins/ directories must be exactly {sorted(expected_dirs)}; found {sorted(actual_dirs)}")

    claude_entries = _validate_marketplace_catalogs(repo_root, cat)

    seen_marketplace_skills: dict[str, str] = {}
    plugin_skill_sets: dict[str, set[str]] = {}
    plugin_module_versions: dict[str, dict[str, str]] = {}
    requirement_refs: list[tuple[Path, str, dict[str, Any]]] = []

    for spec in cat.all_specs:
        plugin_root = plugins_dir / spec.dir_name
        for req in ("README.md", LICENSE_REL.as_posix(), TRADEMARK_REL.as_posix(), ICON_REL.as_posix()):
            if not (plugin_root / req).is_file():
                fail(f"plugins/{spec.dir_name}: missing {req}")

        for item in plugin_root.rglob("*"):
            if is_ignored_relpath(item.relative_to(plugin_root)):
                fail(f"plugins/{spec.dir_name}: disallowed cache/junk path {item.relative_to(plugin_root).as_posix()}")

        mp_version = claude_entries[spec.name].get("version") if spec.marketplace else None
        plugin_version = _validate_plugin_manifests(plugin_root, spec, cat.meta, mp_version)

        skills_dir = plugin_root / "skills"
        if not skills_dir.is_dir():
            fail(f"plugins/{spec.dir_name}: missing skills/ directory")
        skill_folders = sorted(p for p in skills_dir.iterdir() if p.is_dir())
        if not skill_folders:
            fail(f"plugins/{spec.dir_name}: skills/ directory is empty")

        expected_plugin_source = f"plugin:{spec.name}"
        skill_names = {p.name for p in skill_folders}
        plugin_skill_sets[spec.name] = skill_names

        bmod_records: dict[str, tuple[str, dict[str, Any]]] = {}
        skill_entries: dict[str, dict[str, Any]] = {}
        for skill_dir in skill_folders:
            _validate_skill_frontmatter(skill_dir / "SKILL.md", skill_dir.name)
            bmod_data = _load_toml(skill_dir / "bmod.toml", f"plugins/{spec.dir_name}/skills/{skill_dir.name}")
            for where, entry in requirement_entries(bmod_data):
                requirement_refs.append((skill_dir, where, entry))
            bmod_tbl = bmod_data.get("bmod")
            skill_tbl = bmod_data.get("skill")
            if not isinstance(bmod_tbl, dict) and not isinstance(skill_tbl, dict):
                fail(f"{skill_dir / 'bmod.toml'}: must contain [bmod] and/or [skill]")
            if isinstance(bmod_tbl, dict):
                if bmod_tbl.get("update_source") != expected_plugin_source:
                    fail(f"{skill_dir / 'bmod.toml'}: [bmod].update_source must be {expected_plugin_source!r}")
                code = str(bmod_tbl.get("code", ""))
                if code in bmod_records:
                    fail(f"plugins/{spec.dir_name}: duplicate [bmod].code {code!r}")
                bmod_records[code] = (skill_dir.name, bmod_tbl)
            if isinstance(skill_tbl, dict) and ("source" in skill_tbl or not isinstance(bmod_tbl, dict)):
                if skill_tbl.get("source") != expected_plugin_source:
                    fail(f"{skill_dir / 'bmod.toml'}: [skill].source must be {expected_plugin_source!r}")
                skill_entries[skill_dir.name] = skill_tbl

            if spec.marketplace:
                prior = seen_marketplace_skills.get(skill_dir.name)
                if prior is not None:
                    fail(f"duplicate skill {skill_dir.name!r} across marketplace plugins {prior!r} and {spec.name!r}")
                seen_marketplace_skills[skill_dir.name] = spec.name

        if set(bmod_records) != set(spec.modules):
            fail(f"plugins/{spec.dir_name}: expected [bmod] codes {list(spec.modules)}, found {sorted(bmod_records)}")

        mod_versions = {code: str(tbl.get("version", "")) for code, (_, tbl) in bmod_records.items()}
        plugin_module_versions[spec.name] = mod_versions
        if max(mod_versions.values(), key=_semver_key) != plugin_version:
            fail(f"plugins/{spec.dir_name}: plugin version {plugin_version!r} does not match bmod versions {mod_versions}")

        claimed_members: set[str] = set()
        record_folders = {rec_folder for rec_folder, _ in bmod_records.values()}
        for rec_folder, tbl in bmod_records.values():
            claimed_members.add(rec_folder)
            members = tbl.get("skills")
            if members is not None:
                if not isinstance(members, list) or not all(isinstance(m, str) for m in members):
                    fail(f"plugins/{spec.dir_name}: {rec_folder} [bmod].skills must be a list of strings")
                for member in members:
                    if member not in skill_names:
                        fail(f"plugins/{spec.dir_name}: {rec_folder} lists missing skill {member!r}")
                    claimed_members.add(member)
        for sname, stbl in skill_entries.items():
            if stbl.get("bmod") not in record_folders:
                fail(f"plugins/{spec.dir_name}: skill {sname!r} references missing [skill].bmod {stbl.get('bmod')!r}")
        if claimed_members != skill_names:
            fail(f"plugins/{spec.dir_name}: unclaimed skills {sorted(skill_names - claimed_members)}")
        _validate_module_catalog(plugin_root, spec, cat, skill_names)

    _validate_requirement_sources(requirement_refs, cat, plugin_skill_sets)

    modular_by_code = {p.modules[0]: p for p in cat.plugins if len(p.modules) == 1}
    for bundle in cat.portal_bundles:
        expected_union: set[str] = set()
        for mod_code in bundle.modules:
            owner = modular_by_code.get(mod_code)
            if owner is None:
                fail(f"catalog error: no modular plugin owns {mod_code!r}")
            expected_union.update(plugin_skill_sets[owner.name])
            bundle_mod_ver = plugin_module_versions[bundle.name].get(mod_code)
            owner_mod_ver = plugin_module_versions[owner.name].get(mod_code)
            if bundle_mod_ver != owner_mod_ver:
                fail(
                    f"plugins/{bundle.dir_name}: {mod_code} version {bundle_mod_ver!r} "
                    f"is out of sync with plugins/{owner.dir_name} ({owner_mod_ver!r})"
                )
        if plugin_skill_sets[bundle.name] != expected_union:
            fail(f"plugins/{bundle.dir_name}: skills do not match union of {', '.join(bundle.modules)}")

    print(f"validated {len(cat.all_specs)} plugins ({len(seen_marketplace_skills)} modular skills, 0 overlaps) and 3 marketplaces")


def _git_clone(url: str, dest: Path) -> Path:
    clone = subprocess.run(["git", "clone", "--quiet", "--depth", "1", url, str(dest)], capture_output=True, text=True)
    if clone.returncode != 0:
        fail(f"git clone {url} failed: {clone.stderr.strip()}")
    return dest


def _resolve_source_repo(tmp_dir: Path, slug: str, override: str | None) -> Path:
    dest = tmp_dir / slug.replace("/", "_")
    if override is None:
        return _git_clone(f"https://github.com/{slug}", dest)

    if "://" not in override and not override.startswith("git@"):
        candidate = Path(override).expanduser()
        if not candidate.is_dir():
            fail(f"{slug}: local source directory does not exist: {override}")
        resolved = candidate.resolve()
        return _git_clone(str(resolved), dest) if (resolved / ".git").exists() else resolved

    return _git_clone(override, dest)


def _expand_only_selection(catalog: Catalog, wanted_arg: str) -> tuple[PluginSpec, ...]:
    wanted = {item.strip() for item in wanted_arg.split(",") if item.strip()}
    if not wanted:
        fail("--only requires at least one plugin name or directory")
    selected = [spec for spec in catalog.all_specs if spec.name in wanted or spec.dir_name in wanted]
    missing = wanted - {s.name for s in selected} - {s.dir_name for s in selected}
    if missing:
        fail(f"unknown --only entries: {', '.join(sorted(missing))}")

    selected_modules = {code for spec in selected for code in spec.modules}
    selected_names = {spec.name for spec in selected}
    for bundle in catalog.portal_bundles:
        if bundle.name not in selected_names and any(code in selected_modules for code in bundle.modules):
            print(f"note: also rebuilding portal bundle {bundle.name!r} to stay in sync with {', '.join(sorted(selected_modules & set(bundle.modules)))}")
            selected.append(bundle)
            selected_names.add(bundle.name)

    order = {spec.name: idx for idx, spec in enumerate(catalog.all_specs)}
    return tuple(sorted(selected, key=lambda s: order[s.name]))


def _commit_staged_plugins(
    repo_root: Path, staged_dir: Path, selected: tuple[PluginSpec, ...], all_specs: tuple[PluginSpec, ...]
) -> None:
    plugins_dir = repo_root / "plugins"
    plugins_dir.mkdir(parents=True, exist_ok=True)
    for spec in selected:
        target = plugins_dir / spec.dir_name
        if target.exists():
            shutil.rmtree(target)
        shutil.move(str(staged_dir / spec.dir_name), str(target))
    if len(selected) == len(all_specs):
        keep = {spec.dir_name for spec in all_specs}
        for child in list(plugins_dir.iterdir()):
            if child.is_dir() and child.name not in keep:
                shutil.rmtree(child)


def main(argv: list[str] | None = None, *, repo_root: Path | None = None) -> int:
    """CLI entry point for rebuilding, exporting, and validating plugins."""
    root = repo_root or REPO_ROOT
    catalog = load_catalog(root / CATALOG_REL)

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--source",
        action="append",
        default=[],
        metavar="SLUG=URL_OR_PATH",
        help="use a local directory or git URL for SLUG instead of GitHub default branch (repeatable)",
    )
    parser.add_argument("--zip", action="store_true", help="export and validate rootless OpenAI/Codex portal .zip packages under dist/")
    parser.add_argument("--only", default=None, help="comma-separated plugin names or dirs to rebuild")
    parser.add_argument("--validate", action="store_true", help="validate checked-in plugins, manifests, and marketplaces offline")
    parser.add_argument("--zip-existing", action="store_true", help="export and validate dist/*.zip packages from checked-in plugins offline")
    args = parser.parse_args(argv)

    if (args.validate or args.zip_existing) and (args.source or args.only is not None or args.zip or (args.validate and args.zip_existing)):
        fail("--validate and --zip-existing are standalone offline commands and cannot be combined with build flags")

    if args.validate:
        validate_repo(root, catalog)
        return 0

    if args.zip_existing:
        validate_repo(root, catalog)
        for spec in catalog.all_specs:
            ver = str(_load_json(root / "plugins" / spec.dir_name / CLAUDE_PLUGIN_REL)["version"])
            export_codex_zip(root, spec, ver, root / DIST_REL, catalog.meta)
        return 0

    source_map = {spec.slug: spec for spec in catalog.sources}
    overrides: dict[str, str] = {}
    for item in args.source:
        slug, sep, url = item.partition("=")
        if not sep or slug not in source_map or not url.strip():
            fail(f"--source wants SLUG=URL_OR_PATH with non-empty URL/path and SLUG in {', '.join(source_map)}; got {item!r}")
        overrides[slug] = url.strip()

    all_specs = catalog.all_specs
    partial = args.only is not None
    selected = _expand_only_selection(catalog, args.only) if partial else all_specs

    needed_modules = {code for spec in selected for code in spec.modules}
    needed_sources = [spec for spec in catalog.sources if any(m in needed_modules for m in spec.modules)]

    all_modules: dict[str, DiscoveredModule] = {}
    built_versions: dict[str, str] = {}
    with tempfile.TemporaryDirectory(prefix="bmad-stage-") as stage_tmp:
        stage_root = Path(stage_tmp)
        for src_spec in needed_sources:
            checkout = _resolve_source_repo(stage_root, src_spec.slug, overrides.get(src_spec.slug))
            all_modules.update(collect_modules(checkout, src_spec))
        # Requirement sources are resolved to plugins through the modules that ship them,
        # so also read any source repository a selected module depends on.
        selected_mods = [all_modules[code] for code in needed_modules if code in all_modules]
        dep_slugs = requirement_source_slugs(selected_mods)
        for src_spec in catalog.sources:
            if src_spec in needed_sources or src_spec.slug not in dep_slugs:
                continue
            checkout = _resolve_source_repo(stage_root, src_spec.slug, overrides.get(src_spec.slug))
            all_modules.update(collect_modules(checkout, src_spec))

        # Assemble complete target tree inside temporary staging dir and validate BEFORE mutating repo_root.
        target_view = stage_root / "repo"
        target_view.mkdir()
        for req_rel in (CATALOG_REL, LICENSE_REL, TRADEMARK_REL, ICON_REL):
            if not (root / req_rel).is_file():
                fail(f"missing {root / req_rel}")
            dest_file = target_view / req_rel
            dest_file.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(root / req_rel, dest_file)

        selected_names = {spec.name for spec in selected}
        all_versions: dict[str, str] = {}
        staged_plugins = target_view / "plugins"
        staged_plugins.mkdir()
        for spec in all_specs:
            if spec.name in selected_names:
                ver = _stage_plugin(staged_plugins / spec.dir_name, root, spec, all_modules, catalog.meta, catalog)
                built_versions[spec.name] = ver
                all_versions[spec.name] = ver
            else:
                existing_plugin = root / "plugins" / spec.dir_name
                if not existing_plugin.is_dir():
                    fail(f"--only requires existing plugins/{spec.dir_name} (run a full build first)")
                ver = str(_load_json(existing_plugin / CLAUDE_PLUGIN_REL)["version"])
                all_versions[spec.name] = ver
                shutil.copytree(existing_plugin, staged_plugins / spec.dir_name)

        write_marketplaces(target_view, catalog, all_versions)
        validate_repo(target_view, catalog)

        _commit_staged_plugins(root, staged_plugins, selected, all_specs)
        write_marketplaces(root, catalog, all_versions)

    if args.zip:
        for spec in selected:
            export_codex_zip(root, spec, built_versions[spec.name], root / DIST_REL, catalog.meta)

    return 0


if __name__ == "__main__":
    sys.exit(main())
