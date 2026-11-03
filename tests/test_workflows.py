from __future__ import annotations

import re
from pathlib import Path

WORKFLOWS = sorted((Path(__file__).resolve().parent.parent / ".github" / "workflows").glob("*.yml"))
USES = re.compile(r"^\s*-?\s*uses:\s*(\S+)", re.M)
PINNED = re.compile(r"^[\w.\-]+/[\w.\-]+(/[\w.\-/]+)?@[0-9a-f]{40}$")


def unpinned_actions(text: str) -> list:
    return [u for u in USES.findall(text) if not u.startswith("./") and not PINNED.match(u)]


def declares_permissions(text: str) -> bool:
    return re.search(r"^permissions:", text, re.M) is not None


def test_there_are_workflows_to_check():
    assert {p.name for p in WORKFLOWS} >= {"ci.yml", "release.yml", "secrets.yml"}


def test_every_action_is_pinned_to_a_full_commit_sha():
    for wf in WORKFLOWS:
        assert unpinned_actions(wf.read_text()) == [], f"{wf.name} uses an action that is not pinned to a commit SHA"


def test_every_workflow_sets_token_permissions_explicitly():
    for wf in WORKFLOWS:
        assert declares_permissions(wf.read_text()), f"{wf.name} has no top-level permissions block"


def test_the_license_gated_gitleaks_action_is_not_used():
    assert not any("gitleaks/gitleaks-action" in wf.read_text() for wf in WORKFLOWS)


def test_the_checkers_themselves_catch_the_bad_cases():
    assert unpinned_actions("steps:\n  - uses: actions/checkout@v4\n") == ["actions/checkout@v4"]
    assert unpinned_actions("  - uses: actions/checkout@" + "a" * 40 + " # v4\n") == []
    assert not declares_permissions("name: x\non: push\njobs: {}\n")
