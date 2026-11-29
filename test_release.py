import json
import shutil
import subprocess
import tempfile
import tomllib
import unittest
import zipfile
from pathlib import Path

import release

REPO_ROOT = Path(__file__).resolve().parent


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _write_skill(root: Path, rel_parent: str, folder: str, bmod_toml: str, extra_name: str | None = None) -> Path:
    skill_dir = root / rel_parent / folder
    skill_name = extra_name or folder
    _write(
        skill_dir / "SKILL.md",
        f"---\nname: {skill_name}\ndescription: Test skill {skill_name}.\n---\n# {skill_name}\n",
    )
    _write(skill_dir / "bmod.toml", bmod_toml)
    return skill_dir


def _build_synthetic_sources(root: Path) -> dict[str, Path]:
    """Create synthetic grouped and ungrouped v7 upstream source repositories."""
    src_root = root / "upstream"
    paths: dict[str, Path] = {}

    bmad_repo = src_root / "BMAD-METHOD"
    paths["bmad-code-org/BMAD-METHOD"] = bmad_repo
    _write_skill(
        bmad_repo,
        "skills/core-tools",
        "bmod-core-tools",
        '[bmod]\ncode = "core-tools"\nversion = "7.0.0"\n'
        'update_source = "github:bmad-code-org/BMAD-METHOD/skills/core-tools"\n'
        'skills = ["bmad"]\n',
    )
    _write_skill(
        bmad_repo,
        "skills/core-tools",
        "bmad",
        '[skill]\nbmod = "bmod-core-tools"\n'
        'source = "github:bmad-code-org/BMAD-METHOD/skills/core-tools"\n',
    )
    _write_skill(
        bmad_repo,
        "skills/method",
        "bmod-method",
        "[bmod]\ncode = 'method'\nversion = '7.0.0'\n"
        "update_source = 'github:bmad-code-org/BMAD-METHOD/skills/method'\n"
        "skills = ['bmad-build']\n"
        "required_skills = [\n"
        "  { skill = 'bmad', version = '7.0.0', source = 'github:bmad-code-org/BMAD-METHOD/skills/core-tools' },\n"
        "]\n",
    )
    _write_skill(
        bmad_repo,
        "skills/method",
        "bmad-build",
        "[skill]\nbmod = 'bmod-method'\n"
        "source = 'github:bmad-code-org/BMAD-METHOD/skills/method'\n"
        "recommended_skills = [\n"
        "  { skill = 'bmad-tea', source = 'github:bmad-code-org/bmad-method-test-architecture-enterprise/skills' },\n"
        "]\n",
    )
    _write_skill(
        bmad_repo,
        "skills/toolsmith",
        "bmod-toolsmith",
        '[bmod]\ncode = "toolsmith"\nversion = "7.0.0"\n'
        'update_source = "github:bmad-code-org/BMAD-METHOD/skills/toolsmith"\n'
        'skills = ["bmad-toolsmith"]\n',
    )
    _write_skill(
        bmad_repo,
        "skills/toolsmith",
        "bmad-toolsmith",
        '[skill]\nbmod = "bmod-toolsmith"\n'
        'source = "github:bmad-code-org/BMAD-METHOD/skills/toolsmith"\n',
    )
    _write_skill(
        bmad_repo,
        "skills/founder",
        "bmad-founder-agent-advisor",
        '[bmod]\ncode = "founder"\nversion = "7.0.0"\n'
        'update_source = "github:bmad-code-org/BMAD-METHOD/skills/founder"\n\n'
        '[skill]\nrecommended_skills = []\n',
    )
    _write_skill(
        bmad_repo,
        "skills/creative",
        "bmad-creative-agent-director",
        '[bmod]\ncode = "creative"\nversion = "7.0.0"\n'
        'update_source = "github:bmad-code-org/BMAD-METHOD/skills/creative"\n\n'
        '[skill]\nrecommended_skills = []\n',
    )

    tea_repo = src_root / "tea"
    paths["bmad-code-org/bmad-method-test-architecture-enterprise"] = tea_repo
    _write_skill(
        tea_repo,
        "skills",
        "bmod-tea",
        "[bmod]\ncode = 'tea'\nversion = '4.6.2'\n"
        "update_source = 'github:bmad-code-org/bmad-method-test-architecture-enterprise/skills'\n"
        "skills = ['bmad-tea']\n",
    )
    _write_skill(
        tea_repo,
        "skills",
        "bmad-tea",
        "[skill]\nbmod = 'bmod-tea'\n"
        "source = 'github:bmad-code-org/bmad-method-test-architecture-enterprise/skills'\n",
    )

    loop_repo = src_root / "bmad-loop"
    paths["bmad-code-org/bmad-loop"] = loop_repo
    _write_skill(
        loop_repo,
        "skills",
        "bmod-bmad-loop",
        '[bmod]\ncode = "bmad-loop"\nversion = "0.13.2"\n'
        'update_source = "github:bmad-code-org/bmad-loop/skills"\n'
        'skills = ["bmad-loop-setup"]\n',
    )
    _write_skill(
        loop_repo,
        "skills",
        "bmad-loop-setup",
        '[skill]\nbmod = "bmod-bmad-loop"\n'
        'source = "github:bmad-code-org/bmad-loop/skills"\n',
    )
    return paths


