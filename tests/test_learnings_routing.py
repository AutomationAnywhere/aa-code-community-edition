"""Shared learnings ship one community-learnings.md per capability (plus a general one); a learning's AREA decides which."""
import json
import re
import subprocess

import pytest

from scripts import learnings as L
from scripts import learnings_store as S

ROOT = L.ROOT


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """A scratch capabilities folder with two claimed areas, a general file and a Document Automation file."""
    caps = tmp_path / "capabilities"
    for cap, name, areas in (("taskbot", "TaskBot", ["taskbot"]), ("api-task", "API Task", ["api_task"]),
                             ("scheduling", "Scheduling", None)):
        (caps / cap).mkdir(parents=True)
        m = {"id": cap, "name": name}
        if areas:
            m["learning_areas"] = areas
        (caps / cap / "capability.json").write_text(json.dumps(m))
    general = tmp_path / "skills" / "build" / "references" / "community-learnings.md"
    da = caps / "document-automation" / "references" / "community-learnings.md"
    monkeypatch.setattr(L, "CAPS_DIR", caps)
    monkeypatch.setattr(L, "ROOT", tmp_path)
    monkeypatch.setattr(L, "load_config", lambda: {})
    monkeypatch.setitem(L.DOMAINS["build"], "community", general)
    monkeypatch.setitem(L.DOMAINS["da"], "community", da)
    monkeypatch.setitem(L.DOMAINS["build"], "log", tmp_path / "learnings.jsonl")
    monkeypatch.setitem(L.DOMAINS["da"], "log", tmp_path / "learnings-da.jsonl")
    return tmp_path


def _add_some():
    L.add("taskbot", "Execute JavaScript needs a trailing return statement", "d", "e")
    L.add("api_task", "A package used only in a token method is missed", "d", "e")
    L.add("rest", "REST PUT bodies need headerContentType application/json", "d", "e")
    L.add("tuning", "An alias match bypasses the GenAI prompt entirely", "d", "e", domain="da")


def test_an_area_is_filed_with_the_capability_that_claims_it(repo):
    assert L.area_routes() == {"taskbot": "taskbot", "api_task": "api-task"}
    assert L.destination("taskbot") == repo / "capabilities" / "taskbot" / "references" / "community-learnings.md"
    assert L.destination("rest") == L.DOMAINS["build"]["community"]                     # unclaimed: the general file
    assert L.destination("tuning", "da") == L.DOMAINS["da"]["community"]                # every da learning: document-automation


def test_two_capabilities_cannot_claim_the_same_area(repo):
    m = json.loads((repo / "capabilities" / "scheduling" / "capability.json").read_text())
    m["learning_areas"] = ["taskbot"]
    (repo / "capabilities" / "scheduling" / "capability.json").write_text(json.dumps(m))
    with pytest.raises(ValueError, match="claimed by both"):
        L.area_routes()


def test_merge_files_each_learning_where_its_area_belongs_and_creates_missing_files(repo, tmp_path):
    _add_some()
    exp = tmp_path / "x.md"
    exp.write_text(L.export_markdown(), encoding="utf-8")
    da_exp = tmp_path / "da.md"
    da_exp.write_text(L.export_markdown(domain="da"), encoding="utf-8")
    n, touched = L._merge([str(exp), str(da_exp)])
    assert n == 4 and len(touched) == 4
    tb = (repo / "capabilities" / "taskbot" / "references" / "community-learnings.md").read_text(encoding="utf-8")
    assert tb.startswith("# Community learnings -- TaskBot") and "trailing return" in tb and "REST PUT" not in tb
    assert "token method" in (repo / "capabilities" / "api-task" / "references" / "community-learnings.md").read_text(encoding="utf-8")
    gen = L.DOMAINS["build"]["community"].read_text(encoding="utf-8")
    assert "REST PUT" in gen and "trailing return" not in gen
    assert "alias match" in L.DOMAINS["da"]["community"].read_text(encoding="utf-8")


