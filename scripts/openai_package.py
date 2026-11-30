"""Build the ZIP for OpenAI's plugin directory: the tracked files in plugin/ without lifecycle hooks.

OpenAI's directory rejects packages that contain lifecycle hooks, so the ZIP leaves out
`hooks/` and the Codex manifest's `hooks` entry. GitHub installs keep the hooks.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = "plugin"
MANIFEST = ".codex-plugin/plugin.json"
EXCLUDED = ("hooks/",)
CATEGORIES = {
    "Productivity", "Creativity", "Developer Tools", "Business & Operations", "Data & Analytics",
    "Communication", "Education & Research", "Security", "Finance", "Healthcare", "Travel",
    "Entertainment", "Other",
}


def listing_problems(manifest: dict, root: Path) -> list[str]:
    interface = manifest.get("interface", {})
    problems = []
    for field in ("displayName", "shortDescription"):
        if len(interface.get(field, "")) not in range(1, 31):
            problems.append(f"interface.{field} must be 1-30 characters")
    if interface.get("category") not in CATEGORIES:
        problems.append(f"interface.category must be one of {sorted(CATEGORIES)}")
    prompts = interface.get("defaultPrompt", [])
    if len(prompts) > 3 or any(len(prompt) > 128 for prompt in prompts):
        problems.append("interface.defaultPrompt allows at most 3 prompts of 128 characters")
    for field in ("composerIcon", "logo"):
        if not (root / interface.get(field, "-")).is_file():
            problems.append(f"interface.{field} must name an image file in the plugin")
    for field in ("websiteURL", "supportURL", "privacyPolicyURL", "termsOfServiceURL"):
        if not interface.get(field, "").startswith("https://"):
            problems.append(f"interface.{field} must be an https:// URL")
    return problems


def tracked_files(plugin: Path) -> list[str]:
    output = subprocess.run(["git", "ls-files", "-z", "--", "."], cwd=plugin, check=True, capture_output=True).stdout
    return sorted(name for name in output.decode().split("\0") if name and not name.startswith(EXCLUDED))


def build(root: Path, out_dir: Path) -> Path:
    plugin = root / PLUGIN
    manifest = json.loads((plugin / MANIFEST).read_text(encoding="utf-8"))
    manifest.pop("hooks", None)
    problems = listing_problems(manifest, plugin)
    if problems:
        raise ValueError("OpenAI listing problems:\n- " + "\n- ".join(problems))
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f"relai-openai-{manifest['version']}.zip"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in tracked_files(plugin):
            path = plugin / name
            if path.is_symlink() or not path.is_file():
                raise ValueError(f"{name} is not a regular file")
            if name == MANIFEST:
                archive.writestr(name, json.dumps(manifest, indent=2) + "\n")
            else:
                archive.write(path, name)
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=ROOT / "dist")
    args = parser.parse_args(argv)
    try:
        print(build(ROOT, args.out))
    except ValueError as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