def _init_plugins_repo(root: Path) -> Path:
    repo = root / "plugins-repo"
    repo.mkdir(parents=True)
    shutil.copy2(REPO_ROOT / "catalog.toml", repo / "catalog.toml")
    shutil.copy2(REPO_ROOT / "LICENSE", repo / "LICENSE")
    shutil.copy2(REPO_ROOT / "TRADEMARK.md", repo / "TRADEMARK.md")
    (repo / "assets").mkdir()
    shutil.copy2(REPO_ROOT / "assets/icon.png", repo / "assets/icon.png")
    return repo


class TomlRewriterTests(unittest.TestCase):
    def test_rewrite_handles_single_triple_bom_escaped_four_quotes_and_inline_arrays(self) -> None:
        original = (
            '\ufeff["bmod"] # quoted table header\n'
            'code = "method"\n'
            'required_skills = [\n'
            '  { skill = "bmad", version = "7.0.0", source = "github:bmad-code-org/BMAD-METHOD/skills/core-tools" },\n'
            ']\n'
            'notes = [\n'
            '  """She said "hi"""" ,\n'
            "  '''ends with quote'''',\n"
            '  """escaped \\" quote \\""""\n'
            ']\n'
            "update_source = 'github:bmad-code-org/BMAD-METHOD/skills/method' # single quotes\n\n"
            '[other."a[b]"]\n'
            'source = "github:bmad-code-org/BMAD-METHOD/skills/method"\n\n'
            '[[bmod_extra]]\n'
            'update_source = "github:bmad-code-org/BMAD-METHOD/skills/method"\n\n'
            "['skill']\n"
            'bmod = "bmod-method"\n'
            'recommended_skills = [\n'
            '  { skill = "bmad-tea", source = "github:bmad-code-org/bmad-method-test-architecture-enterprise/skills" },\n'
            ']\n'
            'source = """github:bmad-code-org/BMAD-METHOD/skills/method"""\n'
        )
        rewritten = release.rewrite_bmod_toml(
            original,
            "bmad-method",
            "github:bmad-code-org/BMAD-METHOD/skills/method",
        )
        data = tomllib.loads(rewritten)
        self.assertEqual(data["bmod"]["update_source"], "plugin:bmad-method")
        self.assertEqual(
            data["bmod"]["required_skills"][0]["source"],
            "github:bmad-code-org/BMAD-METHOD/skills/core-tools",
        )
        self.assertEqual(data["skill"]["source"], "plugin:bmad-method")
        self.assertEqual(
            data["skill"]["recommended_skills"][0]["source"],
            "github:bmad-code-org/bmad-method-test-architecture-enterprise/skills",
        )
        self.assertEqual(data["other"]["a[b]"]["source"], "github:bmad-code-org/BMAD-METHOD/skills/method")
        self.assertEqual(data["bmod_extra"][0]["update_source"], "github:bmad-code-org/BMAD-METHOD/skills/method")
        self.assertIn("# single quotes", rewritten)

    def test_rewrite_root_dotted_keys_and_ignores_nested_bmod_dotted_under_other_table(self) -> None:
        original = (
            'bmod.update_source = "github:org/repo/skills"\n'
            'skill.source = "github:org/repo/skills"\n'
            '[other]\n'
            'bmod.update_source = "github:org/repo/skills"\n'
        )
        rewritten = release.rewrite_bmod_toml(original, "bmad-x", "github:org/repo/skills")
        data = tomllib.loads(rewritten)
        self.assertEqual(data["bmod"]["update_source"], "plugin:bmad-x")
        self.assertEqual(data["skill"]["source"], "plugin:bmad-x")
        self.assertEqual(data["other"]["bmod"]["update_source"], "github:org/repo/skills")

    def test_rewrite_rejects_bad_expected_source_and_bad_toml(self) -> None:
        with self.assertRaises(SystemExit):
            release.rewrite_bmod_toml('[bmod]\nupdate_source = "github:wrong"\n', "p", "github:right")
        with self.assertRaises(SystemExit):
            release.rewrite_bmod_toml("not valid toml === [", "p", "github:right")


