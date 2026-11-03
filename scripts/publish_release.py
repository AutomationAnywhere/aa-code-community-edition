"""Publish the current plugin version as a GitHub release: tag, push the tag, and attach the zip with the changelog entry as notes.

Usage: python3 scripts/publish_release.py            (after the release commit is pushed; uses the `gh` CLI)

The normal path is the `Release` workflow, which runs when a `v*` tag is pushed. This does the same from your machine when the
workflow cannot run. It refuses if the version is already released, if the working tree is dirty, or if the changelog has no entry.
"""
from __future__ import annotations
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def version() -> str:
    return json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text())["version"]


def release_notes(changelog: str, ver: str) -> str:
    """The body of this version's `## <ver>` section, or '' when there is none."""
    m = re.search(r"(?ms)^## \[?%s\]?[ \t]*\n(.*?)(?=^## |\Z)" % re.escape(ver), changelog)
    return m.group(1).strip() if m else ""


def _run(*cmd: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=ROOT, text=True, capture_output=True, check=check)


def main() -> int:
    ver, tag = version(), f"v{version()}"
    notes = release_notes((ROOT / "CHANGELOG.md").read_text(), ver)
    if not notes:
        print(f"CHANGELOG.md has no '## {ver}' entry"); return 1
    if _run("git", "status", "--porcelain").stdout.strip():
        print("working tree is dirty: commit first"); return 1
    if _run("gh", "release", "view", tag, check=False).returncode == 0:
        print(f"{tag} is already released"); return 1
    zip_path = ROOT / "dist" / f"aa-automation-builder-{ver}.zip"
    if not zip_path.exists():
        _run(sys.executable, "scripts/package_release.py")
    if _run("git", "rev-parse", tag, check=False).returncode != 0:
        _run("git", "tag", tag)
    _run("git", "push", "origin", "HEAD", tag)
    out = _run("gh", "release", "create", tag, str(zip_path), "--title", tag, "--notes", notes)
    print(out.stdout.strip())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