def test_merge_does_not_file_a_learning_twice_even_when_it_is_known_in_another_file(repo, tmp_path):
    _add_some()
    exp = tmp_path / "x.md"
    exp.write_text(L.export_markdown(), encoding="utf-8")
    assert L.merge([str(exp)]) == 3
    assert L.merge([str(exp)]) == 0
    # the same sentence sitting in the general file's store (an older layout) still counts as known
    g = L.DOMAINS["build"]["community"]
    header, records = S.read_store(g)
    S.write_store(g, header, records + [{"id": S.entry_id("A brand new taskbot lesson that was filed generally"), "area": "taskbot",
                                         "summary": "A brand new taskbot lesson that was filed generally", "detail": ["d"], "evidence": "e"}])
    L.add("taskbot", "A brand new taskbot lesson that was filed generally", "d", "e")
    exp.write_text(L.export_markdown(), encoding="utf-8")
    assert L.merge([str(exp)]) == 0
    # a hand edit of a generated file is refused instead of being lost when the markdown is regenerated
    g.write_text(g.read_text(encoding="utf-8") + "\n### [taskbot] Added by hand\n- d\n", encoding="utf-8")
    L.add("rest", "A different lesson that would otherwise be merged", "d", "e")
    exp.write_text(L.export_markdown(), encoding="utf-8")
    with pytest.raises(ValueError, match="edited by hand"):
        L.merge([str(exp)])


def test_export_and_issue_show_where_each_learning_goes(repo):
    _add_some()
    md = L.export_markdown()
    assert "- goes to: capabilities/taskbot/references/community-learnings.md" in md
    assert "- goes to: skills/build/references/community-learnings.md" in md
    body = L.build_issue_body(L.read_log(L.DOMAINS["build"]["log"]))
    assert "Where these go when a maintainer folds them in:" in body
    assert "- capabilities/taskbot/references/community-learnings.md: 1 (taskbot)" in body
    assert "- skills/build/references/community-learnings.md: 1 (rest)" in body
    assert body.index("capabilities/api-task") < body.index("## [")                 # the summary comes before the entries
    assert [e["area"] for e in L.parse_export(body)] == ["api_task", "taskbot", "rest"]     # grouped by destination file


def test_the_submit_preview_reports_the_destinations(repo):
    _add_some()
    r = L.submit(path=L.DOMAINS["build"]["log"], submitted_path=repo / "done.json", confirmed=False)
    assert r["destinations"] == {"capabilities/api-task/references/community-learnings.md": 1,
                                 "capabilities/taskbot/references/community-learnings.md": 1,
                                 "skills/build/references/community-learnings.md": 1}


def test_pull_closes_each_issue_naming_the_files_it_went_to(repo):
    _add_some()
    body = L.build_issue_body(L.read_log(L.DOMAINS["build"]["log"]))
    calls = []

    def run(args, **kw):
        calls.append(args)
        if args[:3] == ["gh", "issue", "list"]:
            return subprocess.CompletedProcess(args, 0, json.dumps([{"number": 9, "title": "t", "body": body, "labels": [{"name": "learning"}, {"name": "approved"}]}]), "")
        return subprocess.CompletedProcess(args, 0, "", "")

    got = L.pull(repo="o/r", close=True, runner=run)
    assert got == {"issues": 1, "added": 3, "waiting": []}
    comment = next(c for c in calls if c[:3] == ["gh", "issue", "close"])[-1]
    assert "capabilities/taskbot/references/community-learnings.md" in comment and "skills/build/references/community-learnings.md" in comment


def test_contribute_files_per_capability_and_lists_what_it_touched(repo):
    _add_some()
    r = L.contribute()
    assert r["added"] == 4
    assert r["capabilities"] == ["api-task", "document-automation", "taskbot"]
    assert set(r["files"]) == {"capabilities/taskbot/references/community-learnings.md",
                               "capabilities/api-task/references/community-learnings.md",
                               "skills/build/references/community-learnings.md",
                               "capabilities/document-automation/references/community-learnings.md"}
    assert L.contribute()["added"] == 0


# ---------------------------------------------------------------- the real repository
def test_every_claimed_area_is_a_real_area_and_a_real_capability():
    routes = L.area_routes()                                  # raises if two capabilities claim one area
    assert routes and set(routes) <= set(L.AREAS)
    for cap in routes.values():
        assert (L.CAPS_DIR / cap / "capability.json").exists()


def test_no_shipped_learning_sits_in_the_wrong_file():
    """Every `### [area]` entry in a shipped community file is in the file its area routes to."""
    for f in L.all_community_files():
        dom = "da" if f == L.DOMAINS["da"]["community"] else "build"
        for area in re.findall(r"(?m)^### \[(\w+)\]", f.read_text(encoding="utf-8") if f.exists() else ""):
            if dom == "da":
                continue
            assert L.destination(area) == f, f"[{area}] belongs in {L.destination(area)}, found in {f}"
