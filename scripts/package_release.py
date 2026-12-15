"""
package_release.py -- build a clean, versioned zip of the plugin that can be handed to anyone (no GitHub access needed).

  python3 scripts/package_release.py            # writes dist/automation-anywhere-<version>.zip
  python3 scripts/package_release.py --plugin-tree DIR
                                                # writes only what the plugin runs (no tests, installers, CI or
                                                # contributor docs) to DIR: the `plugin` branch Anthropic's directory reads

The zip contains only what a user needs (plugin manifest, skills, scripts, tests + fixtures, README, installers) and none
of the development material (git history, HAR captures, env files, handoff drafts, the javadoc dump, design plans). It also
refuses to package if it finds anything that looks like a secret or this machine's tenant details.
"""

from __future__ import annotations
import json
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INCLUDE = [".claude-plugin", "hooks", "skills", "scripts", "tests", "requirements.txt", "requirements.lock", "pytest.ini", "README.md", "install.sh",
           "install.ps1", "INSTALL.md", "TESTING.md", "LICENSE", "NOTICE", "SECURITY.md", "SUPPORT.md", "package-sdk", "capabilities", "CHANGELOG.md"]
EXCLUDE_PARTS = {"__pycache__", ".pytest_cache", ".DS_Store"}
EXCLUDE_SUFFIX = {".pyc", ".har", ".env"}
SECRET_PATTERNS = [
    (re.compile(r"[\w.+-]+@(?:gmail|outlook|yahoo|hotmail)\.com"), "personal email address"),
    (re.compile(r"(?i)api[_-]?key\"?\s*[:=]\s*\"[A-Za-z0-9\[\]{}|@~^<>?`!#%&*()_+=-]{20,}\""), "api key literal"),
    (re.compile(r"https://[\w-]+\.cloud\.automationanywhere\.digital"), "tenant URL"),
    # An exported bot stores credentials as plain attributes: {"name": "naradaApiKey", "value": {"type": "STRING", "string": "<secret>"}}
    (re.compile(r'"name":\s*"[^"]*(?:[Aa]pi[_-]?[Kk]ey|[Tt]oken|[Ss]ecret|[Pp]assword)[^"]*",\s*"value":\s*\{[^{}]*?"string":\s*"(?!REDACTED)[A-Za-z0-9_\-+/=.]{16,}"'),
     "credential attribute with a literal value"),
]
# The plugin branch for Anthropic's directory: what Claude Code loads and runs, plus the reference fixtures the skills
# point at. Unit tests, installers, CI, the changelog and contributor docs stay on main.
PLUGIN_TREE = [".claude-plugin/plugin.json", ".claude-plugin/icon.png", "hooks", "skills", "scripts", "capabilities",
               "package-sdk", "tests/fixtures", "requirements.txt", "requirements.lock", "README.md", "LICENSE", "NOTICE",
               "SUPPORT.md", "SECURITY.md"]
PLUGIN_TREE_SKIP = {"scripts/package_release.py", "scripts/publish_release.py", "scripts/review.py"}
#: Recorded example bots that sign in to a third-party site. Nothing loads them when the plugin runs, and the directory reads their token and
#: password variables as the user's own credentials, so they stay on main; the plugin branch's docs link to them there.
PLUGIN_TREE_EXAMPLES_ON_MAIN = {
    "tests/fixtures/live_runs/EbayConnector_APITask.json", "tests/fixtures/real_bots/EbayListingsFetch.json",
    "tests/fixtures/real_bots/MarketcheckListingsFetch.json", "tests/fixtures/ui_bots/UWA_SauceDemo_Deterministic.json",
    "tests/fixtures/ui_bots/UWA_SauceDemo_FSD_SinglePrompt.json"}
REPO_URL = "https://github.com/AutomationAnywhere/aa-code-community-edition/blob/main/"

