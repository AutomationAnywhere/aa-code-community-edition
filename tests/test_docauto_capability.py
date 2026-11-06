"""Document Automation as a standalone capability.

tests/test_doc_automation.py proves the learning-instance maths. These tests prove the capability fits the plugin:
it is registered and routable, everything its skill points at exists, the skill promises no command or tool the plugin
does not have, nothing in it names another plugin, a tenant or a person, and its learnings have a home.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

from scripts import learnings

ROOT = Path(__file__).resolve().parent.parent
SKILL_DIR = ROOT / "skills" / "doc-automation"
OWN = [SKILL_DIR, ROOT / "capabilities" / "docauto", ROOT / "scripts" / "da_api.py", ROOT / "scripts" / "da_li.py",
       ROOT / "scripts" / "da_compare.py", ROOT / "scripts" / "doc_automation.py"]


def _files():
    for item in OWN:
        yield from ([item] if item.is_file() else sorted(p for p in item.rglob("*") if p.is_file()))


def _manifest():
    return json.loads((ROOT / "capabilities" / "docauto" / "capability.json").read_text())


def test_the_capability_is_registered_valid_and_marked_experimental():
    out = subprocess.run([sys.executable, str(ROOT / "scripts" / "capabilities.py"), "validate"],
                         capture_output=True, text=True, cwd=ROOT)
    assert out.returncode == 0 and "docauto" not in out.stdout.replace("all capabilities valid", "")
    m = _manifest()
    assert m["id"] == "docauto" and m["status"] == "experimental" and m["examples"]


def test_requests_about_documents_route_to_it():
    out = subprocess.run([sys.executable, str(ROOT / "scripts" / "capabilities.py"), "route",
                          "extract the invoice number and total from our scanned invoices with document automation"],
                         capture_output=True, text=True, cwd=ROOT).stdout
    assert out.strip() and "docauto" in out.splitlines()[0]


def test_every_doc_and_test_the_manifest_lists_exists():
    m = _manifest()
    for rel in m["docs"] + m["tests"]:
        assert (ROOT / rel).is_file(), rel


def test_the_test_files_are_in_the_manifest_so_they_run_with_the_capability():
    assert {"tests/test_doc_automation.py"} <= set(_manifest()["tests"])


def test_every_command_the_skill_names_is_a_real_command():
    text = (SKILL_DIR / "SKILL.md").read_text()
    named = set(re.findall(r"doc_automation\.py\s+([a-z][a-z-]+)", text))
    real = set(re.findall(r'add_parser\("([a-z-]+)"', (ROOT / "scripts" / "doc_automation.py").read_text()))
    assert named and named <= real, sorted(named - real)


def test_every_file_the_skill_points_at_exists():
    text = (SKILL_DIR / "SKILL.md").read_text()
    for rel in set(re.findall(r"references/[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)?", text)):
        if rel.endswith("/"):
            continue
        assert (SKILL_DIR / rel).exists(), rel
    for rel in set(re.findall(r"scripts/([a-z_]+\.py)", text)):
        assert (ROOT / "scripts" / rel).is_file(), rel


def test_the_skill_does_not_promise_tools_this_plugin_does_not_have():
    text = (SKILL_DIR / "SKILL.md").read_text()
    for gone in ("process-planner", "process-builder", "aacodemcp", "--domain da", "hybrid"):
        assert gone not in text, gone


def test_nothing_in_the_capability_names_another_plugin_a_tenant_or_a_person():
    banned = ("aa-automation-builder", "hybrid", "evscout", "agentforce", "ForTraining", "stewart", "chstewart", "micahsmith",
              "automationanywhere.digital", "/Users/")
    for path in _files():
        try:
            text = path.read_text(encoding="utf-8").lower()
        except UnicodeDecodeError:
            continue
        for word in banned:
            assert word.lower() not in text, f"{path.relative_to(ROOT)} mentions {word}"


def test_the_templates_name_their_folder_by_placeholder_never_by_a_real_instance():
    for path in (SKILL_DIR / "references" / "process-template").glob("*.json"):
        text = path.read_text()
        json.loads(text)
        for found in re.findall(r"Document%20Workspace%20Processes/([^/\"]+)", text):
            assert found == "{{NAME}}", f"{path.name} names a real instance: {found}"


def test_no_secret_shaped_value_is_in_the_capability():
    pattern = re.compile(r"(api[_-]?key|secret|password|token)\"?\s*[:=]\s*\"[A-Za-z0-9+/_-]{16,}\"", re.I)
    for path in _files():
        try:
            assert not pattern.search(path.read_text(encoding="utf-8")), path.name
        except UnicodeDecodeError:
            continue


def test_its_learnings_have_their_own_area():
    assert "doc_automation" in learnings.AREAS


def test_the_commands_that_change_the_tenant_ask_first():
    src = (ROOT / "scripts" / "doc_automation.py").read_text()
    for fn in ("cmd_import", "cmd_delete_li", "cmd_process"):
        body = src[src.index(f"def {fn}"):]
        body = body[:body.index("\ndef ", 1)] if "\ndef " in body[1:] else body
        assert "confirm(" in body, fn


def test_importing_never_replaces_an_existing_instance():
    text = (SKILL_DIR / "SKILL.md").read_text()
    assert "MERGE" in text and "never Replace" in text
