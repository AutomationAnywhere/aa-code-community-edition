"""
review.py -- the formal review gate. Run it before opening a PR; CI runs the same thing, so a contributor and a reviewer
see the same result.

  python3 scripts/review.py                      # checks (fast)
  python3 scripts/review.py --tests              # checks + the full test suite
  python3 scripts/review.py --base origin/main   # also require the version to have increased vs. that ref (CI on PRs)

Checks:
  1. every capability manifest is valid and compatible with this core
  2. no credential, tenant URL or personal email in ANY tracked file (not only what ships in the zip)
  3. no tracked .env / .har / key-like files; zips only from an allowlist
  4. CHANGELOG.md has an entry for the current plugin version
  5. (--base) the plugin version increased, because installed copies only update when it does
Exit code 0 = ready for human review. Automated checks do not replace the human review in .github/CODEOWNERS.
"""

from __future__ import annotations
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import capabilities, package_release  # noqa: E402

FORBIDDEN_SUFFIXES = (".env", ".har", ".pem", ".p12", ".pfx", ".key")
ZIP_ALLOWLIST_PREFIXES: tuple = ()   # no zips: the directory holds any plugin that ships one for review
SKIP_AUDIT_PARTS = {"__pycache__", ".git"}
TEXT_SUFFIXES = {".py", ".md", ".json", ".yml", ".yaml", ".txt", ".sh", ".ps1", ".java", ".gradle", ".xml", ".properties", ".jsonl", ""}


def tracked_files() -> list:
    out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True)
    if out.returncode != 0:
        return [p for p in ROOT.rglob("*") if p.is_file() and not (set(p.relative_to(ROOT).parts) & SKIP_AUDIT_PARTS)]
    return [ROOT / line for line in out.stdout.splitlines() if (ROOT / line).is_file()]


def check_capabilities() -> list:
    return [f"capability {c['id']}: {c['_reason']}" for c in capabilities.load_all() if not c["_usable"]]


def check_credentials(paths=None) -> list:
    paths = paths if paths is not None else tracked_files()
    scan = [p for p in paths if p.suffix in TEXT_SUFFIXES and not (set(p.relative_to(ROOT).parts) & SKIP_AUDIT_PARTS)]
    return package_release.audit(scan)


def check_forbidden_files(paths=None) -> list:
    paths = paths if paths is not None else tracked_files()
    problems = []
    for p in paths:
        rel = p.relative_to(ROOT).as_posix()
        if rel.endswith(FORBIDDEN_SUFFIXES):
            problems.append(f"{rel}: this kind of file can hold secrets or session data and must not be committed")
        elif rel.endswith(".zip") and not rel.startswith(ZIP_ALLOWLIST_PREFIXES):
            problems.append(f"{rel}: zip files are not allowed in the repo (releases are built by CI); add to the allowlist if it is a fixture")
    return problems


def check_changelog(version: str | None = None, changelog: Path | None = None) -> list:
    version = version or capabilities.core_version()
    f = changelog or ROOT / "CHANGELOG.md"
    if not f.exists():
        return ["CHANGELOG.md is missing"]
    if not re.search(rf"(?m)^## \[?{re.escape(version)}\]?(\s|$)", f.read_text()):
        return [f"CHANGELOG.md has no '## {version}' entry; describe what changed for users"]
    return []


def check_version_bumped(base: str) -> list:
    out = subprocess.run(["git", "show", f"{base}:.claude-plugin/plugin.json"], cwd=ROOT, capture_output=True, text=True)
    if out.returncode != 0:
        return [f"could not read plugin.json at {base}; cannot check the version bump"]
    old = json.loads(out.stdout)["version"]
    new = capabilities.core_version()
    if capabilities.parse_version(new) <= capabilities.parse_version(old):
        return [f"plugin version {new} is not greater than {old} on {base}; installed copies only update when it increases"]
    return []


def run(base: str | None = None, with_tests: bool = False) -> dict:
    results = {
        "capabilities": check_capabilities(),
        "credentials": check_credentials(),
        "forbidden files": check_forbidden_files(),
        "changelog": check_changelog(),
    }
    if base:
        results["version bump"] = check_version_bumped(base)
    if with_tests:
        t = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x"], cwd=ROOT, capture_output=True, text=True)
        results["tests"] = [] if t.returncode == 0 else ["test suite failed:\n" + "\n".join(t.stdout.splitlines()[-15:])]
    return results


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tests", action="store_true")
    ap.add_argument("--base", help="git ref to compare the plugin version against, e.g. origin/main")
    args = ap.parse_args(argv)
    results = run(args.base, args.tests)
    failed = False
    for name, problems in results.items():
        if problems:
            failed = True
            print(f"FAIL  {name}")
            for p in problems[:25]:
                print(f"        {p}")
        else:
            print(f"ok    {name}")
    print("\nready for human review" if not failed else "\nfix the items above, then run again")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