PLACEHOLDER_HOSTS = {"example", "your-org", "yourcompany", "yourorg", "your-company", "mycompany", "acme", "customer"}


def files(include=None):
    for name in (include or INCLUDE):
        p = ROOT / name
        if p.is_file():
            yield p
        elif p.is_dir():
            for f in sorted(p.rglob("*")):
                if f.is_file() and not (set(f.parts) & EXCLUDE_PARTS) and f.suffix not in EXCLUDE_SUFFIX:
                    yield f


def audit(paths) -> list:
    problems = []
    for f in paths:
        if f.suffix in {".zip", ".png", ".jpg"}:
            continue
        try:
            text = f.read_text(errors="ignore")
        except Exception:
            continue
        for pat, label in SECRET_PATTERNS:
            for m in pat.finditer(text):
                if label == "tenant URL" and re.match(r"https://([\w-]+)\.", m.group(0)).group(1) in PLACEHOLDER_HOSTS:
                    continue
                problems.append(f"{f.relative_to(ROOT)}: {label}: {m.group(0)[:60]}")
    return problems


def plugin_tree(out: Path) -> int:
    """Write the plugin-only tree to `out` (emptied first). Links in the README to files left on main point at GitHub."""
    import shutil
    paths = [p for p in files(PLUGIN_TREE) if p.relative_to(ROOT).as_posix() not in PLUGIN_TREE_SKIP | PLUGIN_TREE_EXAMPLES_ON_MAIN]
    problems = audit(paths)
    if problems:
        print("Refusing to build the plugin tree -- remove these first:\n  " + "\n  ".join(problems[:30]))
        return 1
    if out.exists():
        shutil.rmtree(out)
    kept = {p.relative_to(ROOT).as_posix() for p in paths}
    for p in paths:
        rel = p.relative_to(ROOT).as_posix()
        dest = out / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        if rel in {"README.md", "SUPPORT.md", "SECURITY.md"}:
            def relink(m):
                target = m.group(2)
                path = target.split("#")[0]
                if not path or "://" in path or path in kept or any(k.startswith(path.rstrip("/") + "/") for k in kept):
                    return m.group(0)
                return f"{m.group(1)}({REPO_URL}{target})"
            text = re.sub(r"(\]\s*)\(([^)\s]+)\)", relink, p.read_text(encoding="utf-8"))
            dest.write_text(text, encoding="utf-8")
        elif p.suffix == ".md":
            text = p.read_text(encoding="utf-8")
            for moved in PLUGIN_TREE_EXAMPLES_ON_MAIN:
                text = text.replace(moved, REPO_URL + moved)
            dest.write_text(text, encoding="utf-8")
        else:
            shutil.copy2(p, dest)
    print(f"wrote {out} ({len(paths)} files)")
    return 0


def main() -> int:
    if len(sys.argv) == 3 and sys.argv[1] == "--plugin-tree":
        return plugin_tree(Path(sys.argv[2]).resolve())
    version = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text())["version"]
    paths = list(files())
    problems = audit(paths)
    if problems:
        print("Refusing to package -- remove these first:\n  " + "\n  ".join(problems[:30]))
        return 1
    out_dir = ROOT / "dist"
    out_dir.mkdir(exist_ok=True)
    out = out_dir / f"automation-anywhere-{version}.zip"
    top = "automation-anywhere"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in paths:
            info = zipfile.ZipInfo.from_file(f, f"{top}/{f.relative_to(ROOT).as_posix()}")
            info.compress_type = zipfile.ZIP_DEFLATED
            data = f.read_bytes()
            if f.name == "INSTALL.md":  # the commands name the zip file: always match THIS release
                data = re.sub(rb"automation-anywhere-\d+\.\d+\.\d+\.zip", f"automation-anywhere-{version}.zip".encode(), data)
            z.writestr(info, data)
    print(f"wrote {out} ({out.stat().st_size // 1024} KB, {len(paths)} files)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
