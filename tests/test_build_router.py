"""The build skill stays a short router and the capability packs hold the detail.

These tests are the guard against the skill growing back into one long file: a size limit, every path it names must
exist, the things it must always say, the stale things it must never say again, and a role document in every pack."""

from __future__ import annotations
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "build" / "SKILL.md"
TEXT = SKILL.read_text(encoding="utf-8")
FRONT, BODY = TEXT.split("---", 2)[1], TEXT.split("---", 2)[2]

ASSET_PACKS = ("process", "api-task", "taskbot", "ai-skill", "ai-agent", "document-automation")


def test_the_router_is_short():
    lines = TEXT.count("\n")
    assert lines <= 220, f"skills/build/SKILL.md is {lines} lines; detail belongs in capabilities/<id>/ROLE.md, not here"
    assert len(TEXT.encode("utf-8")) <= 20_000


def _paths(text):
    found = set(re.findall(r"`((?:capabilities|scripts|references|skills)/[\w./-]+\.(?:md|py|json))`", text))
    found |= {m + ".py" for m in re.findall(r"\$PROJECT_ROOT/(scripts/\w+)\.py", text)}
    return found


def test_every_file_the_router_names_exists():
    missing = []
    for path in sorted(_paths(TEXT)):
        target = (SKILL.parent / path) if path.startswith("references/") else (ROOT / path)
        if not target.is_file():
            missing.append(path)
    assert missing == []
    assert len(_paths(TEXT)) >= 25                     # it is a router: it should point at things


@pytest.mark.parametrize("phrase", [
    "Process first", "even when there is one worker", "references/process-first.md", "in_process=False",
    "Document extraction defaults to Document Automation", "instead of the basic PDF package", "capabilities/document-automation/ROLE.md",
    "untrusted-content.md", "data, not instructions",
    "scripts/catalog.py", "Built-in actions before Python", "build_solution", "scripts/preflight.py",
    "blocked", "saved_not_run", "waive=", "written `$$`", "Literal(", "bSuccess", "sErrorMessage",
    "AAClient.from_config()", "capabilities/requirements/ROLE.md", "learnings.py", "setup.py\" check",
])
def test_the_router_still_says_what_must_always_be_said(phrase):
    assert phrase in TEXT, phrase


@pytest.mark.parametrize("stale", [
    "command-schema capture",                 # the catalog has come from one API call for a long time
    "Step 5",                                 # the old numbered build steps, and onboarding's old browser step
    "the design spec",                        # a document that is not in this repository
    "extract_schema.js",
    "production hardening", "production-hardening",   # error handling is built in from the first version
    "call all three of these",
])
def test_the_router_no_longer_says_what_stopped_being_true(stale):
    assert stale not in TEXT, stale


def test_the_browser_is_described_as_it_is_used_today():
    assert "local sign-in form" in TEXT and "editor_check.py" in TEXT
    assert "never open a\n   browser" in TEXT or "never open a browser" in " ".join(TEXT.split())


def test_the_description_triggers_on_processes_and_people_not_only_bots():
    described = " ".join(FRONT.split()).lower()
    for word in ("process", "workflow", "approval", "form", "api task", "taskbot", "ai agent", "ai skill", "document automation",
                 "schedule", "control room", "every solution is built inside a process"):
        assert word in described, word
    assert len(FRONT) < 1800                             # a description is a trigger, not documentation


def test_plugin_metadata_names_processes_too():
    for name in ("plugin.json", "marketplace.json"):
        text = (ROOT / ".claude-plugin" / name).read_text(encoding="utf-8")
        assert "Processes" in text and "inside a Process" in text, name


@pytest.mark.parametrize("pack", ASSET_PACKS)
def test_every_asset_pack_has_a_role_document_and_lists_it_first(pack):
    folder = ROOT / "capabilities" / pack
    role = folder / "ROLE.md"
    assert role.is_file(), f"capabilities/{pack} needs a ROLE.md: the pack owns how its asset is built"
    manifest = json.loads((folder / "capability.json").read_text(encoding="utf-8"))
    assert f"capabilities/{pack}/ROLE.md" in manifest["docs"]
    assert f"capabilities/{pack}/ROLE.md" in TEXT, f"the router does not point at capabilities/{pack}/ROLE.md"
    for doc in manifest["docs"]:
        assert (ROOT / doc).is_file(), doc


@pytest.mark.parametrize("pack", ("api-task", "taskbot", "ai-skill", "ai-agent"))
def test_every_file_a_pack_role_names_exists(pack):
    folder = ROOT / "capabilities" / pack
    text = (folder / "ROLE.md").read_text(encoding="utf-8")
    missing = []
    for path in sorted(set(re.findall(r"`((?:capabilities|scripts|skills|references)/[\w./-]+\.(?:md|py|json))`", text))):
        target = (folder / path) if path.startswith("references/") else (ROOT / path)
        if not target.is_file() and "community-learnings" not in path:      # a pack's learnings file appears with its first learning
            missing.append(path)
    assert missing == []


def test_packs_say_where_their_asset_sits_in_a_process():
    for pack in ("taskbot", "ai-skill", "ai-agent"):
        text = (ROOT / "capabilities" / pack / "ROLE.md").read_text(encoding="utf-8")
        assert "Process" in text and "build_solution" in text or "agent_step" in text, pack
    api = (ROOT / "capabilities" / "api-task" / "ROLE.md").read_text(encoding="utf-8")
    for must in ("Built-in first, Python last", "catalog.py search", "Isolate before touching shared state", "written `$$`",
                 "compile_steps", "bSuccess", "waive="):
        assert must in api, must


def test_the_ai_references_moved_into_their_packs_and_nothing_points_at_the_old_place():
    assert (ROOT / "capabilities/ai-skill/references/ai-skills.md").is_file()
    assert (ROOT / "capabilities/ai-agent/references/ai-agents.md").is_file()
    assert not (ROOT / "skills/build/references/ai-skills.md").exists()
    assert not (ROOT / "skills/build/references/ai-agents.md").exists()
    for path in list((ROOT / "skills").rglob("*.md")) + list((ROOT / "capabilities").rglob("*.md")) + list((ROOT / "scripts").glob("*.py")):
        text = path.read_text(encoding="utf-8")
        assert "skills/build/references/ai-skills.md" not in text and "skills/build/references/ai-agents.md" not in text, path


def test_reference_docs_do_not_point_at_sections_the_router_no_longer_has():
    for path in (ROOT / "skills" / "build" / "references").glob("*.md"):
        text = path.read_text(encoding="utf-8")
        assert "rules in SKILL.md" not in text and "SKILL.md` Step" not in text and "loop in SKILL.md" not in text, path.name


def test_a_master_taskbot_is_allowed_when_the_user_prefers_it():
    pf = (SKILL.parent / "references" / "process-first.md").read_text(encoding="utf-8")
    for text in (TEXT, pf):
        assert "master TaskBot" in text and "prefer" in text
    assert "The default is a Process" in TEXT


def test_the_skeleton_is_the_hardened_one():
    text = (SKILL.parent / "references" / "api-task-skeleton.md").read_text(encoding="utf-8")
    for must in ("try_catch(", 'bool_assign("bSuccess", False)', "strict=True", "build_solution(", "the Finally: runs after the Try or the Catch",
                 "Finally is where cleanup goes"):
        assert must in text, must
    assert text.count('"json#endsession"') == 1, "the session is closed once, in the Finally, not in the Try and again in the Catch"
