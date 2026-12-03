"""Consistency checks across the plugin's own files. Run: python3 -m unittest discover -s tests"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import re
import tempfile
import unittest
from urllib.parse import unquote, urlsplit
import zipfile

from helpers import EXAMPLES, PLUGIN, REPO, TEMPLATE


def load_script(name: str):
    spec = importlib.util.spec_from_file_location(f"relai_{name}", REPO / f"scripts/{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


release = load_script("release")
openai_package = load_script("openai_package")


def guidance():
    return sorted([*PLUGIN.glob("skills/**/*.md"), *PLUGIN.glob("*.md"), *REPO.glob("*.md"), *REPO.glob("docs/*.md")])


class PluginTest(unittest.TestCase):
    def test_versions_agree(self):
        release.check(REPO)

    def test_decision_records_are_committed_and_scratch_is_not(self):
        ignored = {line.strip().rstrip("/") for line in (TEMPLATE / "gitignore").read_text().splitlines() if line.strip()}
        self.assertIn("work", ignored)
        self.assertNotIn("records", ignored)
        stale = [str(doc.relative_to(REPO)) for doc in guidance()
                 if re.search(r"work/(eval|reviews)/|work/improve/plan\.json|work/loop/state\.json", doc.read_text())
                 and doc.name != "upgrades.md"]
        self.assertEqual(stale, [], "decision records live under relai/records/")

    def test_referenced_files_exist(self):
        missing = []
        for doc in guidance():
            text = doc.read_text()
            for name in re.findall(r"relai/docs/([\w-]+\.md)", text):
                if not (TEMPLATE / "docs" / name).is_file():
                    missing.append(f"{doc.relative_to(REPO)}: relai/docs/{name}")
            for target in re.findall(r"\]\(([^\s)]+)\)", text):
                parsed = urlsplit(target)
                if parsed.scheme or parsed.netloc or not parsed.path:
                    continue
                if not (doc.parent / unquote(parsed.path)).exists():
                    missing.append(f"{doc.relative_to(REPO)}: {target}")
        for name in ("judge.py", "triage.py", "native_runner.py", "launcher.py", "harbor_agent.py", "evaluate.py"):
            if not (EXAMPLES / name).is_file():
                missing.append(f"examples/{name}")
        self.assertEqual(missing, [])

    def test_openai_package_has_no_hooks(self):
        with tempfile.TemporaryDirectory() as out:
            target = openai_package.build(REPO, Path(out))
            with zipfile.ZipFile(target) as archive:
                names = archive.namelist()
                manifest = json.loads(archive.read(openai_package.MANIFEST))
        self.assertEqual([name for name in names if name.startswith("hooks/")], [])
        self.assertNotIn("hooks", manifest)
        self.assertIn("skills/start/SKILL.md", names)
        self.assertIn(manifest["interface"]["logo"].removeprefix("./"), names)


if __name__ == "__main__":
    unittest.main()
