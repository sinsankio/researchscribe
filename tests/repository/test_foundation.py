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
