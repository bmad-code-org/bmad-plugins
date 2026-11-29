import json
import tempfile
import tomllib
import unittest
import zipfile
from pathlib import Path

import release


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


class ReleaseScriptTests(unittest.TestCase):
    def test_rewrite_bmod_toml_only_updates_plugin_sources(self) -> None:
        original = (
            '[bmod]\n'
            'code = "method"\n'
            'version = "7.0.0"\n'
            'update_source = "github:bmad-code-org/BMAD-METHOD/skills/method"\n'
            'skills = ["bmad-build"]\n'
            'required_skills = [\n'
            '  { skill = "bmad", version = "7.0.0", source = "github:bmad-code-org/BMAD-METHOD/skills/core-tools" },\n'
            ']\n'
            'post_install_message = """\n'
            'source = "should not touch inside multiline string"\n'
            '"""\n\n'
            '[skill]\n'
            'bmod = "bmod-method"\n'
            'source = "github:bmad-code-org/BMAD-METHOD/skills/method"\n'
            'recommended_skills = [\n'
            '  { skill = "bmad-tea", source = "github:bmad-code-org/bmad-method-test-architecture-enterprise/skills" },\n'
            ']\n'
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
        self.assertIn('source = "should not touch inside multiline string"', data["bmod"]["post_install_message"])

    def test_collect_rebuild_and_zip_grouped_single_skill_and_bundle(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "BMAD-METHOD"
            out = root / "plugins-repo"
            (out / ".claude-plugin").mkdir(parents=True)
            _write(out / "LICENSE", "MIT\n")
            _write(out / "assets/icon.png", "png-bytes")

            # core-tools (grouped multi-skill)
            _write(src / "skills/core-tools/bmod-core-tools/SKILL.md", "---\nname: bmod-core-tools\n---\n")
            _write(
                src / "skills/core-tools/bmod-core-tools/bmod.toml",
                '[bmod]\ncode = "core-tools"\nversion = "7.0.0"\n'
                'update_source = "github:bmad-code-org/BMAD-METHOD/skills/core-tools"\n'
                'skills = ["bmad"]\n',
            )
            _write(src / "skills/core-tools/bmad/SKILL.md", "---\nname: bmad\n---\n")
            _write(
                src / "skills/core-tools/bmad/bmod.toml",
                '[skill]\nbmod = "bmod-core-tools"\n'
                'source = "github:bmad-code-org/BMAD-METHOD/skills/core-tools"\n',
            )
            _write(src / "skills/core-tools/bmad/__pycache__/junk.pyc", "x")

            # founder (grouped single-skill)
            _write(src / "skills/founder/bmad-founder-agent-advisor/SKILL.md", "---\nname: bmad-founder-agent-advisor\n---\n")
            _write(
                src / "skills/founder/bmad-founder-agent-advisor/bmod.toml",
                '[bmod]\ncode = "founder"\nversion = "7.0.0"\n'
                'update_source = "github:bmad-code-org/BMAD-METHOD/skills/founder"\n'
                'required_skills = [{ skill = "bmad", version = "7.0.0", source = "github:bmad-code-org/BMAD-METHOD/skills/core-tools" }]\n\n'
                '[skill]\n'
                'recommended_skills = [{ skill = "bmad-party-mode", source = "github:bmad-code-org/BMAD-METHOD/skills/core-tools" }]\n',
            )

            # method (grouped multi-skill)
            _write(src / "skills/method/bmod-method/SKILL.md", "---\nname: bmod-method\n---\n")
            _write(
                src / "skills/method/bmod-method/bmod.toml",
                '[bmod]\ncode = "method"\nversion = "7.0.0"\n'
                'update_source = "github:bmad-code-org/BMAD-METHOD/skills/method"\n'
                'skills = ["bmad-build"]\n',
            )
            _write(src / "skills/method/bmad-build/SKILL.md", "---\nname: bmad-build\n---\n")
            _write(
                src / "skills/method/bmad-build/bmod.toml",
                '[skill]\nbmod = "bmod-method"\n'
                'source = "github:bmad-code-org/BMAD-METHOD/skills/method"\n',
            )

            modules = release.collect_modules(
                src,
                release.SourceSpec(slug="bmad-code-org/BMAD-METHOD", modules=("core-tools", "method", "founder"), grouped=True),
            )
            self.assertEqual(set(modules), {"core-tools", "method", "founder"})

            # Single-skill plugin
            founder_spec = next(s for s in release.PLUGINS if s.name == "bmad-founder")
            self.assertEqual(release.rebuild_plugin(out, founder_spec, modules), "7.0.0")
            founder_bmod = tomllib.loads(
                (out / "plugins/founder/skills/bmad-founder-agent-advisor/bmod.toml").read_text()
            )
            self.assertEqual(founder_bmod["bmod"]["update_source"], "plugin:bmad-founder")
            self.assertEqual(
                founder_bmod["bmod"]["required_skills"][0]["source"],
                "github:bmad-code-org/BMAD-METHOD/skills/core-tools",
            )

            # Multi-module bundle
            bundle_spec = release.PluginSpec(
                dir_name="bmad",
                name="bmad",
                display_name="BMad",
                description="Combined bundle",
                short_description="Combined",
                long_description="Combined",
                category="Developer Tools",
                keywords=("bmad",),
                suggested_prompts=("Run /bmad setup",),
                homepage=release.BMAD_HOMEPAGE,
                repository=release.BMAD_HOMEPAGE,
                modules=("core-tools", "method"),
                marketplace=False,
            )
            self.assertEqual(release.rebuild_plugin(out, bundle_spec, modules), "7.0.0")
            self.assertFalse((out / "plugins/bmad/skills/bmad/__pycache__").exists())
            self.assertEqual(
                tomllib.loads((out / "plugins/bmad/skills/bmad/bmod.toml").read_text())["skill"]["source"],
                "plugin:bmad",
            )
            self.assertEqual(
                tomllib.loads((out / "plugins/bmad/skills/bmod-method/bmod.toml").read_text())["bmod"]["update_source"],
                "plugin:bmad",
            )

            # Rootless zip omits Claude/Cursor/Antigravity dotdirs
            zip_path = release.export_codex_zip(out, bundle_spec, "7.0.0", out / "dist")
            with zipfile.ZipFile(zip_path) as zf:
                names = set(zf.namelist())
            self.assertIn(".codex-plugin/plugin.json", names)
            self.assertIn("assets/icon.png", names)
            self.assertIn("README.md", names)
            self.assertIn("LICENSE", names)
            self.assertIn("skills/bmad/SKILL.md", names)
            self.assertIn("skills/bmad-build/SKILL.md", names)
            self.assertFalse(any(name.startswith((".claude-plugin/", ".cursor-plugin/", ".antigravity-plugin/")) for name in names))
            codex_meta = json.loads((out / "plugins/bmad/.codex-plugin/plugin.json").read_text())
            self.assertEqual(codex_meta["skills"], "./skills/")

    def test_validate_repo_accepts_full_build_and_rejects_overlap_or_raw_source(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "src"
            out = root / "plugins-repo"
            _write(out / "LICENSE", "MIT\n")
            _write(out / "assets/icon.png", "png-bytes")

            modules: dict[str, release.DiscoveredModule] = {}
            versions: dict[str, str] = {}
            for src_spec in release.SOURCES:
                for code in src_spec.modules:
                    skill_name = f"bmad-test-{code}"
                    if src_spec.grouped:
                        parent_rel = f"skills/{code}"
                    else:
                        parent_rel = "skills"
                    skill_dir = src / src_spec.slug.split("/")[-1] / parent_rel / skill_name
                    expected_src = f"github:{src_spec.slug}/{parent_rel}"
                    _write(skill_dir / "SKILL.md", f"---\nname: {skill_name}\n---\n")
                    _write(
                        skill_dir / "bmod.toml",
                        f'[bmod]\ncode = "{code}"\nversion = "7.0.0"\n'
                        f'update_source = "{expected_src}"\n',
                    )
                    modules[code] = release.DiscoveredModule(
                        code=code,
                        version="7.0.0",
                        source_slug=src_spec.slug,
                        expected_source=expected_src,
                        record_dir=skill_dir,
                        skill_dirs=(skill_dir,),
                    )

            for spec in release.ALL_SPECS:
                versions[spec.name] = release.rebuild_plugin(out, spec, modules)
            release.write_marketplaces(out, versions)

            release.validate_repo(out)

            # Introducing an unrewritten github: source must fail validation.
            bad_bmod = out / "plugins/founder/skills/bmad-test-founder/bmod.toml"
            original_bmod = bad_bmod.read_text()
            bad_bmod.write_text(
                original_bmod.replace("plugin:bmad-founder", "github:bmad-code-org/BMAD-METHOD/skills/founder")
            )
            with self.assertRaises(SystemExit):
                release.validate_repo(out)
            bad_bmod.write_text(original_bmod)

            # Introducing an overlapping skill across two marketplace plugins must fail validation.
            dup_skill = out / "plugins/founder/skills/bmad-test-core-tools"
            _write(dup_skill / "SKILL.md", "---\nname: bmad-test-core-tools\n---\n")
            _write(dup_skill / "bmod.toml", '[skill]\nsource = "plugin:bmad-founder"\n')
            with self.assertRaises(SystemExit):
                release.validate_repo(out)


if __name__ == "__main__":
    unittest.main()