class CollectorAndVersionTests(unittest.TestCase):
    def test_collect_modules_ungrouped_and_error_paths(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sources = _build_synthetic_sources(root)

            tea_mods = release.collect_modules(
                sources["bmad-code-org/bmad-method-test-architecture-enterprise"],
                release.SourceSpec("bmad-code-org/bmad-method-test-architecture-enterprise", ("tea",), grouped=False),
            )
            self.assertEqual(tea_mods["tea"].version, "4.6.2")
            self.assertEqual([p.name for p in tea_mods["tea"].skill_dirs], ["bmod-tea", "bmad-tea"])

            # Orphan skill folder must fail
            _write_skill(
                sources["bmad-code-org/bmad-loop"],
                "skills",
                "orphan-skill",
                '[skill]\nbmod = "bmod-bmad-loop"\nsource = "github:bmad-code-org/bmad-loop/skills"\n',
            )
            with self.assertRaises(SystemExit):
                release.collect_modules(
                    sources["bmad-code-org/bmad-loop"],
                    release.SourceSpec("bmad-code-org/bmad-loop", ("bmad-loop",), grouped=False),
                )

            # Empty skills = [] must fail
            empty_repo = root / "empty-skills-list"
            _write_skill(
                empty_repo,
                "skills",
                "bmod-tea",
                '[bmod]\ncode = "tea"\nversion = "1.0.0"\nupdate_source = "github:o/r/skills"\nskills = []\n',
            )
            with self.assertRaises(SystemExit):
                release.collect_modules(empty_repo, release.SourceSpec("o/r", ("tea",), grouped=False))

            # Grouped repo skill in wrong group folder must fail
            bad_group = root / "bad-group"
            _write_skill(
                bad_group,
                "skills/core-tools",
                "bmod-core-tools",
                '[bmod]\ncode = "core-tools"\nversion = "7.0.0"\n'
                'update_source = "github:o/r/skills/core-tools"\nskills = ["bmad"]\n',
            )
            _write_skill(
                bad_group,
                "skills/method",
                "bmad",
                '[skill]\nbmod = "bmod-core-tools"\nsource = "github:o/r/skills/core-tools"\n',
            )
            with self.assertRaises(SystemExit):
                release.collect_modules(bad_group, release.SourceSpec("o/r", ("core-tools",), grouped=True))

    def test_bundle_version_prefers_highest_semver_including_prerelease_numbers(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            mods = [
                release.DiscoveredModule("core-tools", "7.0.0", "s", "e", d, ()),
                release.DiscoveredModule("method", "7.0.2-alpha.10", "s", "e", d, ()),
                release.DiscoveredModule("toolsmith", "7.0.2-alpha.2", "s", "e", d, ()),
            ]
            self.assertEqual(release._resolve_bundle_version(mods), "7.0.2-alpha.10")

    def test_validate_skill_frontmatter_edge_cases(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "SKILL.md"
            # Unindented next key after empty multiline block must fail
            p.write_text("---\nname: s\ndescription: |\nmetadata:\n  author: x\n---\nbody\n", encoding="utf-8")
            with self.assertRaises(SystemExit):
                release._validate_skill_frontmatter(p, "s")
            # Fake ---foo closer must fail
            p.write_text("---\nname: s\ndescription: ok\n---foo\nbody\n", encoding="utf-8")
            with self.assertRaises(SystemExit):
                release._validate_skill_frontmatter(p, "s")
            # Empty body must fail
            p.write_text("---\nname: s\ndescription: ok\n---\n   \n", encoding="utf-8")
            with self.assertRaises(SystemExit):
                release._validate_skill_frontmatter(p, "s")


class EndToEndBuildAndValidateTests(unittest.TestCase):
    def test_full_cli_only_bundle_sync_zip_schema_and_negative_checks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sources = _build_synthetic_sources(root)
            repo = _init_plugins_repo(root)
            catalog = release.load_catalog(repo / "catalog.toml")

            # Clean git-clone isolation test against dirty untracked file
            bmad_dir = sources["bmad-code-org/BMAD-METHOD"]
            subprocess.run(["git", "init", "-q"], cwd=bmad_dir, check=True)
            subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=bmad_dir, check=True)
            subprocess.run(["git", "config", "user.name", "Test"], cwd=bmad_dir, check=True)
            subprocess.run(["git", "add", "-A"], cwd=bmad_dir, check=True)
            subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=bmad_dir, check=True)
            _write(bmad_dir / "skills/core-tools/bmad/UNTRACKED_DIRTY.txt", "must not leak")

            _write(repo / "plugins/toolbox/stale.txt", "old")

            argv = [
                f"--source=bmad-code-org/BMAD-METHOD={sources['bmad-code-org/BMAD-METHOD']}",
                f"--source=bmad-code-org/bmad-method-test-architecture-enterprise={sources['bmad-code-org/bmad-method-test-architecture-enterprise']}",
                f"--source=bmad-code-org/bmad-loop={sources['bmad-code-org/bmad-loop']}",
                "--zip",
            ]
            self.assertEqual(release.main(argv, repo_root=repo), 0)
            self.assertFalse((repo / "plugins/toolbox").exists())
            self.assertFalse((repo / "plugins/core-tools/skills/bmad/UNTRACKED_DIRTY.txt").exists())

            # Verify closed Agent Plugins 1.0 schema (no "skills"), composerIcon, neutral README
            bmad_dir_out = repo / "plugins/bmad"
            self.assertTrue((bmad_dir_out / "TRADEMARK.md").is_file())
            codex_m = json.loads((bmad_dir_out / ".codex-plugin/plugin.json").read_text())
            self.assertEqual(codex_m["interface"]["composerIcon"], "./assets/icon.png")
            self.assertLessEqual(len(codex_m["interface"]["shortDescription"]), 30)

            zip_path = repo / "dist/bmad-7.0.0.zip"
            with zipfile.ZipFile(zip_path) as zf:
                names = zf.namelist()
                self.assertIn("plugin.json", names)
                self.assertIn("TRADEMARK.md", names)
                self.assertEqual(zf.getinfo("plugin.json").date_time, release.ZIP_FIXED_DT)
                root_json = json.loads(zf.read("plugin.json").decode("utf-8"))
                self.assertEqual(set(root_json), release.AGENT_PLUGINS_ROOT_KEYS)
                self.assertNotIn("skills", root_json)
                iface = root_json["extensions"]["com.openai"]["interface"]
                self.assertEqual(iface["composerIcon"], "./assets/icon.png")
                self.assertNotIn("claude plugin install", zf.read("README.md").decode("utf-8"))

            # Verify --zip reject on extra top-level "skills" key
            bad_zip = root / "bad.zip"
            with zipfile.ZipFile(zip_path) as src_zf, zipfile.ZipFile(bad_zip, "w") as dst_zf:
                for item in src_zf.infolist():
                    data = src_zf.read(item.filename)
                    if item.filename == "plugin.json":
                        obj = json.loads(data.decode("utf-8"))
                        obj["skills"] = "./skills/"
                        data = json.dumps(obj).encode("utf-8")
                    dst_zf.writestr(item, data)
            bmad_spec = next(s for s in catalog.all_specs if s.name == "bmad")
            with self.assertRaises(SystemExit):
                release.validate_zip(bad_zip, bmad_spec, "7.0.0", catalog.meta)

            # Bumping method with --only=bmad-method must auto-rebuild plugins/bmad & sync marketplaces
            _write_skill(
                sources["bmad-code-org/BMAD-METHOD"],
                "skills/method",
                "bmod-method",
                '[bmod]\ncode = "method"\nversion = "7.0.1"\n'
                'update_source = "github:bmad-code-org/BMAD-METHOD/skills/method"\n'
                'skills = ["bmad-build"]\n',
            )
            subprocess.run(["git", "add", "-A"], cwd=bmad_dir, check=True)
            subprocess.run(["git", "commit", "-q", "-m", "bump method"], cwd=bmad_dir, check=True)

            self.assertEqual(
                release.main(
                    [f"--source=bmad-code-org/BMAD-METHOD={bmad_dir}", "--only=bmad-method"],
                    repo_root=repo,
                ),
                0,
            )
            self.assertEqual(json.loads((repo / "plugins/method/.claude-plugin/plugin.json").read_text())["version"], "7.0.1")
            self.assertEqual(json.loads((repo / "plugins/bmad/.claude-plugin/plugin.json").read_text())["version"], "7.0.1")
            self.assertTrue((repo / ".agents/plugins/marketplace.json").is_file())
            self.assertTrue((repo / ".cursor-plugin/marketplace.json").is_file())
            self.assertEqual(release.main(["--validate"], repo_root=repo), 0)

            # Negative CLI flag checks
            for bad_argv in (
                ["--validate", "--zip"],
                ["--zip-existing", "--only=bmad"],
                ["--only=,"],
                ["--only=nonexistent"],
                ["--source=bmad-code-org/bmad-loop="],
                [f"--source=bmad-code-org/bmad-loop={root / 'missing-dir'}"],
            ):
                with self.assertRaises(SystemExit):
                    release.main(bad_argv, repo_root=repo)

            # Negative validate_repo checks: junk, stray dir, bad SKILL.md, bmod mismatch, skill overlap
            junk = repo / "plugins/bmad/__pycache__/bad.pyc"
            _write(junk, "x")
            with self.assertRaises(SystemExit):
                release.validate_repo(repo)
            shutil.rmtree(junk.parent)

            stray = repo / "plugins/stray-plugin"
            stray.mkdir()
            with self.assertRaises(SystemExit):
                release.validate_repo(repo)
            stray.rmdir()

            founder_bmod = repo / "plugins/founder/skills/bmad-founder-agent-advisor/bmod.toml"
            orig_fb = founder_bmod.read_text()
            founder_bmod.write_text(orig_fb.replace('version = "7.0.0"', 'version = "9.9.9"'))
            with self.assertRaises(SystemExit):
                release.validate_repo(repo)
            founder_bmod.write_text(orig_fb)

            dup_dir = repo / "plugins/founder/skills/bmad"
            _write_skill(
                repo / "plugins/founder",
                "skills",
                "bmad",
                '[skill]\nbmod = "bmad-founder-agent-advisor"\nsource = "plugin:bmad-founder"\n',
            )
            with self.assertRaises(SystemExit):
                release.validate_repo(repo)
            shutil.rmtree(dup_dir)


if __name__ == "__main__":
    unittest.main()
