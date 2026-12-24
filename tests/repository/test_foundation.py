import json
import re
import unittest
from pathlib import Path
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[2]


class FoundationTests(unittest.TestCase):
    def test_complete_feature_sequence(self):
        roadmap = (ROOT / "docs/development/roadmap.md").read_text()
        identifiers = re.findall(r"^\| (F\d{2}) \|", roadmap, flags=re.MULTILINE)
        self.assertEqual(identifiers, [f"F{i:02}" for i in range(64)])

    def test_readme_local_links(self):
        links = re.findall(r"\[[^\]]+\]\(([^)]+)\)", (ROOT / "README.md").read_text())
        for link in links:
            if "://" not in link and not link.startswith("#"):
                with self.subTest(link=link):
                    self.assertTrue((ROOT / link.split("#")[0]).is_file())

    def test_design_handoff(self):
        with ZipFile(ROOT / "docs/design/researchscribe-ui-handoff-v3.zip") as archive:
            self.assertIsNone(archive.testzip())
            for extension in (".svg", ".png"):
                assets = [name for name in archive.namelist() if name.endswith(extension)]
                self.assertEqual(len(assets), 23)

    def test_claude_development_loop(self):
        self.assertTrue((ROOT / "CLAUDE.md").read_text().startswith("@AGENTS.md"))
        permissions = json.loads((ROOT / ".claude/settings.json").read_text())["permissions"]
        for command in ("git push", "gh pr create", "gh pr merge", "git merge", "git reset"):
            with self.subTest(ask=command):
                self.assertIn(f"Bash({command}:*)", permissions["ask"])
                self.assertFalse(any(rule.startswith(f"Bash({command}") for rule in permissions["allow"]))
        for rule in ("Read(~/.local/share/researchscribe/**)", "Read(**/*.sqlite)", "Read(**/.env)"):
            with self.subTest(deny=rule):
                self.assertIn(rule, permissions["deny"])
        for skill in ("feature-propose", "feature-deliver", "feature-checkpoint"):
            with self.subTest(skill=skill):
                text = (ROOT / ".claude/skills" / skill / "SKILL.md").read_text()
                self.assertTrue(text.startswith(f"---\nname: {skill}\ndescription: "))
