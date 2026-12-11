"""The plugin branch for Anthropic's directory holds only what the plugin runs."""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_plugin_tree_has_the_plugin_and_none_of_the_development_files(tmp_path):
    out = tmp_path / "tree"
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "package_release.py"), "--plugin-tree", str(out)],
                       capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0, r.stdout + r.stderr
    assert json.loads((out / ".claude-plugin" / "plugin.json").read_text())["name"] == "automation-anywhere"
    for needed in ["hooks/hooks.json", "hooks/session-start.sh", "skills/build/SKILL.md", "scripts/aa_client.py",
                   "capabilities/process/capability.json", "README.md", "LICENSE", ".claude-plugin/icon.png"]:
        assert (out / needed).exists(), needed
    for left_out in ["CHANGELOG.md", "CONTRIBUTING.md", ".github", "install.sh", "pytest.ini", "scripts/review.py",
                     ".claude-plugin/marketplace.json"]:
        assert not (out / left_out).exists(), left_out
    assert not list((out / "tests").glob("*.py")), "unit tests stay on main"
    assert "](INSTALL.md" not in (out / "README.md").read_text(), "links to files left on main point at GitHub"


def test_capabilities_stay_usable_without_their_unit_tests(tmp_path):
    out = tmp_path / "tree"
    subprocess.run([sys.executable, str(ROOT / "scripts" / "package_release.py"), "--plugin-tree", str(out)], check=True,
                   capture_output=True, cwd=ROOT)
    code = "import sys; sys.path.insert(0, '.'); from scripts import capabilities as C; " \
           "print([c['id'] for c in C.load_all() if not c['_usable']])"
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=out)
    assert r.stdout.strip() == "[]", r.stdout + r.stderr
